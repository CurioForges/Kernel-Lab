"""Ten ordinary lifecycle rounds, independently sampled root process resources."""
import statistics
import time
from oracles.ledger import executions,query,snapshot
from scenarios.common import require
from scenarios.cases.source_disconnect import eventually,route_count

CASE={"id":"supervisor_lifecycle_resource_samples","title":"Repeated native lifecycle resource samples after warmup",
      "families":["J14"],"scope":"partial family sample","platforms":["linux","windows"],
      "sources":["controller/lab.py","domains/python/probe.py","oracles/ledger.py","scenarios/common.py",
                 "scenarios/cases/source_disconnect.py","scenarios/cases/candidate_startup_rejections.py"]}
WARMUP=3
ROUNDS=10
RSS_FLOOR=32*1024**2
RSS_RATIO=.15
# Diagnostic warning rather than a product resource ceiling. Small count changes
# are recorded; a monotonic increase of at least three is a warning.
COUNT_GROWTH=3

def run(lab):
    import psutil
    host=psutil.Process(lab.p.pid)
    started=host.create_time()
    count_name="handles" if __import__("sys").platform=="win32" else "fds"
    def sample():
        assert lab.p.poll() is None and host.create_time()==started
        return {"pid":host.pid,"start":started,"ns":time.monotonic_ns(),
                "rss":host.memory_info().rss,"count":host.num_handles() if count_name=="handles" else host.num_fds(),
                "threads":host.num_threads()}
    def view():
        rc,r=lab.ctl("snapshot");assert rc==0 and r["ok"],r
        return {"domains":r["data"]["domains"],"routes":r["data"]["routes"]}
    def ledger():
        return {"live":query(lab.db,"select count(*) from messages")[0][0],
                "outbox":query(lab.db,"select count(*) from kernel_outbox")[0][0],
                "objects":query(lab.db,"select count(*) from objects")[0][0],
                "audit":query(lab.db,"select count(*) from audit")[0][0]}
    _,r=lab.attach("worker1","sentinel")
    keeper=r["data"]["pid"]
    orig=view()
    assert orig["domains"][0]["pid"]==keeper and len(orig["domains"])==1
    assert "worker1.echo" in orig["routes"]
    control=require(lab.echo("keeper-before",target="worker1.echo"),"completed")
    calls=[control]
    def cycle(i):
        _,r=lab.attach("worker0")
        pid=r["data"]["pid"]
        child=psutil.Process(pid);child_started=child.create_time()
        assert child.is_running() and route_count(lab,"worker0.echo")==1
        reply=require(lab.echo("cycle-"+str(i)),"completed")
        calls.append(reply)
        assert reply["data"]=={"id":"cycle-"+str(i),"role":"worker0","generation":"old"}
        active=sample()
        assert child.is_running() and child.create_time()==child_started
        rc,r=lab.ctl("detach","worker0");assert rc==0 and r["ok"]
        lab.names.discard("worker0")
        def exited():
            try:
                return not child.is_running() or child.status()==psutil.STATUS_ZOMBIE
            except psutil.NoSuchProcess:
                return True
        eventually(exited,'worker exits',limit=5)
        assert view()==orig
        assert psutil.pid_exists(keeper)
        time.sleep(.15)
        drained=sample();l=ledger()
        assert l["live"]==l["outbox"]==l["objects"]==0
        assert l["audit"]==len(calls),l
        return {"round":i,"active_pid":pid,"active_start":child_started,"active":active,
                "drained":drained,"ledger":l,"reply":reply,"detached":r}
    warm=[cycle(i) for i in range(WARMUP)]
    baseline=[]
    for _ in range(3):
        baseline.append(sample())
        time.sleep(.05)
    assert baseline[-1]["ns"]>=warm[-1]["drained"]["ns"]
    base={k:statistics.median(x[k] for x in baseline) for k in ("rss","count","threads")}
    limit=max(RSS_FLOOR,base["rss"]*RSS_RATIO)
    rounds=[]
    for i in range(WARMUP,WARMUP+ROUNDS):
        rounds.append(cycle(i))
        lab.save(lab.root/"lifecycle-resource-samples.json",{"count_name":count_name,"psutil":psutil.__version__,
                 "warmup":warm,"baseline":baseline,"base":base,"rss_warning_delta":limit,"count_growth_warning":COUNT_GROWTH,
                 "rounds":rounds,"keeper_pid":keeper,"initial_view":orig,"initial_control":control})
    tail=require(lab.echo("keeper-after",target="worker1.echo"),"completed")
    calls.append(tail)
    assert view()==orig and psutil.pid_exists(keeper)
    seen=executions(lab.root)
    assert sorted((r["message_id"],r["id"],r["role"]) for r in seen)==sorted(
        (r["message_id"],r["data"]["id"],r["data"]["role"]) for r in calls)
    audit=query(lab.db,"SELECT message_id,target,status,data FROM audit ORDER BY id")
    assert [(a,b,c,__import__("json").loads(d)) for a,b,c,d in audit]==[(r["message_id"],r["target"],"completed",r["data"]) for r in calls]
    snap=snapshot(lab.db);assert snap["integrity"]==[("ok",)] and not snap["duplicate_terminal"] and snap["live"]==snap["outbox"]==0
    post=[r["drained"] for r in rounds]
    rss_warning=any(all(x["rss"]>base["rss"]+limit for x in post[i:i+3]) for i in range(len(post)-2))
    def count_warning(k):
        v=[base[k]]+[x[k] for x in post]
        return v[-1]-v[0]>=COUNT_GROWTH and all(a<=b for a,b in zip(v,v[1:]))
    warnings={"rss":rss_warning,"count":count_warning("count"),"threads":count_warning("threads")}
    lab.save(lab.root/"lifecycle-resource-final.json",{"audit":audit,"tail":tail,"warnings":warnings,
             "final":ledger(),"final_sample":sample()})
    assert not any(warnings.values()),warnings
    return {"warmup_rounds":WARMUP,"sampled_rounds":ROUNDS,"count_name":count_name,
            "samples_per_resource":{"baseline":len(baseline),"periodic":len(rounds),"post_drain":len(rounds)},
            "durable_calls":len(calls),"warnings":warnings}
