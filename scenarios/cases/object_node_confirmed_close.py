"""Use the frozen Node SDK and an independent SQLite/file-content oracle."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_node_confirmed_close",
    "title": "Node C4 keeps flushed bytes private until confirmed close",
    "families": ["G01", "G02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/nodejs/object_close_probe.cjs", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}
NODE_HASH = "d304b974509fe724f038a013a49d2f91dcb3acf645550e6c327fe2af8f5206b1"


def run(lab):
    owner = "nodeobjects"
    node = shutil.which("node")
    entry = os.getenv("LAB_NODE_SDK")
    if not node or not entry:
        raise RuntimeError("frozen Node SDK location and Node runtime required")
    entry = Path(entry).resolve(strict=True)
    raw = entry.read_bytes()
    if hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != NODE_HASH:
        raise RuntimeError("Node SDK canonical entry hash does not match frozen candidate")
    script = Path(__file__).resolve().parents[2] / "domains/nodejs/object_close_probe.cjs"
    spec = lab.root / "nodeobjects.json"
    lab.save(spec, {"domain_id": owner, "command": node, "working_dir": str(lab.root),
                    "args": [str(script), str(entry), owner], "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"Node object fixture failed to attach: {reply}")
    lab.names.add(owner)
    wait_for(lambda: lab.ctl("handlers", "--target", owner + ".stage", "--json")[1].get(
        "data", {}).get("count") == 1, "Node C4 fixture registered")

    root = (lab.root / "objects" / owner).resolve()

    def oracle():
        actual = {}
        rows = query(lab.db, "SELECT owner,virtual_path,size,object_id,physical_path FROM objects WHERE owner=?",
                     (owner,))
        for o, key, size, ident, index_path in rows:
            file = Path(index_path).resolve()
            assert file.parent == root and file.name == ident
            assert file.stat().st_size == size
            actual[key] = {"meta": [o, key, size, ident], "sha256": hashlib.sha256(file.read_bytes()).hexdigest()}
        assert {f.name for f in root.iterdir() if f.is_file()} == {x["meta"][3] for x in actual.values()}
        return actual

    def compare(public, rows, key):
        assert sorted(public["listing"]) == sorted(x["meta"][:3] for x in rows.values())
        if key in rows:
            assert public == {"present": True, "listing": public["listing"],
                              "metadata": rows[key]["meta"][:3], "sha256": rows[key]["sha256"]}
        else:
            assert public == {"present": False, "listing": public["listing"], "error": "object_not_found"}

    samples = []
    expected = {}
    for size, version in [(0, 0), (1024, 0), (8388608, 0), (1024, 1)]:
        key = f"proof-{size}.bin"
        step = require(lab.call(owner + ".stage", "Stage", {"size": size, "version": version}),
                       "completed")["data"]
        assert step["written_size"] == size
        before = oracle()
        assert before == expected
        compare(step["visible"], before, key)
        closed = require(lab.call(owner + ".commit", "Commit", {}), "completed")["data"]
        rows = oracle()
        assert set(rows) == set(before) | {key}
        assert {k: v for k, v in rows.items() if k != key} == {k: v for k, v in before.items() if k != key}
        want_block = bytes((i * 13 + 17 + version * 49) % 256 for i in range(256))
        q, rem = divmod(size, 256)
        want_hash = hashlib.sha256(want_block * q + want_block[:rem]).hexdigest()
        assert rows[key]["meta"][:3] == [owner, key, size]
        assert rows[key]["sha256"] == want_hash
        compare(closed, rows, key)
        if version:
            assert before[key]["meta"][3] == rows[key]["meta"][3]
            assert before[key]["sha256"] != want_hash
        samples.append({"size": size, "version": version, "pre_close": step["visible"]["present"],
                        "sha256": want_hash, "metadata": rows[key]["meta"],
                        "same_object_id_on_overwrite": bool(version)})
        expected = rows
    return {"samples": samples, "sdk_canonical_sha256": NODE_HASH,
            "sdk_entry_sha256": hashlib.sha256(raw).hexdigest(),
            "node_version": subprocess.check_output([node, "--version"], text=True, timeout=5).strip()}
