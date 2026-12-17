"""Validate one 256 MiB Node VFS object against independent bytes and index."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from oracles.ledger import query
from scenarios.cases.object_python_bounded_stream import expected
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_node_bounded_stream",
    "title": "Node VFS streams an exact 256 MiB object",
    "families": ["G01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/nodejs/object_stream_probe.cjs", "oracles/ledger.py",
                "scenarios/cases/object_python_bounded_stream.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}
NODE_HASH = "d304b974509fe724f038a013a49d2f91dcb3acf645550e6c327fe2af8f5206b1"


def run(lab):
    if shutil.disk_usage(lab.root).free < 2 * 1024 ** 3:
        raise RuntimeError("2 GiB fixture disk headroom is required")
    node = shutil.which("node")
    entry = os.getenv("LAB_NODE_SDK")
    if not node or not entry:
        raise RuntimeError("frozen Node SDK location and Node runtime required")
    entry = Path(entry).resolve(strict=True)
    raw = entry.read_bytes()
    if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != NODE_HASH:
        raise RuntimeError("Node SDK canonical entry hash does not match frozen candidate")
    owner, size = "nodestream", 268435456
    name = f"stream-{size}.bin"
    probe = Path(__file__).resolve().parents[2] / "domains/nodejs/object_stream_probe.cjs"
    config = lab.root / (owner + ".json")
    lab.save(config, {"domain_id": owner, "command": node, "working_dir": str(lab.root),
                      "args": [str(probe), str(entry), owner], "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(config))
    if rc:
        raise RuntimeError(f"stream fixture could not attach: {reply}")
    lab.names.add(owner)
    target = owner + ".measure"
    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1].get("data", {}).get("count") == 1,
             "Node stream fixture registered")
    reply = require(lab.call(target, "ObjectSize", {}), "completed")
    want = expected(size)
    assert reply["data"] == {"written": size, "read": size, "sha256": want, "metadata": [owner, name, size]}
    row, = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects")
    assert list(row[:3]) == [owner, name, size]
    physical = Path(row[4]).resolve()
    root = (lab.root / "objects" / owner).resolve()
    assert physical.parent == root and physical.name == row[3] and physical.stat().st_size == size
    with physical.open("rb") as inp:
        got = hashlib.sha256()
        for block in iter(lambda: inp.read(262144), b""):
            got.update(block)
    assert got.hexdigest() == want
    return {"samples": [{"size": size, "sha256": want, "message_id": reply["message_id"]}],
            "independent_index_and_bytes": True, "fixture_chunk_size": 262144,
            "sdk_canonical_sha256": NODE_HASH, "sdk_entry_sha256": hashlib.sha256(raw).hexdigest(),
            "node_version": subprocess.check_output([node, "--version"], text=True, timeout=5).strip()}
