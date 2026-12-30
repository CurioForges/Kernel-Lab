"""Published TCP topology remains descriptive when a lab response is held."""
from contextlib import ExitStack
import json
from pathlib import Path
import socket
import struct
import sys

from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "managed_port_topology_not_health",
    "title": "Distinguish configured TCP target from application responsiveness",
    "families": ["K05"],
    "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_port_fixture.py", "scenarios/common.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab, *, relay_recovery=None):
    script = Path(__file__).resolve().parents[2] / "domains/python/rolling_port_fixture.py"
    names = ("primary", "secondary")
    host = "127.0.0.1"

    def attach(role, generation, ports=()):
        spec = lab.root / (role + ".json")
        lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), role, generation], "env": {"PYTHONPATH": str(lab.sdk)},
                        "ports": list(ports), "auto_restart": False})
        rc, reply = lab.ctl("attach", "--spec", str(spec))
        assert rc == 0, reply
        lab.names.add(role)

    attach("inspector", "observer")
    wait_for(lambda: lab.ctl("handlers", "--target", "inspector.topology", "--json")[1]
             .get("data", {}).get("count"), "independent topology reader")
    with ExitStack() as stack:
        public = {}
        for name in names:
            sock = stack.enter_context(socket.socket())
            sock.bind((host, 0))
            public[name] = sock.getsockname()[1]

    attach("worker0", "gated", [{"name": k, "listen": f"{host}:{v}"} for k, v in public.items()])

    def topology():
        row = require(lab.call("inspector.topology", "Topology", {"domain": "worker0"}), "completed")["data"]
        process = row["process"]
        ports = process["active_managed_ports"]
        if row["status"] != "Active" or not ports:
            return None
        assert len(ports) == 2 and {item["name"] for item in ports} == set(names)
        internal = {}
        for item in ports:
            name = item["name"]
            assert item["service_listen"] == f"{host}:{public[name]}"
            address, number = item["internal_bind"].split(":")
            assert address == host
            internal[name] = int(number)
        assert len(set(internal.values()) | set(public.values())) == 4
        assert type(process["pid"]) is int and process["pid"] > 0
        return process["pid"], row["instance_id"], internal

    original = wait_for(topology, "managed topology published")

    def send(sock, body):
        sock.sendall(struct.pack("!H", len(body)) + body)

    def receive(sock, name, body):
        with sock.makefile("rb") as incoming:
            prefix = incoming.read(2)
            if not prefix:
                raise EOFError("TCP relay closed before returning an application header")
            assert len(prefix) == 2, prefix
            size = struct.unpack("!H", prefix)[0]
            header = json.loads(incoming.read(size))
            assert incoming.read(len(body)) == body
        assert len(header.pop("connection")) == 32
        assert header == {"binding": name, "host": host, "port": original[2][name], "generation": "gated"}

    def positive(name, phase):
        body = phase.encode() + bytes(range(256))
        with socket.create_connection((host, public[name]), timeout=3) as sock:
            assert sock.getpeername() == (host, public[name])
            send(sock, body)
            receive(sock, name, body)

    for name in names:
        positive(name, "healthy")
    if relay_recovery is not None:
        return relay_recovery(lab, host, public, topology, original, send, receive, positive)
    held = b"lab-hold-single-response"
    gate = lab.root / "release-tcp-response"
    with socket.create_connection((host, public["primary"]), timeout=3) as sock:
        assert sock.getpeername() == (host, public["primary"])
        try:
            send(sock, held)
            wait_for((lab.root / "held-tcp-request").exists, "fixture received exact held request", seconds=3)
            assert topology() == original
            positive("secondary", "peer_while_held")
            sock.settimeout(.25)
            try:
                got = sock.recv(1)
            except TimeoutError:
                pass
            else:
                raise AssertionError(f"held listener unexpectedly replied or disconnected: {got!r}")
            assert not gate.exists() and topology() == original
            gate.touch(exist_ok=False)
            sock.settimeout(3)
            receive(sock, "primary", held)
        finally:
            gate.touch(exist_ok=True)
    assert topology() == original
    positive("primary", "after_release")
    return {"actual_topology_views_healthy_held_released": True, "same_backend_pid_instance_and_mapping": True,
            "held_request_reached_application": True, "held_response_timeout_ms": 250,
            "other_binding_answered_while_held": True, "held_socket_returned_exact_bytes_after_gate": True,
            "fresh_healthy_probe_after_release": True}
