"""Check exact 1 KiB and 256 MiB SDK file contents, not IPC or load limits."""
import hashlib
from pathlib import Path
import shutil
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_bounded_stream",
    "title": "Python VFS streams exact 1 KiB and 256 MiB objects",
    "families": ["G01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_stream_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def expected(size):
    digest = hashlib.sha256()
    block_bytes = 256 * 1024
    for block in range((size + block_bytes - 1) // block_bytes):
        seed = hashlib.sha256(("lab-block-%04d" % block).encode("ascii")).digest()
        count = min(block_bytes, size - block * block_bytes)
        full, tail = divmod(count, len(seed))
        digest.update(seed * full + seed[:tail])
    return digest.hexdigest()


def run(lab):
    if shutil.disk_usage(lab.root).free < 2 * 1024 ** 3:
        raise RuntimeError("2 GiB fixture disk headroom is required")
    owner = "objectstream"
    probe = Path(__file__).resolve().parents[2] / "domains/python/object_stream_probe.py"
    config = lab.root / (owner + ".json")
    lab.save(config, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                      "args": [str(probe), owner], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(config))
    if rc:
        raise RuntimeError(f"stream fixture could not attach: {reply}")
    lab.names.add(owner)
    target = owner + ".measure"
    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1].get("data", {}).get("count") == 1,
             "stream fixture registered")
    root = (lab.root / "objects" / owner).resolve()
    summary = []
    for size in (1024, 268435456):
        name = f"stream-{size}.bin"
        reply = require(lab.call(target, "ObjectSize", {"size": size}), "completed")
        want = expected(size)
        assert reply["data"] == {"written": size, "read": size, "sha256": want, "metadata": [owner, name, size]}
        row, = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects WHERE virtual_path=?",
                     (name,))
        assert list(row[:3]) == [owner, name, size]
        physical = Path(row[4]).resolve()
        assert physical.parent == root and physical.name == row[3] and physical.stat().st_size == size
        with physical.open("rb") as inp:
            got = hashlib.sha256()
            for b in iter(lambda: inp.read(262144), b""):
                got.update(b)
        assert got.hexdigest() == want
        summary.append({"size": size, "sha256": want, "message_id": reply["message_id"]})
    assert len({sample["message_id"] for sample in summary}) == 2
    assert query(lab.db, "SELECT COUNT(*) FROM objects") == [(2,)]
    return {"samples": summary, "independent_index_and_bytes": True, "fixture_chunk_size": 262144}
