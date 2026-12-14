"""Pause target IPC reads, observe durable disk backlog, then drain."""
import subprocess
import sys
import time
from pathlib import Path
from oracles.backpressure import check_paused, check_pressure
from oracles.ledger import jsonl,query,snapshot
from scenarios.common import require

CASE={'id':'durable_backpressure','title':'Durable slow consumer backlog and isolation','families':['E01'],'scope':'partial family sample','platforms':['linux'],'sources':['controller/lab.py','domains/wire/pressure.py','domains/python/probe.py','oracles/backpressure.py','oracles/ledger.py','scenarios/common.py']}

def wait_for(path,seconds):
    deadline=time.monotonic()+seconds
    while not path.exists():
        if time.monotonic()>=deadline: raise RuntimeError(f'fixture did not reach {path.name}')
        time.sleep(.05)

def probe_while_paused(lab,queued,bytes_,reads):
    started=time.monotonic()
    try:
        rc,reply=lab.cli(*lab.call_args('worker0.echo','Echo',{'id':'during-pressure','mode':'echo'}),timeout=5)
        probe_completed=rc==0 and reply.get('status')=='completed' and reply.get('data',{}).get('id')=='during-pressure'
        timed_out=False
    except subprocess.TimeoutExpired:
        probe_completed=False
        timed_out=True
    paused={'queued':queued,'bytes':bytes_,'read_count':reads,'probe_completed':probe_completed,
            'probe_timed_out':timed_out,'probe_seconds':time.monotonic()-started}
    lab.save(lab.root/'before-crash.json',paused)
    check_paused(paused)
    return paused

def run(lab):
    n,size=96,65536
    lab.attach('worker0');require(lab.echo('before-pressure'),'completed')
    try:
        for role in ('slow','flood'):
            spec={'domain_id':role,'command':sys.executable,'working_dir':str(lab.root),'args':[str(Path(__file__).resolve().parents[2]/'domains/wire/pressure.py'),str(lab.root),role,str(n),str(size)],'auto_restart':False}
            p=lab.root/(role+'.json');lab.save(p,spec)
            rc,reply=lab.ctl('attach','--spec',str(p))
            if rc!=0:raise RuntimeError(f'fixture attach failed: {reply}')
            lab.names.add(role)
            if role=='slow':wait_for(lab.root/'slow-paused',8)
        wait_for(lab.root/'flood-submitted',10)
        deadline=time.monotonic()+8
        while True:
            queued,bytes_=query(lab.db,"SELECT count(*),coalesce(sum(length(frame)),0) FROM kernel_outbox WHERE delivery_id IS NOT NULL AND json_extract(frame,'$.target')='slow.sink'")[0]
            if bytes_>2*1024*1024:break
            if time.monotonic()>=deadline:raise RuntimeError('durable backlog threshold not observed')
            time.sleep(.05)
        reads=len(jsonl(lab.root/'slow-executions.jsonl'))
        if reads or (lab.root/'slow-release').exists():raise RuntimeError('consumer was not paused')
        paused=probe_while_paused(lab,queued,bytes_,reads)
        (lab.root/'slow-release').touch()
        wait_for(lab.root/'flood-done',20);wait_for(lab.root/'slow-done',5)
        return check_pressure(n,size,paused,jsonl(lab.root/'slow-executions.jsonl'),jsonl(lab.root/'flood-receipts.jsonl'),query(lab.db,"SELECT message_id,status FROM audit WHERE message_type='Flood'"),snapshot(lab.db))
    finally:
        (lab.root/'slow-release').touch()
