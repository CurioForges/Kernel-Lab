"""Verify the native zero-domain boot and dynamic Python SDK attach path."""
from oracles.ledger import executions, snapshot
from scenarios.common import require

CASE = {
    "id": "empty_boot_attach", "title": "Native zero-domain boot and dynamic SDK attach",
    "families": ["A01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/probe.py", "scenarios/common.py", "oracles/ledger.py"],
}


def domains(lab):
    rc, result = lab.ctl("list")
    assert rc == 0, result
    return {domain["domain_id"] for domain in result["data"]["domains"]}


def run(lab):
    before = domains(lab)
    assert not before, before
    lab.attach("worker0", "dynamic")
    assert domains(lab) == {"worker0"}
    reply = require(lab.echo("dynamic-boot-proof", "store"), "completed")
    assert reply["data"] == {"id": "dynamic-boot-proof", "role": "worker0", "generation": "dynamic"}, reply
    rows = require(lab.call("worker0.read", "Read", {}), "completed")["data"]["items"]
    assert [row["record_id"] for row in rows] == ["dynamic-boot-proof"], rows
    assert [row["message_id"] for row in executions(lab.root)] == [reply["message_id"]]
    rc, detached = lab.ctl("detach", "worker0")
    assert rc == 0, detached
    lab.names.remove("worker0")
    assert not domains(lab)
    ledger = snapshot(lab.db)
    assert ledger["integrity"] == [("ok",)] and ledger["live"] == ledger["outbox"] == 0, ledger
    assert not ledger["duplicate_terminal"], ledger
    return {"boot_domains": sorted(before), "completed_message": reply["message_id"],
            "domains_after_detach": [], "ledger": ledger}
