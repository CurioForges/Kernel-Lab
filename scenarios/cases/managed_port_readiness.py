"""An initially attached managed port must not forward before application Ready."""
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys

from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "managed_port_readiness", "title": "Managed ports activate only after application Ready",
    "families": ["K01"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/port_fixture.py", "scenarios/common.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/port_fixture.py"
    role = "readyservice"
    def spec(domain, extra=(), ports=()):
        path = lab.root / (domain + ".json")
        lab.save(path, {"domain_id": domain, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), domain, *extra], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False, "ports": list(ports)})
        return str(path)

    assert lab.ctl("attach", "--spec", spec("inspector"))[0] == 0
    lab.names.add("inspector")
    wait_for(lambda: lab.ctl("handlers", "--target", "inspector.topology", "--json")[1]
             .get("data", {}).get("count"), "topology reader")
    names = ("primary", "secondary")
    with socket.socket() as a, socket.socket() as b:
        for sock in (a, b):
            sock.bind(("127.0.0.1", 0))
        public = {name: sock.getsockname()[1] for name, sock in zip(names, (a,b), strict=True)}
    conf = spec(role, ["hold-ready"], [{"name": k, "listen": f"127.0.0.1:{v}"} for k,v in public.items()])

    def topology():
        row = require(lab.call("inspector.topology", "Topology", {"domain": role}), "completed")["data"]
        assert row["domain_id"] == role
        return row

    def frame(payload):
        return struct.pack("!H", len(payload)) + payload

    def assert_route(port, name, payload):
        with socket.create_connection(("127.0.0.1", port), timeout=2) as sock:
            sock.sendall(frame(payload))
            with sock.makefile("rb") as incoming:
                size = struct.unpack("!H", incoming.read(2))[0]
                header = json.loads(incoming.read(size))
                assert incoming.read(len(payload) + 1) == payload
        assert header == {"domain": role, "binding": name, "host": "127.0.0.1", "port": internal[name]}

    proc = subprocess.Popen([str(lab.args.kernel), "control", "attach", "--spec", conf, "--pipe", lab.pipe],
                            cwd=lab.root, env=lab.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    lab.names.add(role)
    try:
        marker = lab.root / "backend-bound.json"
        wait_for(marker.exists, "backend bound but Ready held", seconds=4)
        internal = {name: row["port"] for name, row in json.loads(marker.read_bytes()).items()}
        assert set(internal) == set(names) and len(set(internal.values()) | set(public.values())) == 4
        held = topology()
        # Registered IPC handlers can be Active before managed TCP becomes ready.
        assert held["process"]["active_managed_ports"] == []
        negative = {}
        for name in names:
            assert_route(internal[name], name, b"backend-already-answering")
            try:
                with socket.create_connection(("127.0.0.1", public[name]), timeout=.5) as sock:
                    sock.sendall(frame(b"must-not-reach-backend"))
                    assert sock.recv(1) == b""
                    negative[name] = "eof"
            except (ConnectionRefusedError, ConnectionResetError, ConnectionAbortedError, BrokenPipeError) as exc:
                negative[name] = type(exc).__name__
        assert topology()["process"]["active_managed_ports"] == [] and not (lab.root / "release-ready").exists()
        (lab.root / "release-ready").touch(exist_ok=False)
        out, error = proc.communicate(timeout=6)
        assert proc.returncode == 0, (out,error)
        expected = {k:(f"127.0.0.1:{public[k]}",f"127.0.0.1:{internal[k]}") for k in names}
        def activated():
            row = topology()
            assert row["instance_id"] == held["instance_id"]
            ports = {p["name"]:(p["service_listen"],p["internal_bind"]) for p in
                     row["process"]["active_managed_ports"]}
            assert all(expected.get(name) == addresses for name, addresses in ports.items()), ports
            if row["status"] == "Active" and ports == expected:
                return row

        active = wait_for(activated, "both relay targets published after Ready", seconds=4)
        for name in names:
            assert_route(public[name], name, b"new-connection-after-ready-" + name.encode("ascii"))
        return {"blocked_before_ready": negative, "historical_topology": [held["status"], active["status"]],
                "internal_positive_controls": 2, "new_public_positive_controls": 2, "same_instance": True}
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=5)
