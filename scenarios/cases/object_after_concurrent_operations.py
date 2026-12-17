"""Check the committed index and physical files after bounded same-name C4 races."""
from concurrent.futures import ThreadPoolExecutor
import json
from itertools import combinations
from pathlib import Path
import os
import subprocess
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_after_concurrent_operations", "title": "Independent SQLite and file reconciliation after same-name C4 operations",
    "families": ["G09"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_race_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}
ROLES = {"put": "raceowner", "get": "racereader", "delete": "racedeleter"}


def run(lab):
    fixture = Path(__file__).resolve().parents[2] / "domains/python/object_race_probe.py"
    for role in ROLES.values():
        spec = lab.root / f"{role}.json"
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(fixture), role, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + ".operate", "--json")[1]
                 .get("data", {}).get("count") == 1, role + " ready")
    owner = ROLES["put"]
    root = lab.root / "objects" / owner
    staging = lab.root / "objects" / ".staging" / owner
    old, new = b"old" * 1024, b"new-payload" * 1024

    def call(role, op, name):
        return require(lab.call(role + ".operate", "ObjectRace", {"name": name, "op": op}), "completed")["data"]

    def concurrent_call(op, name):
        argv = lab.call_args(ROLES[op] + ".operate", "ObjectRace", {"name": name, "op": op})
        opts = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        proc = subprocess.run([str(lab.args.kernel), *argv], cwd=lab.root, env=lab.env, timeout=12,
                              capture_output=True, encoding="utf-8", **opts)
        return require((proc.returncode, json.loads(proc.stdout)), "completed")["data"]

    def reconcile(names):
        index = query(lab.db, "SELECT virtual_path,object_id,physical_path,size FROM objects WHERE owner=?", (owner,))
        public = call(ROLES["get"], "list", "unused")["index"]
        assert sorted(public) == sorted([path, size] for path, _, _, size in index), (public, index)
        assert len({path for path, *_ in index}) == len(index)
        assert len({oid for _, oid, *_ in index}) == len(index)
        paths, result = set(), {}
        for name, oid, disk, size in index:
            path = Path(disk)
            assert name in names and path.resolve().parent == root.resolve() and path.name == oid
            assert path.is_file() and not path.is_symlink()
            payload = path.read_bytes()
            assert len(payload) == size and payload in (old, new)
            result[name] = "old" if payload == old else "new"
            paths.add(path.resolve())
        assert {p.resolve() for p in root.iterdir()} == paths
        assert result["control.bin"] == "old"
        staged = sorted(p.name for p in staging.iterdir()) if staging.exists() else []
        return result, len(staged)

    assert call(owner, "seed", "control.bin") == {"seeded": True}
    names, trials = {"control.bin"}, []
    variants = (("put", "get"), ("put", "delete"), ("get", "delete"), ("put", "get", "delete"))
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i in range(12):
            ops = variants[i % len(variants)]
            name = f"race-{i}.bin"
            names.add(name)
            assert call(owner, "seed", name) == {"seeded": True}
            before, staged_before = reconcile(names)
            assert before[name] == "old" and staged_before == 0
            pending = {op: pool.submit(concurrent_call, op, name) for op in ops}
            wait_for(lambda: all((lab.root / f"{name}-{op}.armed").is_file() for op in ops), "all callers armed")
            (lab.root / f"{name}.go").touch(exist_ok=False)
            results = {op: f.result(timeout=13) for op, f in pending.items()}
            for op, result in results.items():
                assert result["start"] < result["end"], result
                if op == "get" and result["status"] != "completed":
                    assert result["status"] == "execution_failed" and result["error"] == "object_not_found", result
                else:
                    assert result["status"] == "completed", result
            if results.get("get", {}).get("status") == "completed":
                r = results["get"]
                assert (r["name"], r["owner"]) == (name, owner) and r["size"] in (len(old), len(new))
            overlap = [a + ":" + b for a, b in combinations(ops, 2)
                       if max(results[a]["start"], results[b]["start"]) < min(results[a]["end"], results[b]["end"])]
            after, staged_after = reconcile(names)
            assert all(after.get(k) == value for k, value in before.items() if k != name)
            trials.append({"operations": ops, "overlap": overlap, "results": results,
                           "affected_object": after.get(name, "absent"), "staging_files": staged_after})
            lab.save(lab.root / "object-race-checkpoints.json", trials)
    witnessed = sum(bool(t["overlap"]) for t in trials)
    assert witnessed > 0, "scheduled operations did not overlap"
    return {"trials": trials, "overlapping_trials": witnessed,
            "post_race_index_matches_files": True, "concurrent_ordering_contract": "SPEC_GAP"}
