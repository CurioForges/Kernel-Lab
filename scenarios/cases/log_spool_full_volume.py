"""Observe ENOSPC on a private tiny volume used only by a disposable log spool."""
import errno
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.log_history_byte_budget import eventually
from scenarios.common import require

CASE = {
    "id": "log_spool_full_volume", "title": "Dedicated log spool volume exhausted and restored",
    "families": ["H04"], "scope": "partial family sample", "platforms": ["linux"],
    "sources": ["controller/lab.py", "domains/python/log_spool_volume_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_history_byte_budget.py", "scenarios/common.py"],
}
PREFIX = "lab-spool-volume-"

def run(lab):
    if os.readlink("/proc/self/ns/mnt") == os.readlink("/proc/1/ns/mnt"):
        raise RuntimeError("this test requires an unshared private mount namespace")
    root = lab.root.resolve()
    assert root.parent == lab.args.output.resolve()
    medium = root / "spool-tmpfs"
    medium.mkdir()
    mounted = False
    try:
        lab.close()
        lab.db = root / "isolated-main.db"
        subprocess.run(["mount", "-t", "tmpfs", "-o", "size=4m,nodev,nosuid,noexec", "lab-log-spool", str(medium)],
                       check=True)
        mounted = True
        source = medium / "spool.sqlite"
        Path(str(lab.db) + ".log-spool.sqlite").symlink_to(source)
        lab.start()
        assert source.is_file() and source.stat().st_dev != lab.db.stat().st_dev
        assert Path(str(source) + "-wal").is_file()
        p = root / "fullprobe.json"
        script = Path(__file__).resolve().parents[2] / "domains/python/log_spool_volume_probe.py"
        lab.save(p, {"domain_id": "fullprobe", "command": sys.executable, "working_dir": str(root),
                     "args": [str(script)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
        assert lab.ctl("attach", "--spec", str(p))[0] == 0
        lab.names.add("fullprobe")
        eventually(lambda: lab.ctl("handlers", "--target", "fullprobe.health", "--json")[1]
                   .get("data", {}).get("count") == 1, "probe ready")

        def emit(phase):
            assert require(lab.call("fullprobe.emit", "Emit", {"phase": phase}), "completed")["data"] == {"phase": phase}

        def health():
            return require(lab.call("fullprobe.health", "Health", {}), "completed")["data"]["logging"]["persistence_error"]

        def records():
            return query(lab.db, "SELECT id,message FROM hub_logs WHERE message LIKE ? ORDER BY id", (PREFIX + "%",))

        assert health() is None
        emit("baseline")
        baseline = eventually(records, "baseline committed to main history")
        assert len(baseline) == 1 and baseline[0][1] == PREFIX + "baseline"
        before = os.statvfs(medium)
        assert 0 < before.f_bavail * before.f_frsize <= 4 * 1024 * 1024
        filler = medium / "temporary-reservation"
        try:
            with filler.open("xb") as fd:
                capacity = before.f_bavail * before.f_frsize
                os.posix_fallocate(fd.fileno(), 0, capacity)
                try:
                    os.posix_fallocate(fd.fileno(), capacity, before.f_frsize)
                except OSError as exc:
                    assert exc.errno == errno.ENOSPC
                else:
                    raise AssertionError("isolated filesystem did not reject allocation")
                assert os.statvfs(medium).f_bavail == 0
                emit("full")
                detail = eventually(health, "public runtime reports journal append failure")
                assert "database or disk is full" in detail.lower(), detail
                assert records() == baseline
                with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as spool:
                    assert spool.execute("SELECT count(*) FROM pending_logs WHERE record LIKE ?",
                                         (f"%{PREFIX}full%",)).fetchone() == (0,)
                lab.save(root / "full-volume.json", {"errno": errno.ENOSPC, "free_blocks": 0, "error": detail,
                        "main": baseline, "medium_device": source.stat().st_dev, "main_device": lab.db.stat().st_dev})
        finally:
            filler.unlink(missing_ok=True)
        assert os.statvfs(medium).f_bavail > 0
        emit("recovered")
        final = eventually(lambda: (r if len(r := records()) == 2 else None), "new log persisted after release")
        assert [x[1] for x in final] == [PREFIX + "baseline", PREFIX + "recovered"] and final[0] == baseline[0]
        lab.save(root / "restored-volume.json", {"main": final, "health": health(),
                 "free_blocks": os.statvfs(medium).f_bavail})
        lab.close()
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as spool:
            with closing(sqlite3.connect(root / "retained-spool.sqlite")) as retained:
                spool.backup(retained)
        return {"media_fault": "ENOSPC", "capacity_bytes": 4 * 1024 * 1024, "final_records": 2}
    finally:
        try:
            lab.close()
        finally:
            if mounted:
                subprocess.run(["umount", str(medium)], check=True)
