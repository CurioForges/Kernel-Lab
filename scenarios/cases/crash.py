import hashlib
import json
import subprocess
import time
from oracles.ledger import executions, query, snapshot, check_load
from scenarios.common import require

CASE = {'id': 'crash', 'title': 'Crash recovery / stale outbox regression', 'families': ['D05', 'D08'], 'scope': 'partial family sample', 'platforms': ['linux'], 'sources': ['scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'controller/lab.py']}

def run(lab):
    lab.attach("worker0")
    with (lab.root / "interrupted-call.log").open("wb") as out:
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("worker0.echo", "Echo", {"id": "crash", "mode": "sleep"})],
                                  cwd=lab.root, env=lab.env, stdout=out, stderr=out)
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                rows = executions(lab.root)
                if rows:
                    mid = rows[0]["message_id"]
                    if query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,)) == [("started",)] and query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE delivery_id=?", (mid,))[0][0] > 0:
                        break
                time.sleep(.05)
            else:
                raise RuntimeError("fault cutpoint not reached: started + independent execution + persisted outbox")
            lab.save(lab.root / "before-crash.json", {"message_id": mid, "status": "started", "outbox": query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE delivery_id=?", (mid,))[0][0]})
            lab.kill("started with persisted outbox")
        finally:
            if caller.poll() is None:
                try:
                    caller.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    caller.kill()
                    caller.wait(timeout=5)
    checks = []
    for i in range(2):
        lab.start()
        lab.attach("worker0", "restart" + str(i))
        require(lab.echo("fresh-" + str(i)), "completed")
        audit = query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (mid,))
        assert len(audit) == 1 and audit[0][0] == "execution_failed", audit
        assert json.loads(audit[0][1])["error"] == "kernel_restarted_with_inflight_delivery", audit
        assert json.loads(audit[0][1])["execution_outcome"] == "unknown", audit
        assert not query(lab.db, "SELECT message_id FROM messages WHERE message_id=?", (mid,))
        assert sum(x["id"] == "crash" for x in executions(lab.root)) == 1, "old message replayed"
        checks.append({"restart": i + 1, "old_outbox": query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE delivery_id=?", (mid,))[0][0], "ledger": snapshot(lab.db)})
        lab.save(lab.root / "recovery-checks.json", checks)
        if i == 0:
            lab.kill("second restart to verify stale outbox remains cleared")
    assert all(c["old_outbox"] == 0 and c["ledger"]["outbox"] == 0 for c in checks), checks
    return checks
