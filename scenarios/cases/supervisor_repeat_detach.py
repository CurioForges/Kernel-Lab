"""Repeated public detach must not create a generation or disturb an unrelated domain."""
from oracles.ledger import executions, query
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "supervisor_repeat_detach", "title": "Repeated detach keeps the target absent and the peer live",
    "families": ["J01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py",
                "scenarios/cases/rolling_generation_contracts.py"],
}


def run(lab):
    pids = {}
    for name in ("worker0", "worker1"):
        rc, r = lab.attach(name)
        assert rc == 0
        pids[name] = r["data"]["pid"]
    assert len(set(pids.values())) == 2 and all(map(has_running_pid, pids.values()))

    def route(name):
        rc, r = lab.ctl("handlers", "--target", name + ".echo", "--json")
        assert rc == 0 and r["ok"], r
        return r["data"]["handlers"]

    def domains():
        rc, r = lab.ctl("list")
        assert rc == 0 and r["ok"], r
        return {d["domain_id"]: d["pid"] for d in r["data"]["domains"]}

    [original] = route("worker1")
    retired, = route("worker0")
    assert retired["instance_id"] != original["instance_id"] and domains() == pids
    receipts = {}
    outcomes = []

    def call(tag, domain):
        reply = require(lab.echo(tag, target=domain + ".echo"), "completed")
        assert reply["data"] == {"id": tag, "role": domain, "generation": "old"}
        receipts[tag] = [domain, reply["message_id"]]

    call("target-before", "worker0")
    call("peer-before", "worker1")
    for name, expected, tag in [
        ("worker0", True, "first"), ("worker0", False, "repeat"), ("neverattached", False, "unknown")
    ]:
        rc, r = lab.ctl("detach", name)
        if expected:
            assert rc == 0 and r["ok"] and r["data"] == {"domain": name, "was_running": True}, r
        else:
            assert rc != 0 and not r["ok"] and r["error"] == "unknown_domain", r
        if tag == "first":
            lab.names.remove("worker0")
            wait_for(lambda: not has_running_pid(pids["worker0"]), "detached fixture exited")
        assert domains() == {"worker1": pids["worker1"]} and has_running_pid(pids["worker1"])
        assert not has_running_pid(pids["worker0"]) and not route("worker0") and not route("neverattached")
        peer, = route("worker1")
        assert peer["instance_id"] == original["instance_id"]
        call("peer-" + tag, "worker1")
        outcomes.append({"target": name, "outcome": "detached" if expected else r["error"]})

    rows = executions(lab.root)
    assert len(rows) == len(receipts) == len({v[1] for v in receipts.values()}) == 5
    assert {r["id"]: [r["role"], r["message_id"]] for r in rows} == receipts
    for role, mid in receipts.values():
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?", (mid,)) == [
            (role + ".echo", "completed")]
    return {"outcomes": outcomes, "pids": pids, "peer_instance": original["instance_id"],
            "retired_instance": retired["instance_id"], "receipts": receipts}
