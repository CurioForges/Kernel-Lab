"""Verify four Python/Node issuer and receiver pairs against independent records."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "sdk_pair_routing", "title": "Native Python and Node SDK single-target routing",
    "families": ["L01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_pair_probe.py", "domains/nodejs/sdk_pair_probe.cjs",
                "oracles/ledger.py", "scenarios/cases/delivery_policy_trajectories.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py"],
}
FROZEN_NODE_SHA = "d304b974509fe724f038a013a49d2f91dcb3acf645550e6c327fe2af8f5206b1"


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def run_pairs(lab, languages, combinations, rust_binary=None):
    node = shutil.which("node")
    assert node and os.getenv("LAB_NODE_SDK"), "Node binary and pinned SDK entry are required"
    entry = Path(os.environ["LAB_NODE_SDK"]).resolve(strict=True)
    sdk_sha = hashlib.sha256(entry.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert sdk_sha == FROZEN_NODE_SHA, "wrong Node SDK"
    repo = Path(__file__).resolve().parents[2]
    roles = tuple(f"{lang}_{role}" for lang in languages for role in ("source", "target"))
    for role in roles:
        if role.startswith("node"):
            command = node
            args = [str(repo / "domains/nodejs/sdk_pair_probe.cjs"), str(entry), role, str(lab.root)]
        elif role.startswith("rust"):
            command = str(rust_binary)
            args = [role, str(lab.root)]
        else:
            command = sys.executable
            args = [str(repo / "domains/python/sdk_pair_probe.py"), role, str(lab.root)]
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": command, "args": args,
                        "working_dir": str(lab.root), "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, (role, reply)
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", f"{role}.work", "--json")[1]
                 .get("data", {}).get("count"), role + " ready")

    expected = {role: [] for role in roles}
    ids = set()
    evidence = []
    for issuer, receiver in combinations:
        target_role = receiver + "_target"
        target = target_role + ".work"
        data = {"variant": issuer + "-" + receiver, "nested": [None, False, 0, {"value": "\u30c6\u30b9\u30c8"}]}
        outer = require(lab.call(issuer + "_source.drive", "Drive", {"target": target, "input": data}),
                        "completed")["data"]
        mid = outer["sent_id"]
        reply = outer["result"]
        assert mid and mid not in ids and reply["message_id"] == mid, outer
        assert reply["status"] == "completed" and reply["data"] == {"echo": data}, reply
        ids.add(mid)
        expected[target_role].append({"receiver": target_role, "id": mid, "input": data})
        for role in roles:
            for suffix in ("entries", "effects"):
                assert records(lab.root / f"{role}-{suffix}.jsonl") == expected[role], (role, suffix, mid)
        ledger = state(lab.db, mid)
        assert not ledger["live"] and not ledger["outbox"], ledger
        assert len(ledger["audit"]) == 1, ledger
        status, payload = ledger["audit"][0]
        assert status == "completed" and json.loads(payload) == reply["data"], ledger
        evidence.append({"issuer": issuer, "receiver": receiver, "target": target, "id": mid,
                         "status": status, "data": reply["data"], "entry_count": 1, "effect_count": 1})
    return {"pairs": evidence, "node_sdk_canonical_sha256": sdk_sha,
            "node_version": subprocess.check_output([node, "--version"], text=True, timeout=5).strip()}


def run(lab):
    languages = ("python", "node")
    return run_pairs(lab, languages, [(issuer, receiver) for issuer in languages for receiver in languages])
