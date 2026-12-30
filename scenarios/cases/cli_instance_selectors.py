"""Check explicit local CLI selectors against two independent running lab kernels."""
import json
import uuid

from domains.python.cli_example_probe import DATA, KIND, PARAMS
from oracles.ledger import jsonl, query
from scenarios.cases.cli_example_roundtrip import TARGET, attach
from scenarios.common import require

CASE = {
    "id": "cli_instance_selectors", "title": "Explicit CLI selectors isolate two running kernels",
    "families": ["K10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/cli_example_probe.py", "oracles/ledger.py",
                "scenarios/cases/cli_example_roundtrip.py", "scenarios/common.py"],
}


def run(lab):
    other = type(lab)(lab.args, lab.root / "second", lab.sdk)
    call = ("call", TARGET, json.dumps({"message_type": KIND, "params": PARAMS, "data": DATA}), "--envelope")
    expected = ([], [])

    def check():
        for owner, records in zip((lab, other), expected):
            assert jsonl(owner.root / "example-execution.jsonl") == records
            rows = query(owner.db, "SELECT message_id,status,data FROM audit WHERE message_type=?", (KIND,))
            durable = {mid: (status, json.loads(data)) for mid, status, data in rows}
            wanted = {r["message_id"]: ("completed", {k: v for k, v in r.items() if k != "message_id"})
                      for r in records}
            assert len(rows) == len(wanted) and durable == wanted, rows

    def success(index, selector, path):
        receipt = require(lab.cli(*call, selector, str(path), timeout=15), "completed")
        value = {"type": KIND, "params": PARAMS, "data": DATA, "generation": ("first", "second")[index]}
        assert receipt["data"] == value, receipt
        expected[index].append({"message_id": receipt["message_id"], **value})
        check()

    def reject(args, diagnostic):
        rc, reply = lab.cli(*args, timeout=15)
        assert rc != 0 and not reply.get("stdout") and diagnostic in reply.get("stderr", ""), reply
        check()

    try:
        other.start()
        attach(lab, "first")
        attach(other, "second")
        config = lab.root / "second-boot.json"
        lab.save(config, {"db_path": str(other.db), "domains": []})
        unserved = lab.root / "unserved.db"
        unserved.touch(exist_ok=False)
        broken = lab.root / "invalid-boot.json"
        broken.write_text("{", encoding="utf-8")
        unused_pipe = "atl-lab-absent-" + uuid.uuid4().hex[:20]
        check()
        success(0, "--db", lab.db)
        success(1, "--config", config)
        reject((*call, "--db", str(unserved)), "cannot connect to the running kernel")
        reject((*call, "--config", str(broken)), "ConfigParseFailed")
        assert lab.ctl("ping")[0] == 0 and other.ctl("ping")[0] == 0
        reject(("control", "ping", "--pipe", unused_pipe), "cannot connect to")
        success(1, "--config", config)
        success(0, "--db", lab.db)
        ids = {row["message_id"] for records in expected for row in records}
        assert len(ids) == 4
        assert unserved.stat().st_size == 0
        return {"selected_generations": ["first", "second", "second", "first"],
                "rejected_selectors": ["unserved_db", "malformed_config", "unknown_control_endpoint"],
                "business_executions_per_instance": [2, 2], "independent_terminal_rows": len(ids)}
    finally:
        other.close()
