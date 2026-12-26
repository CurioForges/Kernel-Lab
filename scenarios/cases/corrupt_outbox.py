"""A malformed persisted outbox must be rejected before startup cleanup."""
import sqlite3
from contextlib import closing
from oracles.ledger import executions, snapshot
from oracles.recovery import recovered
from scenarios.recovery_fixture import crash_started, state, rejected_start
from scenarios.common import require
from scenarios.terminal_delete_fixture import abort_owned_kernel

CASE={'id':'corrupt_outbox','title':'Corrupt persisted outbox rejected before cleanup','families':['D11'],'scope':'partial family sample','platforms':['linux','windows'],'sources':['controller/lab.py','domains/python/probe.py','scenarios/common.py','scenarios/recovery_fixture.py','oracles/ledger.py','oracles/recovery.py','scenarios/terminal_delete_fixture.py','oracles/transaction_fault.py']}


def run(lab):
    mid,(row,frame,priority)=crash_started(lab, terminate=abort_owned_kernel); attempts=[]
    with closing(sqlite3.connect(lab.db,timeout=5)) as conn:
        for column,bad,original in [('frame','{broken',frame),('priority',99,priority),('delivery_id','invalid-message-id',mid)]:
            conn.execute(f'UPDATE kernel_outbox SET {column}=? WHERE id=?',(bad,row));conn.commit()
            try:
                before=state(lab.db,mid)
                raw=conn.execute('SELECT delivery_id,priority,frame FROM kernel_outbox WHERE id=?',(row,)).fetchall()
                failure=rejected_start(lab,f'outbox:{row}')
                assert state(lab.db,mid)==before, 'corrupt startup altered live or audit records'
                assert conn.execute('SELECT delivery_id,priority,frame FROM kernel_outbox WHERE id=?',(row,)).fetchall()==raw, 'corrupt startup erased evidence'
                attempts.append({'column':column,'rejection':failure,'preserved':True,'before':before,'after':state(lab.db,mid),'raw':raw})
            finally:
                conn.execute(f'UPDATE kernel_outbox SET {column}=? WHERE id=?',(original,row));conn.commit()
    lab.save(lab.root/'outbox-corruption-checks.json', {'message_id':mid,'attempts':attempts})
    lab.start();lab.attach('worker0','recovered')
    fresh=require(lab.echo('fresh'),'completed')
    after=state(lab.db,mid); recovered(after,executions(lab.root),mid)
    return {'message_id':mid,'attempts':attempts,'after':after,'fresh':fresh['message_id'],'ledger':snapshot(lab.db)}
