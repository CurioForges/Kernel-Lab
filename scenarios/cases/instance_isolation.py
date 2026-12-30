"""Two simultaneous kernels share a domain name, not identities or storage."""
import shutil
from oracles.ledger import executions, query, snapshot
from scenarios.common import require

CASE={'id':'instance_isolation','title':'Concurrent independent kernel instances','families':['A10'],'scope':'partial family sample','platforms':['linux','windows'],'sources':['controller/lab.py','domains/python/probe.py','oracles/ledger.py','scenarios/common.py']}


def run(lab):
    other=type(lab)(lab.args,lab.root/'second-instance',lab.sdk)
    try:
        other.start()
        assert lab.pipe != other.pipe and lab.db.resolve() != other.db.resolve()
        assert lab.ctl("ping")[0] == 0 and other.ctl("ping")[0] == 0
        lab.attach('worker0','first');other.attach('worker0','second')
        a=require(lab.echo('only-first','store'),'completed')
        b=require(other.echo('only-second','store'),'completed')
        assert a['data']['generation']=='first' and b['data']['generation']=='second'
        assert a['message_id']!=b['message_id'] and a['logical_id']!=b['logical_id'],(a,b)
        ra=require(lab.call('worker0.read','Read',{}),'completed')['data']['items']
        rb=require(other.call('worker0.read','Read',{}),'completed')['data']['items']
        actual_a=query(lab.db,'SELECT record_id FROM store_worker0');actual_b=query(other.db,'SELECT record_id FROM store_worker0')
        assert {x['record_id'] for x in ra}=={'only-first'} and {x['record_id'] for x in rb}=={'only-second'}
        assert actual_a==[('only-first',)] and actual_b==[('only-second',)],(actual_a,actual_b)
        xa,xb=executions(lab.root),executions(other.root)
        assert [(x['id'],x['message_id']) for x in xa]==[('only-first',a['message_id'])]
        assert [(x['id'],x['message_id']) for x in xb]==[('only-second',b['message_id'])]
        sa,sb=snapshot(lab.db),snapshot(other.db)
        assert all(s['integrity']==[('ok',)] and s['live']==s['outbox']==0 and not s['duplicate_terminal'] for s in (sa,sb)),(sa,sb)
        other.close()
        assert lab.ctl("ping")[0] == 0 and other.ctl("ping")[0] != 0
        # Preserve the second host's independent observations in the shared exporter allowlist.
        for name in ('client.jsonl','worker0-executions.jsonl'):
            suffix='second-client-receipts.jsonl' if name=='client.jsonl' else 'second-'+name
            shutil.copyfile(other.root/name,lab.root/suffix)
        lab.save(lab.root/'second-ledger-receipts.jsonl',{'read_only_sql_extract':{'audit':query(other.db,'SELECT message_id,logical_id,status,target FROM audit'),'storage':query(other.db,'SELECT record_id,data FROM store_worker0'),'ledger':sb}})
        require(lab.echo('first-still-alive'),'completed')
        return {'first':{'receipt':a,'executions':xa,'storage':actual_a,'ledger':sa},'second':{'receipt':b,'executions':xb,'storage':actual_b,'ledger':sb},'first_survives_second_exit':True}
    finally:
        other.close()
