"""Kill only the isolated target after independently observed business execution."""
import json
import os
import signal
import subprocess
import time
from pathlib import Path
from oracles.ledger import executions, query, snapshot
from oracles.target_exit import check_target_exit
from scenarios.common import require

CASE={'id':'target_exit','title':'Target SIGKILL during started delivery','families':['D05','E05'],'scope':'partial family sample','platforms':['linux'],'sources':['controller/lab.py','domains/python/probe.py','oracles/ledger.py','oracles/target_exit.py','scenarios/common.py']}


def run(lab):
    rc, reply = lab.attach('worker0')
    pid = reply['data']['pid']
    # Pin the process identity and verify it is our fixture, not a reused PID.
    fd = os.pidfd_open(pid)
    try:
        with open(f'/proc/{pid}/cmdline','rb') as f:
            cmd = f.read().split(b'\0')
        if str(lab.root).encode() not in cmd or b'worker0' not in cmd:
            raise RuntimeError('target PID is not the isolated worker')
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args('worker0.echo','Echo',{'id':'kill-me','mode':'sleep'})],cwd=lab.root,env=lab.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+10
            while True:
                rows=[r for r in executions(lab.root) if r['id']=='kill-me']
                if rows and query(lab.db,'SELECT status FROM messages WHERE message_id=?',(rows[0]['message_id'],))==[('started',)]:
                    mid=rows[0]['message_id']; break
                if caller.poll() is not None or time.monotonic()>deadline:
                    raise RuntimeError('started + external execution cutpoint not reached')
                time.sleep(.05)
            lab.save(lab.root/'before-crash.json',{'message_id':mid,'status':'started','pid':pid})
            signal.pidfd_send_signal(fd,signal.SIGKILL)
            import select
            poll=select.poll(); poll.register(fd,select.POLLIN)
            if not poll.poll(10000): raise RuntimeError('target exit not observed')
            with (lab.root/'faults.jsonl').open('a') as f:
                f.write(json.dumps({'kind':'target_SIGKILL','pid':pid,'message_id':mid,'exit_observed':True})+'\n')
            out,err=caller.communicate(timeout=15)
            (lab.root/'interrupted-call.log').write_text(out+'\n'+err)
            result=json.loads(out)
            assert caller.returncode!=0, result
            audit=query(lab.db,'SELECT status,data FROM audit WHERE message_id=?',(mid,))
            check_target_exit(mid,result,audit,rows,query(lab.db,'SELECT message_id FROM messages WHERE message_id=?',(mid,)),query(lab.db,'SELECT count(*) FROM kernel_outbox WHERE delivery_id=?',(mid,))[0][0])
        finally:
            if caller.poll() is None:
                caller.kill();caller.communicate(timeout=5)
    finally:
        os.close(fd)
    # Remove the old spec before adding the same name again.
    detach=lab.ctl('detach','worker0')
    if detach[0]!=0: raise RuntimeError(f'could not detach faulted fixture: {detach}')
    lab.names.discard('worker0')
    lab.attach('worker0','replacement')
    assert require(lab.echo('fresh'),'completed')['data']['generation']=='replacement'
    assert [(x['id'],x['generation']) for x in executions(lab.root)]==[('kill-me','old'),('fresh','replacement')]
    snap=snapshot(lab.db)
    assert snap['integrity']==[('ok',)] and snap['live']==snap['outbox']==0 and not snap['duplicate_terminal'],snap
    return {'fault_pid':pid,'message_id':mid,'reply':result,'audit':audit,'executions':executions(lab.root),'ledger':snap}
