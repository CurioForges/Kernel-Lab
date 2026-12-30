"""Verify the official Node SDK forwards snake_case and does not translate camelCase."""
import hashlib
import os
import shutil
import subprocess
import time
from pathlib import Path

from scenarios.common import require

CASE = {
    "id": "node_observer_parameters", "title": "Node SDK observer forwards exact parameter names",
    "families": ["H14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "domains/nodejs/observer_probe.cjs",
                "scenarios/common.py"],
}


def run(lab):
    node = shutil.which("node")
    sdk_path = os.getenv("LAB_NODE_SDK")
    expected = os.getenv("LAB_NODE_SDK_CANONICAL_SHA256")
    if not node or not sdk_path or not expected:
        raise RuntimeError("Node and explicit frozen SDK location and SHA-256 are needed for this case")
    entry = Path(sdk_path).resolve(strict=True)
    raw = entry.read_bytes()
    # Git may export a CRLF checkout on Windows, while Debian keeps the canonical LF bytes.
    canonical = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    if canonical != expected.lower():
        raise RuntimeError("frozen Node SDK canonical entry hash mismatch")

    lab.attach("worker0")
    sample = require(lab.echo("node-filter-id"), "completed")
    other = require(lab.echo("node-filter-other"), "completed")
    assert sample["message_id"] != other["message_id"]
    spec = lab.root / "nodeprobe.json"
    lab.save(spec, {"domain_id": "nodeprobe", "command": node, "working_dir": str(lab.root),
                    "args": [str(Path(__file__).resolve().parents[2] / "domains/nodejs/observer_probe.cjs"),
                             str(entry)],
                    "auto_restart": False})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc:
        raise RuntimeError(f"node fixture attach failed: {reply}")
    lab.names.add("nodeprobe")
    end = time.monotonic() + 10
    while not lab.ctl("handlers", "--target", "nodeprobe.observe", "--json")[1].get("data", {}).get("count"):
        if time.monotonic() >= end:
            raise RuntimeError("Node SDK did not register its witness")
        time.sleep(.04)

    def observe(params):
        out = require(lab.call("nodeprobe.observe", "Observe", params), "completed")["data"]
        assert out["count"] == len(out["events"]), out
        return out["events"]

    target = "worker0.echo"
    exact = observe({"message_id": sample["message_id"], "target": target})
    assert [r["status"] for r in exact] == ["sent", "received", "started", "completed"]
    assert all(r["message_id"] == sample["message_id"] and r["target"] == target for r in exact)
    source = exact[0]["source_domain"]
    assert source and all(r["source_domain"] == source for r in exact)
    assert observe({"message_id": sample["message_id"], "target": target, "source_domain": source}) == exact
    assert observe({"message_id": "not-a-message", "target": target}) == []
    assert observe({"target": target, "source_domain": "not-a-source"}) == []
    # Kernel recognizes only snake_case; Node must pass unknown fields unchanged.
    all_target = observe({"target": target})
    assert all_target == observe({"target": target, "messageId": "not-a-message", "sourceDomain": "not-a-source"})
    assert {r["message_id"] for r in all_target} == {sample["message_id"], other["message_id"]}
    return {"sdk_entry_sha256": hashlib.sha256(raw).hexdigest(), "sdk_canonical_sha256": canonical,
            "node_version": subprocess.check_output([node, "--version"], text=True, timeout=5).strip(),
            "exact_stages": len(exact), "camel_case_control_events": len(all_target)}
