"""Valid out-of-band control replies do not become business receipts."""
from oracles.ledger import executions, query
from scenarios.common import require


CASE = {
    "id": "control_reply_business_boundary",
    "title": "Successful native control operations and business receipts stay distinct",
    "families": ["K07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "oracles/ledger.py", "scenarios/common.py"],
}


def run(lab):
    def audit():
        return query(lab.db, "SELECT message_id,target,status FROM audit ORDER BY message_id")

    def control(label, *args):
        before = audit()
        rc, reply = lab.ctl(*args)
        assert rc == 0 and reply["ok"] is True and type(reply["id"]) is int, reply
        assert "message_id" not in reply and "logical_id" not in reply and "status" not in reply, reply
        after = audit()
        checks[label] = {"before": before, "after": after, "reply": reply}
        return reply["data"]

    def echo(label):
        result = require(lab.echo(label), "completed")
        assert result["data"] == {"id": label, "role": "worker0", "generation": "old"}
        assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?",
                     (result["message_id"],)) == [("worker0.echo", "completed")]
        return result["message_id"]

    lab.attach("worker0")
    checks = {}
    ids = [echo("before-controls")]
    assert control("ping", "ping")["pong"] is True
    rows = control("query", "list")["domains"]
    assert any(x["domain_id"] == "worker0" and x["status"].lower() == "active" for x in rows)
    ids.append(echo("after-query"))
    lab.attach("worker1")
    assert any(x["domain_id"] == "worker1" for x in control("before-detach", "list")["domains"])
    control("lifecycle", "detach", "worker1")
    lab.names.remove("worker1")
    assert all(x["domain_id"] != "worker1" for x in control("after-detach", "list")["domains"])
    ids.append(echo("after-detach"))
    assert all(r["before"] == r["after"] for r in checks.values()), checks
    assert [x["message_id"] for x in executions(lab.root)] == ids
    assert len(set(ids)) == len(ids)
    lab.save(lab.root / "control-business-checkpoints.json", checks)
    return {"controls_checked": list(checks), "business_ids": ids, "control_audit_unchanged": True}
