import json
import subprocess
import time
from oracles.ledger import executions, query, snapshot
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {'id': 'crash', 'title': 'Crash recovery / stale outbox regression', 'families': ['D05', 'D08'], 'scope': 'partial family sample', 'platforms': ['linux', 'windows'], 'sources': ['scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'controller/lab.py', 'scenarios/terminal_delete_fixture.py', 'scenarios/recovery_fixture.py', 'oracles/recovery.py', 'oracles/transaction_fault.py']}

def run(lab):
    lab.attach("worker0")
    prior = require(lab.echo("previously-completed"), "completed")
    prior_id = prior["message_id"]
    def read_audit(message_id):
        return query(lab.db, "SELECT status,data FROM audit WHERE message_id=?", (message_id,))
    prior_audit = read_audit(prior_id)
    assert len(prior_audit) == 1 and prior_audit[0][0] == "completed", prior_audit
    assert json.loads(prior_audit[0][1]) == prior["data"], prior_audit
    with (lab.root / "interrupted-call.log").open("wb") as out:
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args("worker0.echo", "Echo", {"id": "crash", "mode": "sleep"})],
                                  cwd=lab.root, env=lab.env, stdout=out, stderr=out)
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                rows = [r for r in executions(lab.root) if r["id"] == "crash"]
                if rows:
                    mid = rows[0]["message_id"]
                    if query(lab.db, "SELECT status FROM messages WHERE message_id=?", (mid,)) == [("started",)] and query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE delivery_id=?", (mid,))[0][0] > 0:
                        break
                time.sleep(.05)
            else:
                raise RuntimeError("fault cutpoint not reached: started + independent execution + persisted outbox")
            lab.save(lab.root / "before-crash.json", {"message_id": mid, "status": "started", "outbox": query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE delivery_id=?", (mid,))[0][0]})
            termination = abort_owned_kernel(lab, "started with persisted outbox")
        finally:
            if caller.poll() is None:
                try:
                    caller.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    caller.kill()
                    caller.wait(timeout=5)
    checks = []
    recovered_audit = None
    for i in range(2):
        lab.start()
        lab.attach("worker0", "restart" + str(i))
        require(lab.echo("fresh-" + str(i)), "completed")
        audit = read_audit(mid)
        assert len(audit) == 1 and audit[0][0] == "execution_failed", audit
        assert json.loads(audit[0][1])["error"] == "kernel_restarted_with_inflight_delivery", audit
        assert json.loads(audit[0][1])["execution_outcome"] == "unknown", audit
        assert read_audit(prior_id) == prior_audit, "previous successful audit changed"
        if recovered_audit is None:
            recovered_audit = audit
        else:
            assert audit == recovered_audit, "recovered failure audit changed"
        assert not query(lab.db, "SELECT message_id FROM messages WHERE message_id=?", (mid,))
        assert sum(x["id"] == "crash" for x in executions(lab.root)) == 1, "old message replayed"
        checks.append({"restart": i + 1, "termination": termination, "prior_audit_unchanged": True, "recovered_audit": audit, "old_outbox": query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE delivery_id=?", (mid,))[0][0], "ledger": snapshot(lab.db)})
        assert checks[-1]["old_outbox"] == 0 and checks[-1]["ledger"]["outbox"] == 0, checks[-1]
        lab.save(lab.root / "recovery-checks.json", checks)
        if i == 0:
            abort_owned_kernel(lab, "second restart to verify stale outbox remains cleared")
    return checks
