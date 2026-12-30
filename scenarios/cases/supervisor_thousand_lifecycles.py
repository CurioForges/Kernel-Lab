"""One thousand complete lifecycles with alternated healthy and failed updates."""
import time

from oracles.ledger import executions, snapshot
import json
from scenarios.cases.candidate_startup_rejections import has_running_pid
from scenarios.common import require

CASE = {
    "id": "supervisor_thousand_lifecycles", "title": "1,000 mixed attach/update/detach cycles keep exactly the intended route",
    "families": ["J14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py",
                "scenarios/cases/candidate_startup_rejections.py", "scenarios/common.py"],
}


def run(lab):
    expected = []
    generations = []
    choices = ["new", "fail"] * 500

    def catalog():
        rc, reply = lab.ctl("handlers", "--domain", "worker0", "--view", "directory", "--json")
        assert rc == 0, reply
        return reply["data"]["handlers"]

    def domains():
        rc, reply = lab.ctl("list")
        assert rc == 0, reply
        return {r["domain_id"]: r for r in reply["data"]["domains"]}

    def call(label, gen):
        data = require(lab.echo(label), "completed")["data"]
        assert data["generation"] == gen, data
        expected.append((label, gen))

    def exited(pid):
        end = time.monotonic() + 5
        while has_running_pid(pid) and time.monotonic() < end:
            time.sleep(.04)
        assert not has_running_pid(pid), pid

    for i, candidate in enumerate(choices):
        lab.attach("worker0")
        old = domains()["worker0"]["pid"]
        routes = catalog()
        assert old > 0 and len(routes) == 3, (old, routes)
        first = next(r["instance_id"] for r in routes if r["target"] == "worker0.echo")
        assert not generations or first > generations[-1]
        generations.append(first)
        call(f"cycle-{i}-old", "old")
        rc, result = lab.attach("worker0", candidate, update=True)
        active = domains()["worker0"]
        if candidate == "new":
            assert rc == 0 and active["pid"] != old, result
            assert result["data"]["instance_id"] > first
            generations.append(result["data"]["instance_id"])
            exited(old)
        else:
            assert rc != 0 and result["error"] == "update_failed" and active["pid"] == old, result
        call(f"cycle-{i}-active", "new" if candidate == "new" else "old")
        assert lab.ctl("detach", "worker0")[0] == 0
        lab.names.remove("worker0")
        assert "worker0" not in domains() and not catalog(), "detached domain remained in public projections"
        exited(active["pid"])
        require(lab.echo(f"cycle-{i}-detached"), "target_invalid")
        with (lab.root / "completed-cycles.jsonl").open("a", encoding="utf-8") as out:
            out.write(json.dumps({"cycle": i, "candidate": candidate, "old_pid": old,
                                  "active_pid": active["pid"], "old_generation": first,
                                  "active_generation": generations[-1]}) + "\n")
    assert [(r["id"], r["generation"]) for r in executions(lab.root)] == expected
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0, ledger
    assert not ledger["duplicate_terminal"]
    return {"cycles": len(choices), "failed_candidates": choices.count("fail"),
            "observed_distinct_generations": len(generations), "claimed_resource_leak_trend": False}
