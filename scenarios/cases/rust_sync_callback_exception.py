"""Compare a raising synchronous Rust callback with an independent non-throwing subscriber."""
from collections import Counter
from pathlib import Path
import hashlib
import os
import shutil
import json
import subprocess
import tarfile
from pathlib import PurePosixPath
from scenarios.cases.rust_crate_documented_example import CRATE_SHA, FROZEN_FILES

from oracles.ledger import query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "rust_sync_callback_exception", "title": "Synchronous Rust log callback exception isolates the next callback",
    "families": ["L07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/rust_sync_callback_probe.rs", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py", "scenarios/cases/rust_crate_documented_example.py"],
}


def run(lab):
    crate = Path(os.environ["LAB_RUST_SDK_CRATE"]).resolve(strict=True)
    assert hashlib.sha256(crate.read_bytes()).hexdigest() == CRATE_SHA
    root = lab.root / "rust-consumer"
    root.mkdir()
    package = root / "atelier-sdk-0.0.9"
    with tarfile.open(crate, "r:gz") as archive:
        for member in archive.getmembers():
            name = PurePosixPath(member.name)
            assert member.isfile() and name.parts[0] == package.name and ".." not in name.parts
            dest = root.joinpath(*name.parts)
            assert dest.resolve().is_relative_to(package.resolve())
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.extractfile(member).read())
    for name, digest in FROZEN_FILES.items():
        assert hashlib.sha256((package / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest
    fixture = Path(__file__).resolve().parents[2] / "domains/rust_sync_callback_probe.rs"
    (root / "src").mkdir()
    shutil.copyfile(fixture, root / "src/main.rs")
    (root / "Cargo.toml").write_text("""[package]
name = "qualification-rust-callback"
version = "0.1.0"
edition = "2021"
[dependencies]
atelier-sdk = { path = "atelier-sdk-0.0.9" }
serde_json = "1"
tokio = { version = "1", features = ["macros", "rt-multi-thread"] }
""", encoding="utf-8")
    shutil.copyfile(package / "Cargo.lock", root / "Cargo.lock")
    env = {k:v for k,v in lab.env.items() if k not in ("RUSTFLAGS", "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER")}
    cargo = shutil.which("cargo")
    assert cargo
    command = [cargo, "build", "--offline", "--message-format=json"]
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=180)
    (root / "cargo.stdout").write_bytes(result.stdout)
    (root / "cargo.stderr").write_bytes(result.stderr)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    artifacts = [json.loads(line) for line in result.stdout.splitlines()]
    sdk = [x for x in artifacts if x.get("reason") == "compiler-artifact" and x.get("target",{}).get("name") == "atelier_sdk"]
    assert len(sdk) == 1 and Path(sdk[0]["manifest_path"]).resolve() == (package/"Cargo.toml").resolve(), sdk
    binary = next(Path(x["executable"]) for x in artifacts if x.get("reason")=="compiler-artifact" and x.get("executable"))
    lab.save(root/"build-witness.json", {"crate_sha256":CRATE_SHA,"source_sha256":hashlib.sha256(fixture.read_bytes()).hexdigest(),
              "binary":str(binary),"binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest(),
              "lock_sha256":hashlib.sha256((root/"Cargo.lock").read_bytes()).hexdigest(),"command":command,
              "sdk_files":FROZEN_FILES})

    def attach(role, handler):
        path = lab.root / (role + ".json")
        lab.save(path, {"domain_id": role, "command": str(binary), "working_dir": str(lab.root),
                        "args": [role], "env": {},
                        "auto_restart": False})
        code, reply = lab.ctl("attach", "--spec", str(path))
        assert code == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", f"{role}.{handler}", "--json")[1]
                 .get("data", {}).get("count"), role + " public handler")

    for role, handler in (("producer", "emit"), ("subject", "state"), ("peer", "state")):
        attach(role, handler)

    def emit(token):
        assert require(lab.call("producer.emit", "Emit", {"token": token}), "completed")["data"] == {"token": token}

    def read(role, command="read"):
        data = require(lab.call(role + ".state", "State", {"command": command}), "completed")["data"]
        assert data["command"] == command
        return data["entries"]

    def await_token(role, token):
        def seen():
            rows = read(role)
            return rows if any(x[:2] == ["second", token] for x in rows) else None
        return wait_for(seen, role + " received " + token)

    normal = ["control-before", "raise-one", "control-after"]
    for token in normal:
        emit(token)
        await_token("subject", token)
        await_token("peer", token)
    read("subject", "cancel")
    canceled = ["raise-canceled", "cancel-end"]
    for token in canceled:
        emit(token)
        await_token("peer", token)
    assert {row[1] for row in read("subject")} == set(normal)
    read("subject", "subscribe")
    tail = ["raise-resumed", "final-control"]
    for token in tail:
        emit(token)
        await_token("peer", token)
        await_token("subject", token)

    def expected(tokens, raises):
        for token in tokens:
            yield ("first", token)
            if raises and token.startswith("raise-"):
                yield ("raised", token)
            yield ("second", token)

    subject, peer = read("subject"), read("peer")
    assert [tuple(x[:2]) for x in subject] == list(expected(normal + tail, True)), subject
    assert [tuple(x[:2]) for x in peer] == list(expected(normal + canceled + tail, False)), peer
    matching = {(name, token): row for name, token, row in peer}
    for name, token, row in subject:
        if name != "raised":
            assert row == matching[name, token] == matching["first", token] == matching["second", token], row

    def log_history():
        rows = query(lab.db, "SELECT message,source_domain FROM hub_logs WHERE message LIKE ?",
                     ("lab-rust-callback-%",))
        return rows if len(rows) >= 7 else None

    rows = wait_for(log_history, "independent committed log history")
    assert Counter(rows) == Counter(("lab-rust-callback-" + t, "producer") for t in normal + canceled + tail)
    lab.save(lab.root / "callback-evidence.json", {"subject":subject,"peer":peer,"history":rows})
    return {"synchronous_callback_failures": 2, "subject_delivered": 5, "peer_delivered": 7,
            "cancel_window_peer_only": 2, "independent_history_rows": len(rows),
            "later_callbacks_and_business_requests_completed": True}
