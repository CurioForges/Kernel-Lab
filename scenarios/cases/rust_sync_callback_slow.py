"""Observe a bounded synchronous Rust callback while an independent peer progresses."""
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
    "id": "rust_sync_callback_slow", "title": "Synchronous Rust log callback across an independent progress gate",
    "families": ["L07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/rust_slow_callback_probe.rs", "oracles/ledger.py",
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
    fixture = Path(__file__).resolve().parents[2] / "domains/rust_slow_callback_probe.rs"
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

    before = "normal-before"
    emit(before)
    await_token("subject", before)
    await_token("peer", before)

    entered, release = lab.root / "slow-entered", lab.root / "slow-release"
    try:
        emit("slow")
        wait_for(entered.is_file, "subject synchronous callback entered the gate")
        await_token("peer", "slow")
        emit("while-blocked")
        peer_during = await_token("peer", "while-blocked")
        assert entered.is_file() and not release.exists()
        assert not (lab.root / "slow-finished").exists() and not (lab.root / "slow-expired").exists()
        lab.save(lab.root / "gate-evidence.json", {"entered": True, "release": False, "finished": False, "expired": False,
                 "peer": peer_during})
    finally:
        release.touch()
    await_token("subject", "while-blocked")
    assert (lab.root / "slow-finished").is_file() and not (lab.root / "slow-expired").exists()
    read("subject", "cancel")
    emit("canceled")
    await_token("peer", "canceled")
    read("subject", "subscribe")
    emit("resumed")
    await_token("peer", "resumed")
    await_token("subject", "resumed")

    tokens = [before, "slow", "while-blocked", "canceled", "resumed"]
    subject, peer = read("subject"), read("peer")
    expected_peer = [(c, t) for t in tokens for c in ("first", "second")]
    expected_subject = []
    for callback, token in expected_peer:
        if token != "canceled":
            expected_subject.append((callback, token))
        if token == "slow" and callback == "first":
            expected_subject.append(("finished", token))
    assert [tuple(row[:2]) for row in subject] == expected_subject, subject
    assert [tuple(row[:2]) for row in peer] == expected_peer, peer
    peer_payloads = {(c, t): row for c, t, row in peer}
    for callback, token, row in subject:
        assert row == peer_payloads["first", token] == peer_payloads["second", token], (callback, row)

    def log_history():
        rows = query(lab.db, "SELECT message,source_domain FROM hub_logs WHERE message LIKE ?",
                     ("lab-rust-slow-callback-%",))
        return rows if len(rows) >= len(tokens) else None

    rows = wait_for(log_history, "independent committed log history")
    assert Counter(rows) == Counter(("lab-rust-slow-callback-" + t, "producer") for t in tokens)
    lab.save(lab.root / "callback-evidence.json", {"subject":subject,"peer":peer,"history":rows})
    return {"peer_progress_while_subject_callback_blocked": True, "subject_finished_once": True,
            "subject_delivered": 4, "peer_delivered": 5, "cancel_window_peer_only": 1,
            "independent_history_rows": len(rows)}
