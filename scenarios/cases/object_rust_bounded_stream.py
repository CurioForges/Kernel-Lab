"""Measure three ordinary Rust VFS variants through the public SDK."""
import hashlib
import os
from pathlib import Path
import shutil

from oracles.ledger import query
from scenarios.cases.object_rust_explicit_put import LOCK
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_rust_bounded_stream",
    "title": "Rust VFS streams exact 0, 8 MiB and 256 MiB objects",
    "families": ["G01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/object_rust_stream_probe.rs", "oracles/ledger.py",
                "scenarios/cases/object_rust_explicit_put.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}
CHUNK = 262144
SIZES = (0, 8388608, 268435456)


def expected(size):
    assert size in SIZES
    digest = hashlib.sha256()
    for ordinal in range(size // CHUNK):
        group, within_group = divmod(ordinal, 256)
        start = 5 + group * 41 + within_group * 67
        pattern = bytes((start + j * 11) & 255 for j in range(256))
        digest.update(pattern * (CHUNK // 256))
    return digest.hexdigest()


def run(lab):
    if shutil.disk_usage(lab.root).free < 2 * 1024 ** 3:
        raise RuntimeError("2 GiB fixture disk headroom is required")
    owner = "ruststream"
    binary = Path(os.environ["LAB_RUST_OBJECT_PROBE"]).resolve(strict=True)
    lock = Path(os.environ["LAB_RUST_OBJECT_LOCK"]).resolve(strict=True)
    binary_hash = hashlib.sha256(binary.read_bytes()).hexdigest()
    assert binary_hash == os.environ["LAB_RUST_OBJECT_PROBE_SHA256"]
    assert hashlib.sha256(lock.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == LOCK
    spec = lab.root / (owner + ".json")
    lab.save(spec, {"domain_id": owner, "command": str(binary), "working_dir": str(lab.root),
                    "args": [owner], "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"stream fixture could not attach: {reply}")
    lab.names.add(owner)
    target = owner + ".measure"
    wait_for(lambda: lab.ctl("handlers", "--target", target, "--json")[1].get("data", {}).get("count") == 1,
             "Rust stream fixture registered")
    root = (lab.root / "objects" / owner).resolve()
    samples = []
    for size in SIZES:
        name = f"stream-{size}.bin"
        reply = require(lab.call(target, "ObjectSize", {"size": size}), "completed")
        assert reply["data"] == {"written": size, "read": size, "metadata": [owner, name, size]}
        row, = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects"
                             " WHERE virtual_path = ?", (name,))
        assert list(row[:3]) == [owner, name, size]
        physical = Path(row[4]).resolve()
        assert physical.parent == root and physical.name == row[3] and physical.stat().st_size == size
        with physical.open("rb") as inp:
            got = hashlib.sha256()
            for block in iter(lambda: inp.read(CHUNK), b""):
                got.update(block)
        assert got.hexdigest() == expected(size)
        samples.append({"size": size, "sha256": got.hexdigest(), "message_id": reply["message_id"]})
    assert len({v["message_id"] for v in samples}) == len(SIZES)
    assert len(query(lab.db, "SELECT object_id FROM objects")) == len(SIZES)
    return {"samples": samples, "independent_index_and_bytes": True, "fixture_chunk_size": CHUNK,
            "rust_probe_sha256": binary_hash, "rust_lock_sha256": LOCK,
            "rust_sdk_git_tree": "dc07d5de4cafe1671b40d2c8f0573eaa63672ca9"}
