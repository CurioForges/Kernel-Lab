"""Exercise real C4 writes and a domain exit on a bounded private C4 volume."""
import errno
import hashlib
import os
import subprocess
import sys
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.log_history_byte_budget import eventually
from scenarios.common import require

CASE = {
    "id": "c4_full_volume_exit", "title": "C4 write failure, domain exit and recovery on a bounded volume",
    "families": ["M04"], "scope": "partial family sample", "platforms": ["linux"],
    "sources": ["controller/lab.py", "domains/python/c4_full_volume_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_history_byte_budget.py", "scenarios/common.py"],
}

def run(lab):
    if os.readlink("/proc/self/ns/mnt") == os.readlink("/proc/1/ns/mnt"):
        raise RuntimeError("this test requires an unshared private mount namespace")
    root = lab.root.resolve()
    assert root.parent == lab.args.output.resolve()
    medium = root / "objects"
    medium.mkdir(exist_ok=True)
    mounted = False
    role = "c4full"
    spec = root / "c4full.json"
    script = Path(__file__).resolve().parents[2] / "domains/python/c4_full_volume_probe.py"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(root),
                     "args": [str(script)], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    def attach():
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)
        eventually(lambda: lab.ctl("handlers", "--target", role + ".inspect", "--json")[1]
                   .get("data", {}).get("count") == 1, "C4 domain ready")
        return reply["data"]["pid"]

    def inspect():
        return require(lab.call(role + ".inspect", "Inspect", {}), "completed")["data"]

    def files():
        rows = query(lab.db, "SELECT virtual_path,physical_path,size FROM objects WHERE owner=? ORDER BY virtual_path", (role,))
        metadata = {}
        for name, path, size in rows:
            path = Path(path).resolve(strict=True)
            assert path.is_relative_to(medium.resolve()) and path.stat().st_dev == medium.stat().st_dev
            raw = path.read_bytes()
            assert len(raw) == size
            metadata[name] = {"digest": hashlib.sha256(raw).hexdigest(), "path": path.name, "size": size}
        return metadata

    def free():
        return os.statvfs(medium).f_bavail

    try:
        lab.close()
        subprocess.run(["mount", "-t", "tmpfs", "-o", "size=4m,nodev,nosuid,noexec", "lab-c4-volume", str(medium)], check=True)
        mounted = True
        lab.start()
        assert medium.stat().st_dev != lab.db.stat().st_dev
        old = attach()
        before_call = require(lab.call(role + ".write", "Put", {"phase": "baseline"}), "completed")
        assert before_call["data"] == {"size": 18, "pid": old}
        before = files()
        digests = {k: v["digest"] for k, v in before.items()}
        assert digests == {"baseline.bin": hashlib.sha256(b"previous-confirmed").hexdigest()}
        assert inspect() == {"digests": digests, "pid": old}
        m = os.statvfs(medium)
        assert 0 < m.f_bavail * m.f_frsize <= 4 * 1024 * 1024
        filler = medium / "temporary-reservation"
        try:
            with filler.open("xb") as fd:
                capacity = m.f_bavail * m.f_frsize
                os.posix_fallocate(fd.fileno(), 0, capacity)
                try:
                    os.posix_fallocate(fd.fileno(), capacity, m.f_frsize)
                except OSError as exc:
                    assert exc.errno == errno.ENOSPC
                else:
                    raise AssertionError("reserve exceeded fixed medium without ENOSPC")
                assert free() == 0
                blocked = require(lab.call(role + ".write", "Put", {"phase": "full"}), "execution_failed")
                assert "no space left" in str(blocked).lower(), blocked
                during = files()
                during_sdk = inspect()
                assert during["baseline.bin"] == before["baseline.bin"] and during_sdk["pid"] == old
                assert during_sdk["digests"] == {k: v["digest"] for k, v in during.items()}
                exited = require(lab.call(role + ".exit_fixture", "ExitFixture", {}), "execution_failed")
                eventually(lambda: not Path(f"/proc/{old}").exists(), "old fixture PID actually exited")
                rc, detached = lab.ctl("detach", role)
                assert rc == 0 and detached["ok"], detached
                lab.names.remove(role)
                exited_files = files()
                assert free() == 0 and exited_files["baseline.bin"] == before["baseline.bin"]
                lab.save(root / "c4-full.json", {"errno": errno.ENOSPC, "free": 0, "prior": before, "during": during, "after_exit_full": exited_files,
                         "blocked_id": blocked["message_id"], "exit_id": exited["message_id"], "old_pid": old,
                         "medium_device": medium.stat().st_dev, "ledger_device": lab.db.stat().st_dev})
        finally:
            filler.unlink(missing_ok=True)
        assert free() > 0
        new = attach()
        reopened = inspect()
        assert new != old and reopened["pid"] == new and reopened["digests"]["baseline.bin"] == digests["baseline.bin"]
        after_call = require(lab.call(role + ".write", "Put", {"phase": "recovered"}), "completed")
        assert after_call["data"] == {"size": 15, "pid": new}
        after = files()
        assert after["baseline.bin"] == before["baseline.bin"]
        digests["recovered.bin"] = hashlib.sha256(b"fresh-confirmed").hexdigest()
        final_sdk = inspect()
        assert {k: v["digest"] for k, v in after.items()} == final_sdk["digests"]
        assert all(final_sdk["digests"][k] == digest for k, digest in digests.items())
        for v in after.values():
            (root / ("retained-" + v["path"])).write_bytes((medium / role / v["path"]).read_bytes())
        lab.save(root / "c4-restored.json", {"free": free(), "new_pid": new, "final": after, "reopened": reopened,
                 "baseline_id": before_call["message_id"], "recovered_id": after_call["message_id"]})
        assert all("full.bin" not in stage for stage in (during, exited_files, reopened["digests"], after)), (
            "failed C4 write must not publish an object; see fault and recovery snapshots")
        return {"fault": "ENOSPC", "exit": "domain", "control": "new_business"}
    finally:
        try:
            lab.close()
        finally:
            if mounted:
                subprocess.run(["umount", str(medium)], check=True)
