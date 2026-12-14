"""Crash the kernel while its owned original process group is suspended."""
import json
import os
import select
import signal
import sys
import time
from pathlib import Path
from oracles.process_group import check_group
from scenarios.common import require
from oracles.ledger import snapshot

CASE={'id':'process_group_crash','title':'Linux stopped process group reclaimed after host crash','families':['J12'],'scope':'partial family sample','platforms':['linux'],'sources':['controller/lab.py','domains/python/group_probe.py','domains/python/probe.py','oracles/process_group.py','oracles/ledger.py','scenarios/common.py']}


def state(pid):
    fields=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
    return {'state':fields[0],'ppid':int(fields[1]),'group':int(fields[2])}


def exited(fd,ms=0):
    poll=select.poll();poll.register(fd,select.POLLIN)
    return bool(poll.poll(ms))


def run(lab):
    spec={'domain_id':'group','command':sys.executable,'working_dir':str(lab.root),'args':[str(Path(__file__).resolve().parents[2]/'domains/python/group_probe.py'),str(lab.root)],'env':{'PYTHONPATH':str(lab.sdk)},'auto_restart':False}
    path=lab.root/'group.json';lab.save(path,spec)
    rc,reply=lab.ctl('attach','--spec',str(path))
    if rc!=0:raise RuntimeError(f'group fixture attach failed: {reply}')
    lab.names.add('group');deadline=time.monotonic()+10
    while not (lab.root/'group-executions.jsonl').is_file():
        if time.monotonic()>=deadline:raise RuntimeError('group fixture did not start')
        time.sleep(.05)
    info=json.loads((lab.root/'group-executions.jsonl').read_text());parent,child,group=info['parent'],info['child'],info['group']
    if reply['data']['pid']!=parent or parent!=group or state(child)['ppid']!=parent or any(state(p)['group']!=group for p in (parent,child)):
        raise RuntimeError('fixture does not own original process group')
    fds={}
    try:
        for pid in (parent,child):
            fd=os.pidfd_open(pid);fds[pid]=fd
            if exited(fd) or str(lab.root).encode() not in Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0'):
                raise RuntimeError('process identity mismatch')
        # A real call proves this is an active domain, not merely an OS child.
        assert require(lab.call('group.probe','Probe',{}),'completed')['data']['pid']==parent
        for fd in fds.values():signal.pidfd_send_signal(fd,signal.SIGSTOP)
        deadline=time.monotonic()+3
        while True:
            stopped={pid:state(pid)['state']=='T' for pid in fds}
            if all(stopped.values()):break
            if time.monotonic()>=deadline:raise RuntimeError('SIGSTOP not observed')
            time.sleep(.02)
        lab.save(lab.root/'before-crash.json',dict(info,stopped=stopped))
        lab.kill('kernel crash while original group is stopped')
        deadline=time.monotonic()+10
        while not all(exited(fd) for fd in fds.values()) and time.monotonic()<deadline:time.sleep(.05)
        exits={pid:exited(fd) for pid,fd in fds.items()}
        lab.save(lab.root/'recovery-checks.json',{'exits':exits})
        result=check_group(parent,child,group,stopped,exits)
    finally:
        # pidfds prevent signalling reused PIDs; cleanup never becomes evidence of success.
        for fd in fds.values():
            try:
                if not exited(fd):signal.pidfd_send_signal(fd,signal.SIGKILL)
            except ProcessLookupError:pass
            finally:os.close(fd)
    lab.start();lab.attach('worker0');require(lab.echo('after-group-crash'),'completed')
    snap=snapshot(lab.db)
    assert snap['integrity']==[('ok',)] and snap['live']==snap['outbox']==0 and not snap['duplicate_terminal'],snap
    return dict(result,ledger=snap)
