"""Check Rust's public staging/put boundary with independent file and SQLite evidence."""
import hashlib
import os
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_rust_explicit_put",
    "title": "Rust staging is private until explicit put; drop alone does not publish",
    "families": ["G01", "G02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/object_rust_probe.rs", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}
LOCK = "03423590e5e95154adf7dc917c89f51ec685bebbf9a7480864375579cf3ccdfe"


def payload(version):
    return bytes((i * 7 + 3 + version * 37) % 256 for i in range(1024))


def run(lab):
    role = "rustobjects"
    binary = Path(os.environ["LAB_RUST_OBJECT_PROBE"]).resolve(strict=True)
    lock = Path(os.environ["LAB_RUST_OBJECT_LOCK"]).resolve(strict=True)
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    assert digest == os.environ["LAB_RUST_OBJECT_PROBE_SHA256"]
    assert hashlib.sha256(lock.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == LOCK
    spec = lab.root / (role + ".json")
    lab.save(spec, {"domain_id": role, "command": str(binary), "working_dir": str(lab.root),
                    "args": [role], "auto_restart": False})
    rc, result = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"failed to attach Rust object probe: {result}")
    lab.names.add(role)
    wait_for(lambda: lab.ctl("handlers", "--target", role + ".step", "--json")[1].get(
        "data", {}).get("count") == 1, "Rust object probe registered")
    obj = (lab.root / "objects" / role).resolve()
    staging = (obj.parent / ".staging" / role).resolve()

    def oracle():
        rows = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects")
        result = {}
        for owner, key, size, ident, raw_path in rows:
            path = Path(raw_path).resolve()
            assert owner == role and path.parent == obj and path.name == ident
            result[key] = {"meta": [owner, key, size], "id": ident, "bytes": path.read_bytes()}
        assert sorted(p.name for p in obj.iterdir() if p.is_file()) == sorted(x["id"] for x in result.values())
        return result

    def public(value, state, key):
        assert sorted(value["listing"]) == sorted(v["meta"] for v in state.values())
        if key not in state:
            assert value.get("status") == "execution_failed" and value.get("error") == "object_not_found"
        else:
            assert value["meta"] == state[key]["meta"] and bytes(value["bytes"]) == state[key]["bytes"]

    traces = []
    for key, version, action in [("published.bin", 0, "put"), ("published.bin", 1, "drop"),
                                 ("abandoned.bin", 2, "drop")]:
        before = oracle()
        earlier = set(staging.glob("*.part"))
        stage = require(lab.call(role + ".step", "ObjectStep", {"op": "stage", "key": key, "version": version}),
                        "completed")
        assert stage["data"]["bytes_written"] == 1024
        staged, = set(staging.glob("*.part")) - earlier
        assert staged.is_file() and staged.read_bytes() == payload(version)
        assert oracle() == before
        public(stage["data"]["public"], before, key)

        end = require(lab.call(role + ".step", "ObjectStep", {"op": action, "key": key}), "completed")
        after = oracle()
        public(end["data"]["public"], after, key)
        if action == "put":
            assert before == {} and set(after) == {key}
            assert after[key]["meta"] == end["data"]["put_meta"] == [role, key, 1024]
            assert after[key]["bytes"] == payload(version) and not staged.exists()
        else:
            assert end["data"]["dropped"] is True and after == before
            assert staged.read_bytes() == payload(version)
        traces.append({"key": key, "action": action, "stage_receipt": stage["message_id"],
                       "final_receipt": end["message_id"], "staging_retained": staged.exists(),
                       "staged_sha256": hashlib.sha256(payload(version)).hexdigest()})
    assert len({t[field] for t in traces for field in ("stage_receipt", "final_receipt")}) == 6
    return {"traces": traces, "rust_probe_sha256": digest, "rust_lock_sha256": LOCK,
            "rust_sdk_git_tree": "dc07d5de4cafe1671b40d2c8f0573eaa63672ca9"}
