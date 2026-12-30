"""Invalid dynamic assembly requests cannot replace a running worker."""
import json
from oracles.ledger import executions, snapshot
from scenarios.common import require

CASE={'id':'invalid_attach','title':'Invalid and duplicate dynamic domain attachment','families':['A02','A03','J01','K08'],'scope':'partial family sample','platforms':['linux'],'sources':['controller/lab.py','domains/python/probe.py','oracles/ledger.py','scenarios/common.py']}


def run(lab):
    rc,reply=lab.attach('worker0'); pid=reply['data']['pid']
    original=json.loads((lab.root/'worker0-old.json').read_text())
    require(lab.echo('before'),'completed')
    invalid=[('duplicate',original,'already_attached'),('bad_name',dict(original,domain_id='bad.name'),'invalid_spec'),('bad_cwd',dict(original,domain_id='badcwd',working_dir=str(lab.root/'missing-dir')),'invalid_spec'),('reserved_env',dict(original,domain_id='badenv',env={'ATELIER_IPC_IN':'forbidden'}),'invalid_spec')]
    results=[]
    for label,spec,error in invalid:
        path=lab.root/(label+'.json');lab.save(path,spec)
        rc,reply=lab.ctl('attach','--spec',str(path))
        results.append({'case':label,'rc':rc,'reply':reply,'expected_error':error})
        # A transport failure is not evidence of contract rejection.
        if not isinstance(reply.get('error'),str): raise RuntimeError(f'no control verdict: {reply}')
        assert rc!=0 and not reply.get('ok') and reply['error']==error, results[-1]
    rc,reply=lab.ctl('list')
    if rc!=0: raise RuntimeError(f'could not inspect live domain: {reply}')
    domains=reply['data']['domains']
    assert len(domains)==1 and domains[0]['domain_id']=='worker0' and domains[0]['pid']==pid,domains
    assert require(lab.echo('after'),'completed')['data']['generation']=='old'
    assert [x['id'] for x in executions(lab.root)]==['before','after']
    return {'rejections':results,'active_domains':domains,'ledger':snapshot(lab.db)}
