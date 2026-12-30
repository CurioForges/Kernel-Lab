"""Abort a real Durable outbox INSERT before the admission transaction commits."""
import sqlite3
from contextlib import closing
from oracles.ledger import executions, query, snapshot
from oracles.transaction_fault import check_admission
from scenarios.common import require

CASE = {'id': 'outbox_write_failure', 'title': 'Durable admission transaction abort', 'families': ['D01'], 'scope': 'partial family sample', 'platforms': ['linux', 'windows'], 'sources': ['controller/lab.py', 'scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'oracles/transaction_fault.py']}


def run(lab):
    lab.attach('worker0')
    require(lab.echo('before-fault'), 'completed')
    audit_before = query(lab.db, "SELECT message_id,status FROM audit WHERE message_type='Echo' ORDER BY message_id")
    assert len(audit_before) == 1 and audit_before[0][1] == 'completed', audit_before
    marker = 'lab_outbox_abort'
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
        conn.execute("CREATE TRIGGER lab_abort_outbox BEFORE INSERT ON kernel_outbox WHEN NEW.delivery_id IS NOT NULL AND json_extract(NEW.frame,'$.target')='worker0.echo' BEGIN SELECT RAISE(ABORT,'lab_outbox_abort'); END")
        conn.commit()
        assert conn.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name='lab_abort_outbox'").fetchone()[0] == 1
        try:
            rc, reply = lab.echo('faulted-admission')
            seen = [r for r in executions(lab.root) if r['id'] == 'faulted-admission']
            live = query(lab.db,"SELECT count(*) FROM messages WHERE target='worker0.echo'")[0][0]
            pending = query(lab.db,"SELECT count(*) FROM kernel_outbox WHERE delivery_id IS NOT NULL")[0][0]
            check_admission(reply, seen, live, pending, marker)
            assert rc != 0, rc
            audit_after = query(lab.db, "SELECT message_id,status FROM audit WHERE message_type='Echo' ORDER BY message_id")
            assert audit_after == audit_before, (audit_before, audit_after)
        finally:
            conn.execute('DROP TRIGGER lab_abort_outbox')
            conn.commit()
    require(lab.echo('after-fault'), 'completed')
    assert [r['id'] for r in executions(lab.root)] == ['before-fault','after-fault']
    snap = snapshot(lab.db)
    assert snap['integrity'] == [('ok',)] and snap['live'] == snap['outbox'] == 0 and not snap['duplicate_terminal'], snap
    return {'injection':'SQLite BEFORE INSERT RAISE(ABORT), not SQLITE_FULL or power loss','marker':marker,'faulted_live_rows':live,'faulted_pending_rows':pending,'faulted_handler_entries':len(seen),'echo_audit_unchanged':audit_after == audit_before,'reply':reply,'executions':executions(lab.root),'ledger':snap}
