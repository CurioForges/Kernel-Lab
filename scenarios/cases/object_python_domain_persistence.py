"""Observe C4 persistence through a real domain detach and reattach."""
import hashlib
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_domain_persistence", "title": "C4 objects survive domain detach and reattach",
    "families": ["G07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_names_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    return measure(lab)


def measure(lab, *, restart_kernel=None):
    import psutil

    owner = "objectnames"
    probe = Path(__file__).resolve().parents[2] / "domains/python/object_names_probe.py"
    spec = lab.root / "objectnames.json"
    lab.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(probe), owner], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})

    def routes(handler):
        rc, reply = lab.ctl("handlers", "--target", owner + "." + handler, "--json")
        assert rc == 0, reply
        return reply["data"]["handlers"]

    def domains():
        rc, reply = lab.ctl("list")
        assert rc == 0, reply
        return {row["domain_id"]: row for row in reply["data"]["domains"]}

    def attach():
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(owner)
        wait_for(lambda: len(routes("inspect")) == 1, "object reader registered")
        return routes("inspect")[0]["instance_id"], psutil.Process(domains()[owner]["pid"])

    def index():
        return query(lab.db, "SELECT owner,virtual_path,object_id,physical_path,size FROM objects "
                             "WHERE owner=? ORDER BY virtual_path", (owner,))

    files = {"plain.bin": b"one", "reports/daily.bin": b"two-two", "reports/\u96ea-01.bin": b"three-three"}
    expected = {name: {"status": "completed", "owner": owner, "path": name, "size": len(payload),
                       "sha256": hashlib.sha256(payload).hexdigest(), "listed": sorted(files)}
                for name, payload in files.items()}
    root = (lab.root / "objects" / owner).resolve()

    def actual_files(rows):
        assert len(rows) == len(files) and {row[1] for row in rows} == set(files)
        physical = set()
        observed = {}
        for who, name, ident, raw, size in rows:
            path = Path(raw).resolve()
            assert path.parent == root and path.name == ident and path.is_file()
            assert who == owner and size == len(files[name])
            actual = path.read_bytes()
            assert actual == files[name]
            physical.add(path)
            observed[name] = hashlib.sha256(actual).hexdigest()
        assert len(physical) == len(files) and set(root.iterdir()) == physical
        return observed

    old_instance, old_process = attach()
    require(lab.call(owner + ".exercise", "ObjectNames", {}), "completed")
    baseline = index()
    before = actual_files(baseline)
    rc, reply = lab.ctl("detach", owner)
    assert rc == 0, reply
    lab.names.remove(owner)
    wait_for(lambda: not old_process.is_running(), "original domain process exited")
    assert owner not in domains() and not routes("inspect") and not routes("exercise")
    require(lab.call(owner + ".inspect", "ObjectInspect", {"name": "plain.bin"}), "target_invalid")
    assert index() == baseline
    detached = actual_files(index())
    shutdown = None
    if restart_kernel is not None:
        old_kernel = lab.p
        db_path = lab.db.resolve(strict=True)
        old_root = root.resolve(strict=True)
        method = restart_kernel(lab, "after committed C4 writes and explicit domain detach")
        assert old_kernel.returncode is not None and old_kernel.returncode != 0
        assert index() == baseline and actual_files(index()) == before
        lab.start()
        assert lab.p is not old_kernel and lab.p.poll() is None and not domains()
        assert lab.db.resolve(strict=True) == db_path and root.resolve(strict=True) == old_root
        assert index() == baseline and actual_files(index()) == before
        shutdown = {"method": method, "exit": old_kernel.returncode, "old_pid": old_kernel.pid,
                    "new_pid": lab.p.pid, "same_paths": True, "empty_boot": True}
    new_instance, new_process = attach()
    if restart_kernel is None:
        assert new_instance > old_instance
    assert new_process.is_running() and not old_process.is_running()
    observed = {name: require(lab.call(owner + ".inspect", "ObjectInspect", {"name": name}),
                             "completed")["data"] for name in files}
    assert observed == expected
    assert index() == baseline
    return {"kernel_restart": shutdown, "instances": [old_instance, new_instance], "domain_pids": [old_process.pid, new_process.pid],
            "detached_routes": [], "removed_process_exited": True,
            "physical_sha256": {"before": before, "detached": detached, "reattached": actual_files(index())},
            "cold_sdk_reads": observed, "original_index_identities_retained": True}
