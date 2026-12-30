"""Abort a real successful terminal audit INSERT; success must not be published."""
import json
import sqlite3
from contextlib import closing
from oracles.ledger import executions, query, snapshot
from oracles.transaction_fault import check_terminal
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {'id': 'terminal_write_failure', 'title': 'Durable terminal transaction abort', 'families': ['D06'], 'scope': 'partial family sample', 'platforms': ['linux', 'windows'], 'sources': ['controller/lab.py', 'scenarios/common.py', 'domains/python/probe.py', 'oracles/ledger.py', 'oracles/transaction_fault.py', 'scenarios/terminal_delete_fixture.py', 'oracles/recovery.py', 'scenarios/recovery_fixture.py']}


def run(lab):
    lab.attach('worker0')
    baseline = require(lab.echo('before-fault'), 'completed')['message_id']
    marker = 'lab_terminal_abort'
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
        conn.execute("CREATE TRIGGER lab_abort_audit BEFORE INSERT ON audit WHEN NEW.target='worker0.echo' AND NEW.status='completed' BEGIN SELECT RAISE(ABORT,'lab_terminal_abort'); END")
        conn.commit()
        assert conn.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name='lab_abort_audit'").fetchone()[0] == 1
        try:
            rc, reply = lab.echo('faulted-terminal')
            seen = [r for r in executions(lab.root) if r['id'] == 'faulted-terminal']
            ids = [r['message_id'] for r in seen]
            success = sum(query(lab.db,"SELECT count(*) FROM audit WHERE message_id=? AND status='completed'",(mid,))[0][0] for mid in ids)
            check_terminal(reply, seen, success, marker)
            assert rc != 0, rc
            mid = ids[0]
            before = {'live':query(lab.db,'SELECT status FROM messages WHERE message_id=?',(mid,)), 'audit':query(lab.db,'SELECT status FROM audit WHERE message_id=?',(mid,)), 'outbox':query(lab.db,'SELECT count(*) FROM kernel_outbox WHERE delivery_id=?',(mid,))[0][0]}
            # A failed terminal transaction must not partially delete the original live row/outbox.
            assert before['live'] == [('started',)] and before['outbox'] == 1 and not before['audit'], before
        finally:
            conn.execute('DROP TRIGGER lab_abort_audit')
            conn.commit()
    termination = abort_owned_kernel(lab, 'recover after verified terminal transaction abort')
    lab.start()
    lab.attach('worker0','restarted')
    require(lab.echo('after-fault'),'completed')
    rows = query(lab.db,'SELECT status,data FROM audit WHERE message_id=?',(mid,))
    assert len(rows)==1 and rows[0][0]=='execution_failed', rows
    error = json.loads(rows[0][1])
    assert error.get('execution_outcome')=='unknown' and error.get('error')=='kernel_restarted_with_inflight_delivery', error
    assert query(lab.db,'SELECT status FROM audit WHERE message_id=?',(baseline,)) == [('completed',)]
    assert [r['id'] for r in executions(lab.root)] == ['before-fault','faulted-terminal','after-fault']
    snap=snapshot(lab.db)
    assert snap['integrity']==[('ok',)] and snap['live']==snap['outbox']==0 and not snap['duplicate_terminal'], snap
    return {'injection':'SQLite BEFORE INSERT RAISE(ABORT), not power loss','marker':marker,'reply':reply,'before_restart':before,'recovery':error,'ledger':snap, 'host_termination':termination}
