"""First ordinary SDK requests in two simultaneously live, independent Kernel instances."""
import json
from pathlib import Path
import sys

from oracles.ledger import jsonl, query
from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require
from scenarios.recovery_fixture import state

CASE = {
    "id": "sdk_parallel_kernel_sequences",
    "title": "Independent Kernel instances keep first SDK request identities distinct",
    "families": ["C06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/sdk_pair_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/recovery_fixture.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    source, receiver = "parallelsource", "paralleltarget"
    target = f"{receiver}.work"
    fixture = Path(__file__).resolve().parents[2] / "domains/python/sdk_pair_probe.py"
    second = type(lab)(lab.args, lab.root / "parallel", lab.sdk)

    def mount(instance, domain, handler):
        spec = instance.root / (domain + ".json")
        instance.save(spec, {"domain_id": domain, "command": sys.executable,
                            "args": [str(fixture), domain, str(instance.root)],
                            "working_dir": str(instance.root),
                            "env": {"PYTHONPATH": str(instance.sdk)}, "auto_restart": False})
        rc, reply = instance.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        instance.names.add(domain)
        def directory():
            rc, reply = instance.ctl("handlers", "--target", f"{domain}.{handler}", "--view", "directory", "--json")
            assert rc == 0, reply
            return reply["data"]["handlers"]
        row, = wait_for(directory, domain + " ready")
        assert row["instance_id"]

    sql = ("SELECT message_id,logical_id,seq,source_domain,target,policy,status,data "
           "FROM audit WHERE message_type='Work'")
    controls = [lab, second]
    samples, expected = [], []
    try:
        second.start()
        assert lab.db.resolve() != second.db.resolve() and lab.pipe != second.pipe
        assert lab.p.pid != second.p.pid
        for instance in controls:
            mount(instance, receiver, "work")
            mount(instance, source, "drive")
            assert query(instance.db, sql) == []
        for label, instance in zip(("original", "parallel_if_applicable"), controls):
            assert all(item.p.poll() is None and item.ctl("ping")[0] == 0 for item in controls)
            data = {"marker": label}
            outer = require(instance.call(f"{source}.drive", "Drive", {"target": target, "input": data}),
                            "completed")["data"]
            mid, result = outer["sent_id"], outer["result"]
            assert mid and result["message_id"] == mid
            assert result["status"] == "completed" and result["data"] == {"echo": data}
            row, = query(instance.db, sql)
            actual, logical, seq, src, route, policy, status, payload = row
            assert logical and type(seq) is int
            assert (actual, src, route, policy, status, json.loads(payload)) == (
                mid, source, target, "durable", "completed", result["data"])
            samples.append({"kernel_instance": label, "seq": seq, "message_id": mid, "logical_id": logical})
            expected.append((row, {"receiver": receiver, "id": mid, "input": data}))
        assert all(item.p.poll() is None and item.ctl("ping")[0] == 0 for item in controls)
        assert len({v["seq"] for v in samples}) == 1, samples
        assert len({v["logical_id"] for v in samples}) == len({v["message_id"] for v in samples}) == 2
        for instance, (row, effect) in zip(controls, expected):
            assert query(instance.db, sql) == [row]
            pending = state(instance.db, effect["id"])
            assert not pending["live"] and not pending["outbox"], pending
            for suffix in ("entries", "effects"):
                assert jsonl(instance.root / f"{receiver}-{suffix}.jsonl") == [effect]
        return {"samples": samples, "simultaneously_live_instances": 2,
                "physical_entries": 2, "business_effects": 2, "matching_terminal_rows": 2}
    finally:
        second.close()
