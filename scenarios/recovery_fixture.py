"""Create a real persisted Started delivery, then kill only its isolated host."""
import json
import subprocess
import time
from oracles.ledger import executions, query


def crash_started(lab, *, terminate=None):
    lab.attach('worker0')
    with (lab.root/'interrupted-call.log').open('wb') as out:
        caller = subprocess.Popen([str(lab.args.kernel), *lab.call_args('worker0.echo','Echo',{'id':'recovery-fault','mode':'sleep'})], cwd=lab.root,env=lab.env,stdout=out,stderr=out)
        try:
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                rows=[r for r in executions(lab.root) if r['id']=='recovery-fault']
                if rows:
                    mid=rows[0]['message_id']
                    live=query(lab.db,'SELECT status FROM messages WHERE message_id=?',(mid,))
                    pending=query(lab.db,'SELECT id,frame,priority FROM kernel_outbox WHERE delivery_id=?',(mid,))
                    if live==[('started',)] and len(pending)==1:
                        lab.save(lab.root/'before-crash.json',{'message_id':mid,'status':'started','outbox':1})
                        if terminate is None:
                            lab.kill('verified started and persisted delivery')
                        else:
                            terminate(lab, 'verified started and persisted delivery')
                        return mid,pending[0]
                if caller.poll() is not None: break
                time.sleep(.05)
            raise RuntimeError('required real crash cutpoint not reached')
        finally:
            if caller.poll() is None:
                try: caller.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    caller.kill();caller.wait(timeout=5)


def state(db,mid):
    return {'live':query(db,'SELECT status,data FROM messages WHERE message_id=?',(mid,)), 'audit':query(db,'SELECT status,data FROM audit WHERE message_id=?',(mid,)), 'outbox':query(db,'SELECT id,frame,priority FROM kernel_outbox WHERE delivery_id=?',(mid,))}


def rejected_start(lab, marker):
    cmd=[str(lab.args.kernel),'--control-pipe',lab.pipe,'--control-token',lab.token,'--db',str(lab.db),'--root',str(lab.root/'objects'),'--headless']
    p=subprocess.Popen(cmd,cwd=lab.root,env=lab.env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
    try:
        out,_=p.communicate(timeout=12)
    except subprocess.TimeoutExpired:
        p.kill();out,_=p.communicate(timeout=5)
        raise AssertionError('invalid database unexpectedly allowed host to stay running')
    log=out.decode(errors='replace').replace(lab.token,'[redacted]')
    with (lab.root/'faults.jsonl').open('a',encoding='utf-8') as f:
        f.write(json.dumps({'kind':'startup_rejection','exit':p.returncode,'expected_marker':marker,'output':log})+'\n')
    if marker not in log:
        raise RuntimeError('startup did not demonstrate intended fault: '+log)
    assert p.returncode!=0, log
    return {'exit':p.returncode,'output':log}
