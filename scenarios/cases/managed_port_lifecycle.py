"""Isolated TCP listeners distinguish stopping a backend from releasing its ports."""
from contextlib import ExitStack
import errno
import json
from pathlib import Path
import socket
import struct
import sys

from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "managed_port_lifecycle", "title": "Managed TCP listener ownership across domain lifecycle",
    "families": ["K06"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_port_fixture.py",
                "domains/python/lifecycle_action_probe.py", "scenarios/common.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab, *, force_kernel_exit=None):
    fixtures = Path(__file__).resolve().parents[2] / "domains/python"
    names = ("primary", "secondary")
    host = "127.0.0.1"

    def attach(name, script, args=(), ports=()):
        path = lab.root / f"{name}.json"
        lab.save(path, {"domain_id": name, "working_dir": str(lab.root), "command": sys.executable,
                        "args": [str(fixtures / script), *args], "ports": list(ports),
                        "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
        rc, reply = lab.ctl("attach", "--spec", str(path))
        assert rc == 0, reply
        lab.names.add(name)

    def bind(sock, endpoint):
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(endpoint)
        sock.listen()

    def active(role):
        row = require(lab.call("inspector.topology", "Topology", {"domain": role}), "completed")["data"]
        if row["status"] != "Active" or len(row["process"]["active_managed_ports"]) != 2:
            return None
        routes = {}
        for p in row["process"]["active_managed_ports"]:
            key = p["name"]
            assert p["service_listen"] == f"{host}:{public[key]}"
            h, port = p["internal_bind"].split(":")
            assert h == host and key not in routes
            routes[key] = int(port)
        assert set(routes) == set(names)
        assert isinstance(row["process"]["pid"], int) and row["process"]["pid"] > 0
        return row["instance_id"], routes

    def positive(role, instance, routes, phase):
        for key in names:
            payload = f"{role}/{instance}/{key}/{phase}".encode() + bytes(range(256))
            with socket.create_connection((host, public[key]), timeout=3) as sock, sock.makefile("rb") as f:
                sock.sendall(struct.pack("!H", len(payload)) + payload)
                size = struct.unpack("!H", f.read(2))[0]
                header = json.loads(f.read(size))
                assert f.read(len(payload)) == payload
                connection = header.pop("connection")
                assert len(connection) == 32
                assert header == {"binding": key, "host": host, "port": routes[key], "generation": role}
                sock.shutdown(socket.SHUT_WR)
                assert f.read(1) == b""

    def action(op):
        row = require(lab.call("manager.action", "Action", {"domain": "worker0", "op": op}), "completed")["data"]
        assert row["status"] == "completed", row
        return row["result"]

    def verify_independent_ports():
        with ExitStack() as stack:
            for key in names:
                def claim():
                    sock = socket.socket()
                    try:
                        bind(sock, (host, public[key]))
                    except OSError as e:
                        sock.close()
                        if e.errno == errno.EADDRINUSE or getattr(e, "winerror", 0) in {10013, 10048}:
                            return None
                        raise
                    return sock
                independent = stack.enter_context(wait_for(claim, "released port accepts independent bind"))
                with socket.create_connection((host, public[key]), timeout=3) as client:
                    independent.settimeout(3)
                    peer, _ = independent.accept()
                    with peer:
                        client.sendall(b"lab")
                        with peer.makefile("rb") as received:
                            assert received.read(3) == b"lab"
                        peer.sendall(b"owned")
                        with client.makefile("rb") as received:
                            assert received.read(5) == b"owned"
                        client.shutdown(socket.SHUT_WR)
                        assert peer.recv(1) == b""

    attach("manager", "lifecycle_action_probe.py")
    attach("inspector", "rolling_port_fixture.py", ["inspector", "observer"])
    for route in ("inspector.topology", "manager.action"):
        wait_for(lambda: lab.ctl("handlers", "--target", route, "--json")[1]
                 .get("data", {}).get("count"), route)
    with ExitStack() as stack:
        public = {}
        for k in names:
            sock = stack.enter_context(socket.socket())
            bind(sock, (host, 0))
            public[k] = sock.getsockname()[1]
    ports = [{"name": k, "listen": f"{host}:{public[k]}"} for k in names]
    attach("worker0", "rolling_port_fixture.py", ["worker0", "worker0"], ports)
    first, routes = wait_for(lambda: active("worker0"), "initial live worker")
    positive("worker0", first, routes, "initial")
    if force_kernel_exit is not None:
        exit_method = force_kernel_exit(lab, "managed relay port release with live backends")
        verify_independent_ports()
        return {"exit_method": exit_method, "live_public_routes_before_exit": 2,
                "independent_rebind_with_bidirectional_tcp_after_exit": 2, "no_detach_before_exit": True}

    assert action("stop")["was_running"] is True
    stopped = require(lab.call("inspector.topology", "Topology", {"domain": "worker0"}), "completed")["data"]
    assert stopped["process"]["is_stopped"] is True and stopped["process"]["pid"] is None
    assert stopped["process"]["active_managed_ports"] == []
    negative = {}
    for key in names:
        endpoint = (host, public[key])
        with socket.create_connection(endpoint, timeout=3) as sock:
            try:
                sock.sendall(struct.pack("!H", 3) + b"old")
                assert sock.recv(1) == b""
                negative[key] = "eof"
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                negative[key] = "reset"
        with socket.socket() as contender:
            try:
                bind(contender, endpoint)
            except OSError as e:
                assert e.errno in {errno.EADDRINUSE, errno.EACCES} or getattr(e, "winerror", 0) in {10013, 10048}, e
            else:
                raise AssertionError("managed listener released while backend was stopped")

    assert action("restart")["status"] == "restarted"
    second, routes = wait_for(lambda: active("worker0"), "restarted worker published")
    assert first != second
    positive("worker0", second, routes, "restart")

    code, reply = lab.ctl("detach", "worker0")
    assert code == 0, reply
    lab.names.discard("worker0")
    verify_independent_ports()
    attach("freshworker", "rolling_port_fixture.py", ["freshworker", "freshworker"], ports)
    third, routes = wait_for(lambda: active("freshworker"), "new domain published released endpoints")
    positive("freshworker", third, routes, "reattach_new_role")
    return {"stopped_paths_connected_without_business_bytes": negative, "stop_rebind_refusals": 2,
            "restarted_fresh_instance": True, "detach_independent_rebind_and_traffic": 2,
            "new_role_reused_released_ports": 2}
