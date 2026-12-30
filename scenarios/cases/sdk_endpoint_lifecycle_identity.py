"""Normal attachment and replacement allocate distinct SDK endpoint identities."""
import secrets
import sys
from pathlib import Path

from oracles.ledger import query
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "sdk_endpoint_lifecycle_identity", "title": "Distinct SDK endpoints in concurrent and successive live domains",
    "families": ["A05"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/endpoint_identity_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/rolling_generation_contracts.py"],
}

def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/endpoint_identity_probe.py"
    key = lab.root / "endpoint-label-key"

    def launch(role, generation, update=False):
        spec = lab.root / f"{role}-{generation}.json"
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role, generation], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False})
        args = ("update", role) if update else ("attach",)
        code, result = lab.ctl(*args, "--spec", str(spec))
        assert code == 0, result
        lab.names.add(role)
        wait_for(lambda: lab.ctl("handlers", "--target", role+".sample", "--json")[1]
                 .get("data", {}).get("count") == 1, "SDK endpoint probe ready")

    def capture():
        rc, response = lab.ctl("list")
        assert rc == 0, response
        pids = {row["domain_id"]: row["pid"] for row in response["data"]["domains"]}
        result = {}
        for role in ("alpha", "beta"):
            target = role+".sample"
            rc, discovery = lab.ctl("handlers", "--target", target, "--json")
            assert rc == 0 and discovery["data"]["count"] == 1
            handler, = discovery["data"]["handlers"]
            receipt = require(lab.call(target, "Sample", {}), "completed")
            data = receipt["data"]
            assert data["pid"] == pids[role] > 0 and handler["instance_id"] > 0
            assert len(data["labels"]) == 2 and all(len(label) == 32 for label in data["labels"])
            assert query(lab.db, "SELECT target,status FROM audit WHERE message_id=?",
                         (receipt["message_id"],)) == [(target, "completed")]
            result[role] = dict(data, instance_id=handler["instance_id"])
        assert len({row["pid"] for row in result.values()}) == 2
        assert len({label for row in result.values() for label in row["labels"]}) == 4
        return result

    try:
        key.write_bytes(secrets.token_bytes(32))
        launch("alpha", "initial")
        launch("beta", "peer")
        old = capture()
        launch("alpha", "replacement", update=True)
        new = capture()
        assert (old["alpha"]["generation"], new["alpha"]["generation"]) == ("initial", "replacement")
        assert old["beta"]["generation"] == "peer" and old["beta"] == new["beta"]
        assert old["alpha"]["instance_id"] != new["alpha"]["instance_id"]
        assert old["alpha"]["pid"] != new["alpha"]["pid"]
        assert len({label for row in (old["alpha"], new["alpha"], old["beta"])
                    for label in row["labels"]}) == 6
        lab.save(lab.root / "endpoint-label-observations.json", {"before": old, "after": new})
        return {"live_domain_pairs": 2, "distinct_direction_labels": 6, "business_receipts": 4}
    finally:
        key.unlink(missing_ok=True)
