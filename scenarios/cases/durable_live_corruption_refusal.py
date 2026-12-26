"""Refuse an isolated persisted live row with invalid status or JSON before recovery."""
import sqlite3
from contextlib import closing
from oracles.ledger import executions, query, snapshot
from oracles.recovery import recovered
from scenarios.common import require
from scenarios.recovery_fixture import crash_started, state, rejected_start
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE = {'id':'durable_live_corruption_refusal','title':'Invalid persisted live-row status or JSON refuses startup without repair','families':['D11'],'scope':'partial family sample','platforms':['linux','windows'],'sources':['controller/lab.py','domains/python/probe.py','scenarios/common.py','scenarios/recovery_fixture.py','oracles/ledger.py','oracles/recovery.py','scenarios/terminal_delete_fixture.py','oracles/transaction_fault.py']}


def run(lab):
    mid, _ = crash_started(lab, terminate=abort_owned_kernel)
    original = state(lab.db, mid)
    assert original['live'][0][0] == 'started' and len(original['outbox']) == 1 and not original['audit']
    checks = []
    with closing(sqlite3.connect(lab.db, timeout=5)) as conn:
        for index, (column, bad) in enumerate((('status', 'lab-invalid-state'), ('data', '{invalid-json'))):
            prior = conn.execute(f'SELECT {column} FROM messages WHERE message_id=?', (mid,)).fetchone()[0]
            conn.execute(f'UPDATE messages SET {column}=? WHERE message_id=?', (bad,mid)); conn.commit()
            try:
                before = state(lab.db, mid)
                assert before['live'][0][index] == bad and before['outbox'] == original['outbox'] and not before['audit']
                failure = rejected_start(lab, mid)
                after = state(lab.db, mid)
                assert after == before
                checks.append({'column':column,'bad':bad,'reason':failure,'before':before,'after':after})
            finally:
                conn.execute(f'UPDATE messages SET {column}=? WHERE message_id=?',(prior,mid)); conn.commit()
            assert state(lab.db,mid) == original
    lab.save(lab.root/'live-corruption-checks.json',{'message_id':mid,'original':original,'checks':checks})
    lab.start(); lab.attach('worker0','recovered')
    fresh = require(lab.echo('fresh'),'completed')
    after = state(lab.db,mid); recovered(after,executions(lab.root),mid)
    ledger = snapshot(lab.db)
    assert ledger['integrity']==[('ok',)] and ledger['live']==ledger['outbox']==0 and not ledger['duplicate_terminal']
    assert query(lab.db,'SELECT status FROM audit WHERE message_id=?',(fresh['message_id'],))==[('completed',)]
    return {'message_id':mid,'checks':checks,'fresh':fresh['message_id'],'after':after,'ledger':ledger}
