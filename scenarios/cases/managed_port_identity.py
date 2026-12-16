"""Four independent real loopback entry points, cross-checked against SDK topology."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import socket
import struct
import sys

from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "managed_port_identity", "title": "Two domains expose independent managed TCP ports",
    "families": ["K01", "K02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/port_fixture.py", "scenarios/common.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/port_fixture.py"
    names = ("primary", "secondary")
    roles = ("servicea", "serviceb")

    def attach(role, ports=()):
        spec = lab.root / (role + ".json")
        config = {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                  "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
        if ports:
            config["ports"] = [{"name": name, "listen": f"127.0.0.1:{port}"}
                               for name, port in zip(names, ports, strict=True)]
        lab.save(spec, config)
        code, reply = lab.ctl("attach", "--spec", str(spec))
        assert code == 0, reply
        lab.names.add(role)

    attach("inspector")
    wait_for(lambda: lab.ctl("handlers", "--target", "inspector.topology", "--json")[1]
             .get("data", {}).get("count"), "topology reader")

    def topology(role):
        row = require(lab.call("inspector.topology", "Topology", {"domain": role}), "completed")["data"]
        if row["status"] == "Faulted":
            raise RuntimeError(f"{role} did not enter its startup hook")
        if row["status"] != "Active":
            return None
        assert row["domain_id"] == role
        return row["process"]

    def published_topology(role):
        process = topology(role)
        return process if process and process["active_managed_ports"] else None

    def port(address):
        host, sep, value = address.partition(":")
        assert host == "127.0.0.1" and sep and 0 < int(value) <= 65535
        return int(value)

    internal, public = {}, {}
    with ExitStack() as stack:
        reservations = [stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) for _ in range(4)]
        for sock in reservations:
            sock.bind(("127.0.0.1", 0))
        for index, role in enumerate(roles):
            slots = reservations[2 * index : 2 * index + 2]
            endpoints = [sock.getsockname()[1] for sock in slots]
            for sock in slots:
                sock.close()
            attach(role, endpoints)
            process = wait_for(lambda: published_topology(role), role + " active managed endpoints")
            rows = process["active_managed_ports"]
            assert len(rows) == 2 and {r["name"] for r in rows} == set(names)
            configured = dict(zip(names, endpoints, strict=True))
            declared = process["ports"]
            assert len(declared) == len(configured)
            expected = {k: f"127.0.0.1:{p}" for k, p in configured.items()}
            assert {binding["name"]: binding["listen"] for binding in declared} == expected
            assert {binding["name"]: binding["service_listen"] for binding in rows} == expected
            assert not {binding["internal_bind"] for binding in rows} & set(expected.values())
            for r in rows:
                key = (role, r["name"])
                assert port(r["service_listen"]) == configured[r["name"]]
                public[key] = port(r["service_listen"])
                internal[key] = port(r["internal_bind"])
    assert len(set(public.values()) | set(internal.values())) == 8

    def probe(key, endpoint, item):
        # Vary payload per connection and include bytes that are not text.
        payload = (f"{key[0]}|{key[1]}|{endpoint}|{item}:".encode("ascii") + bytes(range(256))) * 4
        bind = public[key] if endpoint == "service" else internal[key]
        with socket.create_connection(("127.0.0.1", bind), timeout=5) as sock:
            assert sock.getpeername() == ("127.0.0.1", bind)
            sock.sendall(struct.pack("!H", len(payload)) + payload)
            with sock.makefile("rb") as incoming:
                length = struct.unpack("!H", incoming.read(2))[0]
                header = json.loads(incoming.read(length))
                body = incoming.read(len(payload) + 1)
        assert header == {"domain": key[0], "binding": key[1], "host": "127.0.0.1", "port": internal[key]}
        assert body == payload
        return len(body)

    with ThreadPoolExecutor(max_workers=8) as pool:
        calls = [pool.submit(probe, key, endpoint, index) for key in public
                 for endpoint in ("service", "internal") for index in range(4)]
        total = sum(work.result() for work in calls)
    return {"domains": len(roles), "bindings_per_domain": len(names),
            "actual_public_tcp_connections": 16, "actual_loopback_backend_connections": 16,
            "unique_endpoints": 8, "verified_payload_bytes": total,
            "declared_and_active_service_addresses_match_spec": True,
            "backend_addresses_are_distinct_diagnostic_fields": True}
