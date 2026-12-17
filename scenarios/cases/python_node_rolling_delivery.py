"""A real Python SDK caller receives a Node worker's old result after cutover."""
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from oracles.ledger import jsonl, snapshot
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.cases.sdk_pair_routing import FROZEN_NODE_SHA
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "python_node_rolling_delivery", "title": "Python SDK receives delayed Node old-generation result",
    "families": ["M02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_pair_probe.py", "domains/nodejs/rolling_contract_probe.cjs",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/cases/sdk_pair_routing.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py", "oracles/ledger.py",
                "domains/python/discovery_client.py"],
}


def run(lab):
    entry = Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    sdk_sha = hashlib.sha256(entry.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert sdk_sha == FROZEN_NODE_SHA
    node = shutil.which("node")
    assert node, "native Node executable required"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_pair_probe.py"
    def spec(lab, generation):
        cfg = lab.root / f"{generation}.json"
        probe = fixture.parents[1] / "nodejs/rolling_contract_probe.cjs"
        lab.save(cfg, {"domain_id": "worker", "command": node, "working_dir": str(lab.root),
                       "args": [str(probe), str(entry), generation, str(lab.root)], "auto_restart": False})
        return str(cfg)

    for name in ("pyheld", "pynew"):
        cfg = lab.root / f"{name}.json"
        lab.save(cfg, {"domain_id": name, "command": sys.executable, "args": [str(fixture), name, str(lab.root)],
                       "env": {"PYTHONPATH": str(lab.sdk)},
                       "working_dir": str(lab.root), "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(cfg))[0] == 0
        lab.names.add(name)
        wait_for(lambda: lab.ctl("handlers", "--target", f"{name}.drive", "--json")[1]
                 .get("data", {}).get("count"), name + " ready")
    assert lab.ctl("attach", "--spec", spec(lab, "old"))[0] == 0
    lab.names.add("worker")
    wait_for(lambda: lab.ctl("handlers", "--target", "worker.work", "--json")[1]
             .get("data", {}).get("count"), "old Node ready")

    control = lab.root / "roll-observer.json"
    lab.save(control, {"domain_id": "rollobserver", "command": sys.executable,
                       "args": [str(fixture.parents[1] / "python/discovery_client.py"), "rollobserver"],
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
        held, replyfile = spawn(stack, "py-old-call", drive("pyheld", {"legacy": "held"}))
        held_entry, = wait_for(lambda: rows("old", "entered"), "old Node entered")
        old = held_entry["id"]
        wait_for(lambda: [row[0] for row in state(lab.db, old)["live"]] == ["started"],
                 "old durable Started")
        update, updatefile = spawn(stack, "py-rolling-update",
                                   ("control", "update", "worker", "--spec", spec(lab, "new"), "--pipe", lab.pipe))
        wait_for((lab.root / "candidate-at-start").is_file, "new Node readiness gate")
        assert held.poll() is None and update.poll() is None and not rows("new", "entered")
        assert published("legacy") == old_instance

        rc, result = lab.cli(*drive("pynew", {"legacy": "while-not-ready"}), timeout=5)
        assert rc == 0, result
        pred = terminal(result, {"old_result": "while-not-ready"})
        (lab.root / "candidate-ready").touch(exist_ok=False)
        # Observe publication through public discovery, without submitting rejected duplicates.
        new_instance = wait_for(lambda: published("current"), "new Node contract published", seconds=3)
        assert new_instance != old_instance
        rc, result = lab.cli(*drive("pynew", {"current": "after-switch"}), timeout=5)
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
    return {"issuer": "python", "receiver": "node", "node_sdk_canonical_sha256": sdk_sha,
            "old_held": old, "old_while_candidate_not_ready": pred, "new_while_old_held": new,
            "old_terminal_released_after_new_verified": True, "effects": 3, "ledger": snap}
