"""Bound ordinary moderate schema registration and verification in a native host."""
import json
import threading
import time
import sys
from pathlib import Path
from oracles.ledger import jsonl, query, snapshot
from scenarios.common import require
from scenarios.cases.rolling_generation_contracts import wait_for

CASE={"id":"schema_moderate_resource_envelope","title":"Moderate local-reference verification with declared ordinary resource bounds","families":["B04"],"scope":"partial family sample","platforms":["windows","linux"],"sources":["controller/lab.py","domains/python/moderate_schema_resource_probe.py","domains/python/probe.py","oracles/ledger.py","scenarios/common.py","scenarios/cases/rolling_generation_contracts.py"]}

# Fixture acceptance envelopes only, not Kernel performance guarantees or limits.
FIELDS=24
MAX_REGISTRATION_SECONDS=10
MAX_CALL_SECONDS=5
MAX_ROOT_CPU_SECONDS=5
MAX_SAMPLED_RSS_DELTA_BYTES=64*1024*1024
SAMPLE_INTERVAL_SECONDS=.005


def run(lab):
    import psutil
    role='moderateschema'; target=role+'.inventory'
    root=lab.root
    names=[f'count_{i:02d}' for i in range(FIELDS)]
    data={name:i for i,name in enumerate(names)}
    schema={'type':'object','$defs':{'count':{'type':'integer','minimum':0,'maximum':1000}},'properties':{n:{'$ref':'#/$defs/count'} for n in names},'required':names,'additionalProperties':False}
    limits={'fields':FIELDS,'registration_seconds':MAX_REGISTRATION_SECONDS,'call_seconds':MAX_CALL_SECONDS,'cpu_seconds':MAX_ROOT_CPU_SECONDS,'sampled_rss_delta_bytes':MAX_SAMPLED_RSS_DELTA_BYTES,'sample_interval_seconds':SAMPLE_INTERVAL_SECONDS}
    lab.save(root/'schema-plan.json',{'schema':schema,'valid':data,'limits':limits,'scale':'moderate synthetic ordinary record, not admitted limit'})
    fixture=Path(__file__).resolve().parents[2]/'domains/python/moderate_schema_resource_probe.py'
    spec=root/'moderate.json'
    lab.save(spec,{'domain_id':role,'command':sys.executable,'working_dir':str(root),'args':[str(fixture),role,str(root)],'auto_restart':False,'env':{'PYTHONPATH':str(lab.sdk)}})
    lab.attach('worker0')
    prior=require(lab.echo('schema-before'),'completed')
    host=psutil.Process(lab.p.pid);birth=host.create_time()
    def sample():
        t=host.cpu_times();return {'ns':time.monotonic_ns(),'pid':host.pid,'birth':host.create_time(),'rss':host.memory_info().rss,'cpu_seconds':t.user+t.system}
    baseline=sample(); samples=[baseline]; stopped=threading.Event();errors=[]
    def monitor():
        try:
            while not stopped.wait(SAMPLE_INTERVAL_SECONDS):samples.append(sample())
        except Exception as e:errors.append(str(e))
    thread=threading.Thread(target=monitor,daemon=True);thread.start()
    try:
        t0=time.monotonic_ns();rc,res=lab.ctl('attach','--spec',str(spec));assert rc==0,res
        lab.names.add(role)
        def catalog():
            rc,r=lab.ctl('handlers','--target',target,'--view','full','--json');assert rc==0,r
            return r['data']['handlers']
        row,=wait_for(catalog,'moderate schema registered',MAX_REGISTRATION_SECONDS)
        registration=(time.monotonic_ns()-t0)/1e9
        assert row['contract']['messages'][0]['data_schema']==schema and registration<=MAX_REGISTRATION_SECONDS
        variants=[(data,'completed'),({**data,names[0]:'not-an-integer'},'contract_invalid'),({**data,names[1]:50},'completed'),({k:v for k,v in data.items() if k!=names[3]},'contract_invalid'),({**data,names[2]:30},'completed'),({**data,names[4]:80},'completed')]
        results=[]
        for value,status in variants:
            start=time.monotonic_ns();reply=require(lab.cli(*lab.call_args(target,'Inventory',value),timeout=MAX_CALL_SECONDS),status);end=time.monotonic_ns()
            elapsed=(end-start)/1e9;assert elapsed<=MAX_CALL_SECONDS
            mid=reply['message_id']; assert query(lab.db,'SELECT target,status,data FROM audit WHERE message_id=?',(mid,))==[(target,status,json.dumps(reply['data'],separators=(',',':'),ensure_ascii=False,sort_keys=True))],reply
            if status=='completed':assert reply['data']==FIELDS
            else:assert reply['data']['field']=='data'
            results.append({'input':value,'receipt':reply,'start_ns':start,'end_ns':end,'elapsed_seconds':elapsed})
    finally:
        stopped.set();thread.join(timeout=2)
    samples.append(sample()); assert not errors and not thread.is_alive()
    assert all(x['pid']==host.pid and x['birth']==birth for x in samples) and len(samples)>2
    cpu=samples[-1]['cpu_seconds']-baseline['cpu_seconds'];delta=max(x['rss'] for x in samples)-baseline['rss']
    assert 0<=cpu<=MAX_ROOT_CPU_SECONDS and 0<=delta<=MAX_SAMPLED_RSS_DELTA_BYTES
    entered=jsonl(root/'inventory-entries.jsonl');assert entered==[{'id':x['receipt']['message_id'],'data':x['input']} for x in results if x['receipt']['status']=='completed']
    tail=require(lab.echo('schema-after'),'completed')
    snap=snapshot(lab.db);assert snap['integrity']==[('ok',)] and snap['live']==snap['outbox']==0
    record={'registration_seconds':registration,'results':results,'samples':samples,'cpu_seconds':cpu,'sampled_rss_delta_bytes':delta,'limits':limits,'prior':prior,'tail':tail,'entries':entered,'snapshot':snap}
    lab.save(root/'schema-resource-proof.json',record)
    return {'fields':FIELDS,'registration_seconds':registration,'maximum_call_seconds':max(x['elapsed_seconds'] for x in results),'root_cpu_seconds':cpu,'sampled_root_rss_delta_bytes':delta,'sample_count':len(samples),'accepted':4,'rejected':2,'network_resolution_measured':False}
