"""Exercise a real read denial on exactly one isolated, owned Windows C4 file."""
import csv
import errno
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from oracles.ledger import query, snapshot
from scenarios.cases.rolling_generation_contracts import wait_for
from scenarios.common import require

CASE = {
    "id": "object_python_windows_read_permission",
    "title": "Windows C4 read access failure and exact permission restoration",
    "families": ["G06"], "scope": "partial family sample", "platforms": ["windows"],
    "sources": ["controller/lab.py", "domains/python/object_names_probe.py", "oracles/ledger.py",
                "scenarios/cases/rolling_generation_contracts.py", "scenarios/common.py"],
}


def run(lab):
    assert sys.platform == "win32"
    owner = "objectnames"
    script = Path(__file__).resolve().parents[2] / "domains/python/object_names_probe.py"
    spec = lab.root / "objectnames.json"
    lab.save(spec, {"domain_id": owner, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(script), owner], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    assert rc == 0, reply
    lab.names.add(owner)
    wait_for(lambda: lab.ctl("handlers", "--target", owner + ".inspect", "--json")[1]
             .get("data", {}).get("count") == 1, "object inspection handler registered")
    created = require(lab.call(owner + ".exercise", "ObjectNames", {}), "completed")

    def index():
        return query(lab.db, "SELECT virtual_path,object_id,physical_path,size FROM objects "
                     "WHERE owner=? ORDER BY virtual_path", (owner,))

    def inspect(name):
        return lab.call(owner + ".inspect", "ObjectInspect", {"name": name})

    baseline = index()
    root = (lab.root / "objects" / owner).resolve()
    assert root.is_relative_to(lab.root.resolve()) and len(baseline) == 3
    files = {name: Path(path) for name, _, path, _ in baseline}
    assert all(path.resolve() == path and path.parent == root and path.name == obj_id
               and path.is_file() and not path.is_symlink()
               for name, obj_id, _, _ in baseline for path in [files[name]])
    assert set(root.iterdir()) == set(files.values())
    target = files["plain.bin"]
    before = {name: path.read_bytes() for name, path in files.items()}
    digest = {name: hashlib.sha256(data).hexdigest() for name, data in before.items()}
    first = require(inspect("plain.bin"), "completed")
    assert first["data"]["sha256"] == digest["plain.bin"]
    # Use a single fixture file, never a directory, another user, or a system ACL.
    # Save and restore the original DACL even if denial or the probe fails.
    sid = next(csv.reader([subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"])
                           .decode(errors="replace").strip()]))[-1]
    assert sid.startswith("S-1-") and all(c in "S-0123456789" for c in sid)
    # Read and restore only this exact owned file's access-control section.
    # icacls /restore can require privileges absent on this host; do not ask for
    # any additional privilege. Undo our one explicit ACE and verify all ACE bytes
    # and the inheritance protection bit, not Windows' auto-inheritance metadata.
    env = {**os.environ, "LAB_C4_ACL_TARGET": str(target), "LAB_C4_ACL_SID": sid}
    script_acl = r"""
$ErrorActionPreference='Stop'
$p=$env:LAB_C4_ACL_TARGET
$a=[System.IO.File]::GetAccessControl($p)
$r=[System.Security.AccessControl.RawSecurityDescriptor]::new($a.GetSecurityDescriptorSddlForm([System.Security.AccessControl.AccessControlSections]::Access))
$b=New-Object byte[] $r.DiscretionaryAcl.BinaryLength
$r.DiscretionaryAcl.GetBinaryForm($b,0)
$explicitDeny=@($a.Access | Where-Object {$_.AccessControlType -eq 'Deny' -and !$_.IsInherited -and $_.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value -eq $env:LAB_C4_ACL_SID}).Count
[pscustomobject]@{aceBytes=[Convert]::ToBase64String($b); protected=$a.AreAccessRulesProtected; explicitDeny=$explicitDeny}|ConvertTo-Json -Compress
"""
    def acl_state():
        return json.loads(subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", script_acl],
                                                 env=env, timeout=15).decode())

    def acl(args):
        r = subprocess.run(["icacls", *args], cwd=root, capture_output=True, timeout=15)
        assert r.returncode == 0, "isolated file ACL operation failed"

    original_dacl = acl_state()
    assert original_dacl["explicitDeny"] == 0
    denied_errno = None
    try:
        acl([target.name, "/deny", f"*{sid}:(RD)"])
        try:
            target.read_bytes()
        except PermissionError as e:
            assert e.errno == errno.EACCES, (e.errno, e.winerror)
            denied_errno = {"errno": e.errno, "winerror": e.winerror}
            assert acl_state()["explicitDeny"] == 1
        else:
            raise AssertionError("fixture read was not refused")
        denied = require(inspect("plain.bin"), "execution_failed")
        assert denied["data"]["error"] == "handler_exception", denied
        assert "Permission denied" in denied["data"]["reason"] and target.name in denied["data"]["reason"], denied
        neighbor = require(inspect("reports/daily.bin"), "completed")
        assert neighbor["data"]["sha256"] == digest["reports/daily.bin"]
        assert index() == baseline and set(root.iterdir()) == set(files.values())
    finally:
        acl([target.name, "/remove:d", f"*{sid}"])
        assert original_dacl == acl_state(), "original access ACE bytes/inheritance protection not restored"
    after = require(inspect("plain.bin"), "completed")
    assert first["data"] == after["data"]
    assert index() == baseline and set(root.iterdir()) == set(files.values())
    assert all(path.read_bytes() == before[name] for name, path in files.items())
    all_receipts = [created, first, denied, neighbor, after]
    audit = {r[0]: (r[1], r[2]) for r in query(lab.db, "SELECT message_id,status,data FROM audit")}
    for receipt in all_receipts:
        status, data = audit[receipt["message_id"]]
        assert status == receipt["status"] and json.loads(data) == receipt["data"]
    snap = snapshot(lab.db)
    assert snap["integrity"] == [("ok",)] and snap["live"] == snap["outbox"] == 0
    lab.save(lab.root / "windows-permission-witness.json", {
        "receipts": all_receipts, "direct_denial": denied_errno, "same_access_ace_bytes_and_inheritance_protection": True,
        "index": baseline, "digest": digest, "snapshot": snap})
    return {"direct_denial": denied_errno, "denied_id": denied["message_id"],
            "restored_id": after["message_id"], "same_index_and_bytes": True, "same_access_ace_bytes_and_inheritance_protection": True}
