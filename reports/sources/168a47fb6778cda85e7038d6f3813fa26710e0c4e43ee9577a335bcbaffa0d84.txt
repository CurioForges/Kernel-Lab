"""Static integer/string order, tie-break and authenticated cursor recovery."""
from scenarios.storage_fixture import attach_storage,op,call,success
from oracles.storage import check_page
from oracles.ledger import snapshot

CASE={'id':'storage_pagination','title':'Storage order, cursor binding and restart','families':['F07','F09'],'scope':'partial family sample','platforms':['linux'],'sources':['controller/lab.py','scenarios/common.py','scenarios/storage_fixture.py','domains/python/storage_probe.py','oracles/storage.py','oracles/ledger.py']}

def run(lab):
    role='storea';attach_storage(lab,role)
    rows={'b':{'n':1,'s':'z'},'a':{'n':1,'s':'雪'},'d':{'n':2,'s':'a'},'c':{'n':2,'s':'a'},'e':{'n':'2','s':None},'f':{}}
    for r in call(lab,role,*(op('StorageInsert',{'record_id':k,'category':'proof'},v) for k,v in rows.items())):success(r)
    def page(order,cursor=None,limit=2):
        return call(lab,role,op('StorageQuery',{'page':True,'category':'proof','order_by':order,'cursor':cursor,'limit':limit}))[0]
    checks=[]
    for key,kind,typ in [('n','integer',int),('s','string',str)]:
        for direction in ('asc','desc'):
            order={'column':'data','key':key,'type':kind,'direction':direction}
            expected=sorted([k for k,v in rows.items() if key in v and type(v[key]) is typ],key=lambda k:(rows[k][key],k),reverse=direction=='desc')
            cursor=None
            for start in range(0,len(expected),2):
                r=success(page(order,cursor));want=expected[start:start+2];cursor=check_page(r,want,start+2<len(expected));checks.append({'order':order,'wanted':want,'actual':[x['record_id'] for x in r['items']]})
    order={'column':'data','key':'n','type':'integer','direction':'asc'}
    cursor=check_page(success(page(order)),['a','b'],True)
    changed=('A' if cursor[0]!='A' else 'B')+cursor[1:]
    for bad in (page(order,changed),page(dict(order,direction='desc'),cursor)):
        assert bad['status']=='contract_invalid' and bad.get('data',{}).get('error')=='invalid_storage_query',bad
    lab.kill('preserve valid cursor across restart');lab.start();attach_storage(lab,role)
    check_page(success(page(order,cursor,limit=3)),['c','d'],False)
    return {'checks':checks,'tampered_and_wrong_order_rejected':True,'same_db_cursor_after_restart':True,'ledger':snapshot(lab.db)}
