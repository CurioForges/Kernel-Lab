"""Fan-out, replay and persistence policy in a single raw source generation."""
import sys
import time
from pathlib import Path
from oracles.ledger import executions, jsonl, query, snapshot
from oracles.identity import check_identity

CASE = {'id':'wire_identity','title':'Raw fan-out, sequence replay and delivery policies','families':['B07','C02','C03','C05','C12'],'scope':'partial family sample','platforms':['linux'],'sources':['controller/lab.py','domains/wire/identity.py','domains/python/probe.py','oracles/ledger.py','oracles/identity.py']}


def run(lab):
    for name in ('worker0','worker1'):
        lab.attach(name)
    plans = []
    def send(label, seq, ident, targets, policy='durable'):
        plans.append({'label':label,'count':len(set(targets)),'frame':{'frame_type':'send','seq':seq,'targets':targets,'message_type':'Echo','delivery':policy,'params':{},'data':{'id':ident,'mode':'echo'}}})
    targets=['worker0.echo','absent.echo','worker0.echo','worker1.echo']
    send('fanout',2,'fan',targets)
    send('duplicate',2,'must-not-run',targets)
    send('volatile',3,'vol',['worker0.echo'],'volatile')
    send('volatile_repeat',3,'must-not-run',['worker0.echo'],'volatile')
    send('ephemeral',4,'eph',['worker0.echo'],'ephemeral')
    send('ephemeral_repeat',4,'eph',['worker0.echo'],'ephemeral')
    send('zero',0,'zero',['worker0.echo'])
    send('zero_repeat',0,'zero',['worker0.echo'])
    lab.save(lab.root/'wire-plan.json',plans)
    spec={'domain_id':'wire','command':sys.executable,'working_dir':str(lab.root),'args':[str(Path(__file__).resolve().parents[2]/'domains/wire/identity.py'),str(lab.root)],'auto_restart':False}
    path=lab.root/'wire.json'; lab.save(path,spec)
    rc,reply=lab.ctl('attach','--spec',str(path))
    if rc != 0: raise RuntimeError(f'raw fixture attach failed: {reply}')
    lab.names.add('wire')
    deadline=time.monotonic()+20
    while not (lab.root/'wire-done').is_file():
        if time.monotonic()>deadline: raise RuntimeError('wire fixture did not complete; inspect receipt trace and kernel log')
        time.sleep(.05)
    exchanges=jsonl(lab.root/'wire-receipts.jsonl')
    actual=executions(lab.root)
    audit=query(lab.db,"SELECT message_id,status FROM audit WHERE message_type='Echo'")
    verdict=check_identity(exchanges,actual,audit)
    snap=snapshot(lab.db)
    assert snap['integrity']==[('ok',)] and snap['live']==snap['outbox']==0 and not snap['duplicate_terminal'],snap
    return dict(verdict,ledger=snap)
