"""Observe exact process-tree identities before, during and after normal domain drains."""
import json
import time
import psutil
from oracles.ledger import executions, query, snapshot
from scenarios.common import require
from scenarios.cases.source_disconnect import eventually, route_count

CASE = {"id":"supervisor_process_tree_drain", "title":"Native process tree returns to the same baseline identities after domain drain",
        "families":["E10"], "scope":"partial family sample", "platforms":["linux","windows"],
        "sources":["controller/lab.py","domains/python/probe.py","oracles/ledger.py","scenarios/common.py",
                   "scenarios/cases/source_disconnect.py","scenarios/cases/candidate_startup_rejections.py"]}


def run(lab):
    root = psutil.Process(lab.p.pid)
    root_start = root.create_time()
    def census():
        assert lab.p.poll() is None and root.create_time() == root_start
        values = []
        for p in [root, *root.children(recursive=True)]:
            try:
                started = p.create_time()
                if p.is_running() and p.status() != psutil.STATUS_ZOMBIE:
                    values.append([p.pid, started, p.ppid()])
            except psutil.NoSuchProcess:
                continue
        return sorted(values)
    def call(label, target):
        return require(lab.echo(label, target=target), 'completed')
    _, r = lab.attach('worker1','keeper')
    keeper = r['data']['pid']
    assert route_count(lab,'worker1.echo') == 1
    calls = [call('keeper-before','worker1.echo')]
    baseline = census()
    assert {keeper, root.pid} <= {r[0] for r in baseline}
    samples = [baseline]
    for _ in range(2):
        time.sleep(.1); samples.append(census())
    assert all(x == baseline for x in samples)
    rounds = []
    for i in range(3):
        _, r = lab.attach('worker0','cycle')
        pid = r['data']['pid']
        assert pid not in {x[0] for x in baseline}
        calls.append(call(f'cycle-{i}','worker0.echo'))
        active = census()
        new = [x for x in active if x not in baseline]
        assert {tuple(x) for x in baseline} <= {tuple(x) for x in active}
        assert pid in {x[0] for x in new}
        old = psutil.Process(pid)
        assert old.create_time() == next(x[1] for x in new if x[0] == pid)
        rc, reply = lab.ctl('detach','worker0')
        assert rc == 0 and reply['ok']
        lab.names.discard('worker0')
        def drained():
            return census() == baseline and not old.is_running()
        eventually(drained, 'exact process identity baseline restored', limit=8)
        post = census()
        assert post == baseline and route_count(lab,'worker0.echo') == 0
        assert route_count(lab,'worker1.echo') == 1
        s = snapshot(lab.db)
        assert s['live'] == s['outbox'] == 0 and s['integrity'] == [('ok',)]
        rounds.append({'worker_pid':pid,'active':active,'new':new,'drained':post,'worker_gone':True,
                       'live':s['live'],'outbox':s['outbox']})
        lab.save(lab.root/'process-tree-drain.json',{'baseline_samples':samples,'rounds':rounds,'keeper':keeper})
    calls.append(call('keeper-after','worker1.echo'))
    assert census() == baseline
    assert {r['message_id']:r['id'] for r in executions(lab.root)} == {r['message_id']:r['data']['id'] for r in calls}
    rows = query(lab.db,'SELECT message_id,target,status,data FROM audit')
    assert {mid:(target,status,json.loads(data)) for mid,target,status,data in rows} == {
        r['message_id']:(r['target'],'completed',r['data']) for r in calls}
    lab.save(lab.root/'process-tree-drain.json',{'baseline_samples':samples,'rounds':rounds,'keeper':keeper,
                                                'final':census(),'calls':calls})
    return {'rounds':3,'baseline_processes':len(baseline),'active_counts':[len(x['active']) for x in rounds],
            'all_drained_same_identities':True,'durable_controls':len(calls)}
