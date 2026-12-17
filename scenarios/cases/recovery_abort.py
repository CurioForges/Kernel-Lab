"""Abort startup recovery after live deletion and before terminal audit insertion."""
import sqlite3
from contextlib import closing
from oracles.ledger import executions, snapshot
from oracles.recovery import unchanged, recovered
from scenarios.recovery_fixture import crash_started, state, rejected_start
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE={'id':'recovery_abort','title':'Atomic recovery transaction abort and retry','families':['D09'],'scope':'partial family sample','platforms':['linux','windows'],'sources':['controller/lab.py','domains/python/probe.py','scenarios/common.py','scenarios/recovery_fixture.py','oracles/ledger.py','oracles/recovery.py', 'scenarios/terminal_delete_fixture.py', 'oracles/transaction_fault.py']}


def run(lab):
    mid,_=crash_started(lab, terminate=abort_owned_kernel); before=state(lab.db,mid)
    with closing(sqlite3.connect(lab.db,timeout=5)) as conn:
        conn.execute("CREATE TRIGGER lab_recovery_abort BEFORE INSERT ON audit WHEN NEW.status='execution_failed' BEGIN SELECT RAISE(ABORT,'lab_recovery_abort'); END")
        conn.commit()
        try:
            failure=rejected_start(lab,'lab_recovery_abort')
            unchanged(before,state(lab.db,mid))
        finally:
            conn.execute('DROP TRIGGER lab_recovery_abort');conn.commit()
    lab.start();lab.attach('worker0','recovered')
    require(lab.echo('fresh'),'completed')
    after=state(lab.db,mid); recovered(after,executions(lab.root),mid)
    return {'fault':'SQLite recovery audit INSERT abort','message_id':mid,'before':before,'failed_start':failure,'after':after,'ledger':snapshot(lab.db)}
