"""Observe native SQLite spill for ordinary transient SDK traffic on Linux."""
import hashlib
import os
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from oracles.ledger import jsonl, query
from scenarios.cases.log_history_byte_budget import eventually
from scenarios.common import require

CASE = {
    "id": "transient_sdk_spill", "title": "Paused SDK receiver spills transient business to temporary SQLite",
    "families": ["E02"], "scope": "partial family sample", "platforms": ["linux"],
    "sources": ["controller/lab.py", "domains/python/transient_spill_probe.py", "oracles/ledger.py",
                "scenarios/cases/log_history_byte_budget.py", "scenarios/common.py"],
}


def run(lab):
    root = lab.root
    script = Path(__file__).resolve().parents[2] / "domains/python/transient_spill_probe.py"
    for role, handler in (("spillsrc", "run"), ("sinkvolatile", "sink"), ("sinkephemeral", "sink")):
        path = root / (role + ".json")
        lab.save(path, {"domain_id": role, "command": sys.executable, "working_dir": str(root),
                        "args": [str(script), role], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        assert rc == 0, reply
        lab.names.add(role)
        eventually(lambda: lab.ctl("handlers", "--target", role + "." + handler, "--json")[1]
                   .get("data", {}).get("count") == 1, role + " registered")
    lab.attach("worker0")
    tmp = Path(os.environ["SQLITE_TMPDIR"]).resolve()
    assert tmp.is_relative_to(root.parent.resolve())
    tmp.mkdir()
    fd_root = Path(f"/proc/{lab.p.pid}/fd")

    def spill_files():
        files = {}
        for fd in fd_root.iterdir():
            try:
                name = os.readlink(fd)
                if not name.startswith(str(tmp) + "/etilqs_"):
                    continue
                with fd.open("rb") as f:
                    header = f.read(16)
                if header == b"SQLite format 3\x00":
                    stat = fd.stat()
                    files[stat.st_ino] = {"name": Path(name).name, "inode": stat.st_ino, "bytes": stat.st_size}
            except FileNotFoundError:
                continue
        return files

    def db_counts(kind, target):
        return {
            "audit": query(lab.db, "SELECT count(*) FROM audit WHERE target=? AND message_type=?", (target, kind))[0][0],
            "outbox": query(lab.db, "SELECT count(*) FROM kernel_outbox WHERE json_extract(frame,'$.target')=? "
                            "AND json_extract(frame,'$.message_type')=?", (target, kind))[0][0],
        }

    def volatile_status(pid):
        return next(x.split(":", 1)[1].strip() for x in Path(f"/proc/{pid}/status").read_text().splitlines()
                    if x.startswith("State:"))

    for kind in ("Volatile", "Ephemeral"):
        role = "sink" + kind.lower()
        target = role + ".sink"
        pid = int((root / (role + ".pid")).read_text())
        assert f"PPid:\t{lab.p.pid}\n" in Path(f"/proc/{pid}/status").read_text()
        assert script.name in Path(f"/proc/{pid}/cmdline").read_bytes().decode()
        empty = {"audit": 0, "outbox": 0}
        assert db_counts(kind, target) == empty
        existing = spill_files()
        with ThreadPoolExecutor(max_workers=1) as pool:
            os.kill(pid, signal.SIGSTOP)
            try:
                eventually(lambda: volatile_status(pid).startswith("T"), "registered SDK receiver stopped")
                task = pool.submit(lab.call, "spillsrc.run", "Run", {"kind": kind})
                eventually((root / (kind + "-submitted")).exists, kind + " all submitted")
                fresh = {inode: f for inode, f in spill_files().items() if inode not in existing}
                assert len(fresh) == 1, fresh
                witness, = fresh.values()
                assert witness["bytes"] > 512 * 1024 and "(deleted)" in witness["name"], witness
                assert not (root / (role + "-seen.jsonl")).exists()
                assert db_counts(kind, target) == empty
                require(lab.echo("while-" + kind), "completed")
                assert volatile_status(pid).startswith("T")
                assert witness["inode"] in spill_files()
                lab.save(root / (kind + "-paused.json"),
                         {"spill": witness, "prior": list(existing), "status": volatile_status(pid), "db": empty})
            finally:
                os.kill(pid, signal.SIGCONT)
            assert require(task.result(timeout=35), "completed")["data"] == {"count": 64}
        seen = jsonl(root / (role + "-seen.jsonl"))
        sent = jsonl(root / (kind + "-sent.jsonl"))
        replies = jsonl(root / (kind + "-results.jsonl"))
        assert len(seen) == len(sent) == len(replies) == 64
        for i, (event, submission, result) in enumerate(zip(seen, sent, replies, strict=True)):
            label = f"lab-spill-{kind}-{i:02d}"
            digest = hashlib.sha256((label + "x" * 65536).encode()).hexdigest()
            assert event == [label, submission[1], kind, digest] and submission[0] == label
            assert result[0] == label and result[1]["status"] == "completed"
            assert (result[1]["message_id"], result[1]["data"]["digest"]) == (submission[1], digest)
        assert len({id_ for _, id_ in sent}) == 64 and db_counts(kind, target) == empty
        assert require(lab.call(target, "Durable", {"label": "after", "body": ""}), "completed")
        assert lab.ctl("detach", role)[0] == 0
        lab.names.remove(role)
        eventually(lambda: witness["inode"] not in spill_files(), kind + " retired temporary file")
        lab.save(root / (kind + "-after.json"), {"registered_after": True, "retired_inode": witness["inode"],
                                                 "remaining": list(spill_files()), "db": db_counts(kind, target)})
    return {"policies": ["Volatile", "Ephemeral"], "delivered_each": 64}
