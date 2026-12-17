"""Foreign reads work; foreign write attempts cannot change either table."""
import json
from scenarios.storage_fixture import attach_storage,op,call,success
from oracles.storage import check_denied_writes,check_ids
from oracles.ledger import query,snapshot

CASE={'id':'storage_ownership','title':'Cross-domain storage read and write isolation','families':['F02'],'scope':'partial family sample','platforms':['linux'],'sources':['controller/lab.py','scenarios/common.py','scenarios/storage_fixture.py','domains/python/storage_probe.py','oracles/storage.py','oracles/ledger.py']}

def run(lab):
    for role in ('storea','storeb'):attach_storage(lab,role)
    for role in ('storea','storeb'):
        success(call(lab,role,op('StorageInsert',{'record_id':'same','category':'proof'},{'owner':role}))[0])
    def records():return {r:query(lab.db,f'SELECT record_id,category,data,params FROM store_{r} ORDER BY record_id') for r in ('storea','storeb')}
    before=records()
    foreign=success(call(lab,'storeb',op('StorageQuery',{'domain':'storea','record_id':'same'}))[0]);check_ids(foreign,['same'])
    assert foreign['items'][0]['data']=={'owner':'storea'},foreign
    denied=call(lab,'storeb',op('StorageInsert',{'domain':'storea','record_id':'injected','category':'proof'},{'owner':'bad'}),op('StorageUpdate',{'domain':'storea','record_id':'same','patch':True},{'owner':'bad'}),op('StorageDelete',{'domain':'storea','record_id':'same'}))
    after=records();check_denied_writes(denied,before,after)
    success(call(lab,'storeb',op('StorageUpdate',{'record_id':'same','patch':True},{'owner':'changed-b'}))[0])
    updated=records()
    assert updated['storea']==before['storea']
    assert len(updated['storeb'])==1 and updated['storeb'][0][:2]==('same','proof') and json.loads(updated['storeb'][0][2])=={'owner':'changed-b'},updated
    return {'cross_read':foreign,'denied':denied,'before':before,'after_denied':after,'after_own_update':updated,'ledger':snapshot(lab.db)}
