"""Two concurrent isolated kernels must not share the same C4 namespace."""
import hashlib
from pathlib import Path
import sys

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "instance_c4_root_isolation", "title": "Independent C4 roots with the same domain and virtual name",
    "families": ["A10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_names_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    owner, name = "objectnames", "plain.bin"
    probe = Path(__file__).resolve().parents[2] / "domains/python/object_names_probe.py"

    def attach(instance):
        spec = instance.root / "objectnames.json"
        instance.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(instance.root),
                             "args": [str(probe), owner], "auto_restart": False,
                             "env": {"PYTHONPATH": str(instance.sdk)}})
        rc, reply = instance.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        instance.names.add(owner)
        wait_for(lambda: instance.ctl("handlers", "--target", owner + ".inspect", "--json")[1]
                 .get("data", {}).get("count") == 1, "C4 reader registered")

    def moment(instance, text):
        rows = query(instance.db, "SELECT owner, virtual_path, object_id, physical_path, size FROM objects")
        root = (instance.root / "objects" / owner).resolve()
        reply = require(instance.call(owner + ".inspect", "ObjectInspect", {"name": name}), "completed")
        got = reply["data"]
        if text is None:
            assert got == {"status": "execution_failed", "error": "object_not_found", "listed": []} and rows == []
            assert not root.exists() or not list(root.iterdir())
        else:
            data = text.encode("ascii")
            row, = rows
            who, virt, ident, where, size = row
            file = Path(where).resolve()
            assert (who, virt, size) == (owner, name, len(data))
            assert file.parent == root and file.name == ident and list(root.iterdir()) == [file]
            assert file.read_bytes() == data
            assert got == {"status": "completed", "owner": owner, "path": name, "size": size,
                           "listed": [name], "sha256": hashlib.sha256(data).hexdigest()}
        return {"id": reply["message_id"], "rows": rows, "result": got}

    def write(instance, text):
        reply = require(instance.call(owner + ".replace", "ObjectReplace", {"text": text}), "completed")
        data = text.encode("ascii")
        assert reply["data"] == {"path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        return reply["message_id"]

    other = type(lab)(lab.args, lab.root / "second-instance", lab.sdk)
    try:
        other.start()
        assert lab.pipe != other.pipe and lab.p.pid != other.p.pid
        attach(lab)
        attach(other)
        first_absent = moment(lab, None)
        first_put = write(lab, "alpha")
        second_absent = moment(other, None)
        second_put = write(other, "beta-replacement")
        second_initial = moment(other, "beta-replacement")
        first_initial = moment(lab, "alpha")
        first_replaced = write(lab, "z")
        first_final = moment(lab, "z")
        second_final = moment(other, "beta-replacement")
        assert second_initial["rows"] == second_final["rows"]
        assert Path(first_final["rows"][0][3]).parent != Path(second_final["rows"][0][3]).parent
        lab.save(lab.root / "c4-root-observations.json", {
            "pids": [lab.p.pid, other.p.pid], "put_ids": [first_put, second_put, first_replaced],
            "first": [first_absent, first_initial, first_final], "second": [second_absent, second_initial, second_final],
        })
        return {"same_domain_and_virtual_path": True, "independent_root_and_index": True}
    finally:
        other.close()

