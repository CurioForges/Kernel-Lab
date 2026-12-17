"""Independently witness flush, unclosed domain exit, and object visibility."""
import hashlib
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_unclosed_writer_exit", "title": "A flushed but unclosed object is not published after domain exit",
    "families": ["G05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_staging_exit_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    import psutil

    probe = Path(__file__).resolve().parents[2] / "domains/python/object_staging_exit_probe.py"
    for role, handler in (("stager", "stage"), ("observer", "observe")):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(probe), role], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role + "." + handler, "--json")[1]
                 .get("data", {}).get("count") == 1, role + " ready")

    rc, listing = lab.ctl("list")
    assert rc == 0, listing
    pids = {x["domain_id"]: x["pid"] for x in listing["data"]["domains"]}
    stager = psutil.Process(pids["stager"])
    observer = psutil.Process(pids["observer"])
    initial_kernel = lab.p

    def rows():
        return query(lab.db, "SELECT owner,virtual_path,object_id,physical_path,size FROM objects "
                             "WHERE owner=? ORDER BY virtual_path", ("stager",))

    def visibility():
        value = require(lab.call("observer.observe", "ObserveC4", {}), "completed")["data"]
        assert value == {"pending": {"status": "execution_failed", "error": "object_not_found"},
                         "listed": ["committed.bin"],
                         "control": ["stager", "committed.bin", len(b"closed-control")], "pid": observer.pid}
        return value

    assert rows() == []
    pending_bytes = b"flushed-but-not-closed" * 128
    staged = require(lab.call("stager.stage", "StageC4", {}), "completed")["data"]
    assert staged == {"flushed_bytes": len(pending_bytes), "writer_open": True, "pid": stager.pid}
    root = (lab.root / "objects" / "stager").resolve()
    staging = (root.parent / ".staging" / "stager").resolve()
    assert staging.is_relative_to(lab.root.resolve()) and staging != root
    part, = staging.iterdir()
    assert part.is_file() and not part.is_symlink() and part.suffix == ".part"
    baseline = rows()
    (owner, name, ident, raw, size), = baseline
    control = Path(raw).resolve()
    assert (owner, name, size) == ("stager", "committed.bin", len(b"closed-control"))
    assert control.parent == root and control.name == ident

    def reconcile():
        assert rows() == baseline
        assert set(root.iterdir()) == {control} and control.read_bytes() == b"closed-control"
        assert set(staging.iterdir()) == {part} and part.read_bytes() == pending_bytes
        return hashlib.sha256(part.read_bytes()).hexdigest()

    before = visibility()
    digest = reconcile()
    assert stager.is_running()
    require(lab.call("stager.fixture_exit", "ExitC4Fixture", {}), "execution_failed")
    wait_for(lambda: not stager.is_running(), "unclosed writer fixture exited")
    wait_for(lambda: lab.ctl("handlers", "--target", "stager.stage", "--json")[1]
             .get("data", {}).get("count") == 0, "stager routes withdrawn")
    assert lab.p is initial_kernel and initial_kernel.poll() is None and observer.is_running()
    after = visibility()
    assert reconcile() == digest
    return {"fixture_exited": True, "kernel_and_observer_survived": True, "stage_ack": staged,
            "before_exit": before, "after_exit": after, "pending_stage_sha256": digest,
            "staging_files_after": 1, "indexed_files_after": 1, "unindexed_public_files_after": 0}
