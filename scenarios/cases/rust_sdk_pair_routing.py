"""Add the five routes involving the isolated frozen-source Rust SDK peer."""
import hashlib
import os
from pathlib import Path

from scenarios.cases.sdk_pair_routing import CASE as BASE, run_pairs

CASE = {
    "id": "rust_sdk_pair_routing", "title": "Native Rust SDK routes to Python, Node and Rust",
    "families": ["L01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": [*BASE["sources"], "scenarios/cases/sdk_pair_routing.py", "domains/sdk_pair_probe.rs"],
}


def run(lab):
    binary = Path(os.environ["LAB_RUST_PAIR_PROBE"]).resolve(strict=True)
    digest = hashlib.sha256(binary.read_bytes()).hexdigest()
    assert digest == os.environ["LAB_RUST_PAIR_PROBE_SHA256"], "wrong Rust SDK peer binary"
    languages = ("python", "node", "rust")
    combinations = [(issuer, receiver) for issuer in languages for receiver in languages
                    if "rust" in (issuer, receiver)]
    lock_path = Path(os.environ["LAB_RUST_PAIR_LOCK"]).resolve(strict=True)
    lock_digest = hashlib.sha256(lock_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert lock_digest == "03423590e5e95154adf7dc917c89f51ec685bebbf9a7480864375579cf3ccdfe"
    evidence = run_pairs(lab, languages, combinations, rust_binary=binary)
    evidence["rust_probe_sha256"] = digest
    evidence["rust_lock_sha256"] = lock_digest
    return evidence
