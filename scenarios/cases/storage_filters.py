"""Exact JSON matching against a separate in-memory reference dataset."""
from scenarios.storage_fixture import attach_storage,op,call,success
from oracles.storage import matching,check_ids
from oracles.ledger import query,snapshot

CASE={'id':'storage_filters','title':'Exact JSON filtering and limit semantics','families':['F04'],'scope':'partial family sample','platforms':['linux'],'sources':['controller/lab.py','scenarios/common.py','scenarios/storage_fixture.py','domains/python/storage_probe.py','oracles/storage.py','oracles/ledger.py']}

def run(lab):
    role='storea';attach_storage(lab,role)
    values=[{'x':None},{},{'x':True},{'x':1},{'x':1.25},{'x':['a',1]},{'x':{'a':1}},{'x':'雪','a.b':'literal'},{'x':'雪','tag':'second'},{'x':None,'tag':'second'}]
    rows=[];writes=[]
    for i,v in enumerate(values):
        ident=f'r{i:02}';p={'record_id':ident,'category':'proof','upsert':True};rows.append((ident,v,p));writes.append(op('StorageInsert',p,v))
    for r in call(lab,role,*writes):success(r)
    order=[r[0] for r in query(lab.db,'SELECT record_id FROM store_storea ORDER BY created_at,record_id')]
    if set(order)!={r[0] for r in rows}:raise RuntimeError('dataset setup incomplete')
    by_id={r[0]:r for r in rows};ordered=[by_id[x] for x in order]
    filters=[{'x':None},{'x':True},{'x':1},{'x':1.25},{'x':['a',1]},{'x':{'a':1}},{'a.b':'literal'},{'x':'雪'},{'x':'雪','tag':'second'},{'x':None,'category':'proof'},{'record_id':'r03'},{'missing':None}]
    checks=[]
    for f in filters:
        for limit in (1,50):
            r=success(call(lab,role,op('StorageQuery',{'category':'proof','filter':f,'limit':limit}))[0]);wanted=matching(ordered,f,limit);check_ids(r,wanted);checks.append({'filter':f,'limit':limit,'expected':wanted,'actual':[x['record_id'] for x in r['items']]})
    return {'records':len(rows),'checks':checks,'ledger':snapshot(lab.db)}
