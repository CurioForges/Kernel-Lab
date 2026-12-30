"""Observe Linux descriptor budget on disposable, private kernel startups."""

import os
import stat
import subprocess
import time
import uuid
from pathlib import Path

CASE = {
    "id": "linux_control_descriptor_budget",
    "title": "Private Linux kernel startup at its descriptor budget",
    "families": ["E09"],
    "scope": "partial family sample",
    "platforms": ["linux"],
    "sources": ["controller/lab.py"],
}


def snapshot(p, kernel):
    proc = Path("/proc") / str(p.pid)
    identity = (proc / "stat").read_text().rsplit(")", 1)[1].split()[19]
    assert (proc / "exe").resolve(strict=True) == kernel
    limits = (proc / "limits").read_text().splitlines()
    soft, hard = next(line for line in limits if line.startswith("Max open files")).split()[3:5]
    fds = sorted(int(x.name) for x in (proc / "fd").iterdir())
    return {"pid": p.pid, "start_ticks": int(identity), "soft": int(soft), "hard": int(hard),
            "fds": fds, "executable": str(kernel)}


def run(lab):
    import resource

    launcher_limits = resource.getrlimit(resource.RLIMIT_NOFILE)
    assert launcher_limits[0] == resource.RLIM_INFINITY or launcher_limits[0] >= 64
    kernel = lab.args.kernel
    rows = []
    for name, cap in [("below", 64), ("at", 18), ("restored_control", 64)]:
        root = lab.root / name
        root.mkdir()
        pipe = "atl-lab-fd-" + uuid.uuid4().hex[:20]
        socket = Path("/tmp") / (pipe + ".sock")
        assert not socket.exists()
        logfile = root / "kernel.log"

        def restrict():
            resource.setrlimit(resource.RLIMIT_NOFILE, (cap, cap))

        def ping_once(timeout):
            args = [str(kernel), "control", "ping", "--pipe", pipe]
            begin = time.monotonic()
            try:
                r = subprocess.run(args, env=lab.env, cwd=root, capture_output=True, text=True,
                                   timeout=timeout)
                data = {"returncode": r.returncode, "stdout": r.stdout, "stderr": r.stderr}
            except subprocess.TimeoutExpired as exc:
                data = {"returncode": None, "stdout": (exc.stdout or b"").decode("utf-8", "replace"),
                        "stderr": (exc.stderr or b"").decode("utf-8", "replace")}
            return {**data, "timeout_s": timeout, "elapsed_s": time.monotonic() - begin}

        with logfile.open("xb") as log:
            p = subprocess.Popen([str(kernel), "--control-pipe", pipe, "--control-token", lab.token,
                                  "--db", str(root / "ledger.db"), "--root", str(root / "objects"),
                                  "--headless"], cwd=root, env=lab.env, stdout=log, stderr=log,
                                 preexec_fn=restrict, start_new_session=True)
        try:
            deadline = time.monotonic() + 7
            proof = []
            if name == "at":
                while time.monotonic() < deadline and p.poll() is None:
                    if (root / "ledger.db").exists() and "os error 24" in logfile.read_text(errors="replace"):
                        current = snapshot(p, kernel)
                        if current["fds"] == list(range(cap)):
                            proof.append(current)
                            break
                    time.sleep(.03)
                assert proof, "no observation of an alive kernel with a full FD table and EMFILE"
                replies = [ping_once(1.5)]
                proof.append(snapshot(p, kernel))
                assert replies[0]["returncode"] != 0
                assert proof[1]["fds"] == list(range(cap))
                assert proof[1]["start_ticks"] == proof[0]["start_ticks"]
            else:
                replies = []
                while time.monotonic() < deadline and p.poll() is None:
                    replies.append(ping_once(.8))
                    if replies[-1]["returncode"] == 0:
                        break
                    time.sleep(.03)
                assert replies and replies[-1]["returncode"] == 0, replies
                assert "pong" in replies[-1]["stdout"].lower()
                proof = [snapshot(p, kernel)]
                assert len(proof[0]["fds"]) < cap
                assert "os error 24" not in logfile.read_text(errors="replace")
            assert all(s["soft"] == s["hard"] == cap for s in proof)
            assert p.poll() is None
            record = {"phase": name, "snapshots": proof, "ping": replies, "alive_before_cleanup": True}
            lab.save(root / "observation.json", record)
            rows.append(record)
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(3)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(3)
            if socket.exists() and stat.S_ISSOCK(socket.lstat().st_mode):
                socket.unlink()

    assert resource.getrlimit(resource.RLIMIT_NOFILE) == launcher_limits
    return {"positions": ["below", "at"], "platform_scope": "native Linux startup only",
            "second_normal_start": True,
            "at_limit_fds": len(rows[1]["snapshots"][0]["fds"])}

