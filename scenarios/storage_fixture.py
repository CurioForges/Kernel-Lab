"""Shared attach and receipt helpers, without changing the original probe."""
import sys
import time
from pathlib import Path
from oracles.ledger import jsonl


def attach_storage(lab,role):
    spec={'domain_id':role,'command':sys.executable,'working_dir':str(lab.root),'args':[str(Path(__file__).resolve().parents[1]/'domains/python/storage_probe.py'),role,str(lab.root)],'env':{'PYTHONPATH':str(lab.sdk)},'auto_restart':False}
    p=lab.root/(role+'.json');lab.save(p,spec)
    rc,reply=lab.ctl('attach','--spec',str(p))
    if rc!=0:raise RuntimeError(f'storage fixture attach failed: {reply}')
    lab.names.add(role)
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        rc,reply=lab.ctl('handlers','--target',role+'.ops','--json')
        if rc==0 and reply.get('data',{}).get('count')==1:return
        time.sleep(.05)
    raise RuntimeError('storage fixture readiness not observed')


def op(kind,params,data=None):
    return {'type':kind,'params':params,'data':{} if data is None else data}


def call(lab,role,*ops):
    trace=lab.root/(role+'-receipts.jsonl')
    before=len(jsonl(trace)) if trace.exists() else 0
    rc,outer=lab.call(role+'.ops','StorageOps',{'ops':list(ops)})
    if rc!=0 or outer.get('status')!='completed':
        raise RuntimeError(f'storage fixture invocation failed: {outer}')
    reply=outer['data']['receipts']
    terminal={'completed','execution_failed','target_invalid','contract_invalid','response_contract_invalid'}
    if len(reply)!=len(ops) or any(r.get('status') not in terminal or not r.get('message_id') for r in reply):
        raise RuntimeError('no authoritative terminal storage receipt')
    rows=jsonl(trace)[before:]
    if len(rows)!=len(ops) or [r['operation'] for r in rows]!=list(ops) or [r['receipt'] for r in rows]!=reply:
        raise RuntimeError('storage fixture did not preserve complete matching receipts')
    return reply


def success(receipt):
    assert receipt['status']=='completed',receipt
    return receipt['data']
