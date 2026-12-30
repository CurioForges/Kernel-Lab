"""A real Rust SDK caller receives a Python worker's old result after cutover."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from oracles.ledger import jsonl, snapshot
from scenarios.cases.rolling_generation_contracts import spec, wait_for
import tarfile
from pathlib import PurePosixPath
from scenarios.cases.rust_crate_documented_example import CRATE_SHA, FROZEN_FILES
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "rust_python_rolling_delivery", "title": "Rust SDK receives delayed Python old-generation result",
    "families": ["M02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/rust_rolling_delivery_probe.rs", "domains/python/rolling_contract_probe.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/cases/rust_crate_documented_example.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py", "oracles/ledger.py",
                "domains/python/discovery_client.py"],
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
    fixture = Path(__file__).resolve().parents[2] / "domains/rust_rolling_delivery_probe.rs"
    (root / "src").mkdir()
    shutil.copyfile(fixture, root / "src/main.rs")
    (root / "Cargo.toml").write_text("""[package]
name = "qualification-rust-rolling"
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


    for name in ("rustheld", "rustnew"):
        cfg = lab.root / f"{name}.json"
        lab.save(cfg, {"domain_id": name, "command": str(binary), "args": [name],
                       "working_dir": str(lab.root), "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(cfg))[0] == 0
        lab.names.add(name)
        wait_for(lambda: lab.ctl("handlers", "--target", f"{name}.drive", "--json")[1]
                 .get("data", {}).get("count"), name + " ready")
    assert lab.ctl("attach", "--spec", spec(lab, "old"))[0] == 0
    lab.names.add("worker")
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.work", "--json")[1]
             .get("data", {}).get("count"), "old Python ready")

    control = lab.root / "roll-observer.json"
    lab.save(control, {"domain_id": "rollobserver", "command": sys.executable,
                       "args": [str(fixture.parent / "python/discovery_client.py"), "rollobserver"],
                       "env": {"PYTHONPATH": str(lab.sdk)}, "working_dir": str(lab.root),
                       "auto_restart": False})
    assert lab.ctl("attach", "--spec", str(control))[0] == 0
    lab.names.add("rollobserver")
    wait_for(lambda: lab.ctl("handlers", "--target", "rollobserver.inspect", "--json")[1]
             .get("data", {}).get("count"), "observer ready")

    def published(key):
        report = require(lab.call("rollobserver.inspect", "Inspect",
                                  {"view": "full", "scope": "business", "target": "worker.work",
                                   "include_inactive": False}), "completed")["data"]
        assert report["status"] == "completed", report
        listing = report["data"]
        [row] = listing["handlers"]
        [message] = row["contract"]["messages"]
        if row["status"] == "active" and message["data_schema"]["required"] == [key]:
            return row["instance_id"]
        return None

    old_instance = published("legacy")
    assert old_instance

    def rows(gen, stage):
        return jsonl(lab.root / f"{gen}-{stage}.jsonl")

    def drive(target, data):
        return lab.call_args(target + ".drive", "Drive", {"target": "worker.work", "input": data})

    def terminal(outer, expected):
        assert outer["status"] == "completed", outer
        mid, result = outer["data"]["sent_id"], outer["data"]["result"]
        assert mid and result["message_id"] == mid and result["status"] == "completed", result
        assert result["data"] == expected, result
        s = state(lab.db, mid)
        assert not s["live"] and not s["outbox"], s
        [(status, body)] = s["audit"]
        assert status == "completed" and json.loads(body) == expected, s
        return mid

    def spawn(stack, label, args):
        path = lab.root / f"{label}.json"
        out = stack.enter_context(path.open("wb"))
        err = stack.enter_context((lab.root / f"{label}.stderr").open("wb"))
        opts = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        p = subprocess.Popen([str(lab.args.kernel), *args], cwd=lab.root, env=lab.env,
                             stdout=out, stderr=err, **opts)
        def cleanup():
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
        stack.callback(cleanup)
        return p, path

    with ExitStack() as stack:
        held, replyfile = spawn(stack, "rust-old-call", drive("rustheld", {"legacy": "held"}))
        held_entry, = wait_for(lambda: rows("old", "entered"), "old Python entered")
        old = held_entry["id"]
        wait_for(lambda: [row[0] for row in state(lab.db, old)["live"]] == ["started"],
                 "old durable Started")
        update, updatefile = spawn(stack, "rust-rolling-update",
                                   ("control", "update", "worker", "--spec", spec(lab, "new"), "--pipe", lab.pipe))
        wait_for((lab.root / "candidate-at-start").is_file, "new Python readiness gate")
        assert held.poll() is None and update.poll() is None and not rows("new", "entered")
        assert published("legacy") == old_instance

        rc, result = lab.cli(*drive("rustnew", {"legacy": "while-not-ready"}), timeout=5)
        assert rc == 0, result
        pred = terminal(result, {"old_result": "while-not-ready"})
        (lab.root / "candidate-ready").touch(exist_ok=False)
        # Observe publication through public discovery, without submitting rejected duplicates.
        new_instance = wait_for(lambda: published("current"), "new Python contract published", seconds=3)
        assert new_instance != old_instance
        rc, result = lab.cli(*drive("rustnew", {"current": "after-switch"}), timeout=5)
        assert rc == 0, result
        new = terminal(result, {"new_result": "after-switch"})
        assert held.poll() is None and not any(row["id"] == old for row in rows("old", "effect"))
        s = state(lab.db, old)
        assert [row[0] for row in s["live"]] == ["started"] and len(s["outbox"]) == 1 and not s["audit"]
        (lab.root / "release-old").touch(exist_ok=False)
        assert held.wait(timeout=5) == 0
        assert terminal(json.loads(replyfile.read_text(encoding="utf-8")), {"old_result": "held"}) == old
        assert update.wait(timeout=5) == 0, updatefile.read_text(encoding="utf-8")
        assert len({old, pred, new}) == 3
        before = {"id": pred, "generation": "old", "input": "while-not-ready"}
        after = {"id": new, "generation": "new", "input": "after-switch"}
        assert rows("old", "entered") == [held_entry, before] and rows("old", "effect") == [before, held_entry]
        assert rows("new", "entered") == rows("new", "effect") == [after]
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and not snap["duplicate_terminal"] and snap["live"] == snap["outbox"] == 0
    return {"issuer": "rust", "receiver": "python", "rust_crate_sha256": CRATE_SHA,
            "old_held": old, "old_while_candidate_not_ready": pred, "new_while_old_held": new,
            "old_terminal_released_after_new_verified": True, "effects": 3, "ledger": snap}
