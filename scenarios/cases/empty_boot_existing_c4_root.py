"""Boot a fresh isolated control instance against a precreated C4 root."""
import hashlib

from scenarios.cases.empty_boot_c4_activation import run as verify_c4

CASE = {
    "id": "empty_boot_existing_c4_root",
    "title": "Zero-domain control boot preserves and uses a preexisting C4 root",
    "families": ["A01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_owner_delete_probe.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py",
                "scenarios/cases/empty_boot_c4_activation.py"],
}


def run(lab):
    # The controller starts a baseline before entering the case. Use a separate fresh
    # ledger for the actual precreated-root boot; never reuse the baseline ledger.
    lab.close()
    lab.db = lab.root / "precreated-root.db"
    root = lab.root / "objects"
    assert not root.exists() and not lab.db.exists()
    root.mkdir()
    marker = root / "preexisting-marker"
    expected = b"preexisting c4 root marker\n"
    marker.write_bytes(expected)
    before = marker.stat()
    lab.start()
    result = verify_c4(lab)
    assert result["root_at_ping"] and result["root_before_write"]
    assert marker.read_bytes() == expected and marker.stat().st_mtime_ns == before.st_mtime_ns
    lab.save(lab.root / "precreated-root-marker.json", {
        "marker_sha256": hashlib.sha256(expected).hexdigest(),
        "precreated_before_fresh_ledger_launch": True,
        "marker_unchanged": True,
    })
    return dict(result, precreated_root=True, existing_marker_unchanged=True)

