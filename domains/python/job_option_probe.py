"""Ordinary SDK fixture with bounded-lived children for native reaping tests."""
import asyncio
import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path
from ctypes import wintypes

from atelier_sdk import AtelierDomain

role, root_arg, owner, *extra = sys.argv[1:]
child_count = int(extra[0]) if extra else 1
root = Path(root_arg)
domain = AtelierDomain(role)
contract = {"purpose": "Describe the owned lab process tree", "version": 1, "messages": [
    {"message_type": "Probe", "params_schema": {"const": {}}, "data_schema": {"const": {}},
     "result_schema": {"type": "object"}, "example": {"params": {}, "data": {}, "result": {}}}
]}
tree = {}


def immediate_job_contains_owner():
    # Query only the calling process's immediate Job, without exposing other PIDs.
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    query = api.QueryInformationJobObject
    query.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p)
    query.restype = wintypes.BOOL

    class Membership(ctypes.Structure):
        _fields_ = [("assigned", wintypes.DWORD), ("count", wintypes.DWORD),
                    ("ids", ctypes.c_size_t * 4096)]

    members = Membership()
    if not query(None, 3, ctypes.byref(members), ctypes.sizeof(members), None):
        return {"query_error": ctypes.get_last_error()}
    if not 0 < members.count <= len(members.ids) or members.assigned != members.count:
        return {"query_error": "incomplete membership snapshot"}
    ids = set(members.ids[:members.count])
    ownership = {"owns_self": os.getpid() in ids, "owns_child": tree["child"] in ids,
                 "contains_kernel": int(owner) in ids}
    if child_count > 1:
        ownership["owns_siblings"] = [pid in ids for pid in tree["siblings"]]
    return ownership


@domain.handler("probe", contract)
async def probe(msg):
    return {"tree": tree, "job": immediate_job_contains_owner() if sys.platform == "win32" else None}


async def start():
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    children = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(45)"], **flags)
                for _ in range(child_count)]
    tree.update(parent=os.getpid(), child=children[0].pid)
    if child_count > 1:
        tree["siblings"] = [child.pid for child in children[1:]]
    tmp = root / (role + ".tmp")
    tmp.write_text(json.dumps(tree), encoding="utf-8")
    tmp.replace(root / (role + "-tree.json"))


asyncio.run(domain.run_async(on_start=start))
