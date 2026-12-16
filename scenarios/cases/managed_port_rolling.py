"""Rolling publication routes new TCP sockets without migrating existing streams."""
from contextlib import ExitStack
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import time

from scenarios.cases.delivery_policy_trajectories import wait_for
from scenarios.common import require

CASE = {
    "id": "managed_port_rolling", "title": "Managed TCP connections preserve backend identity through update",
    "families": ["K03"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_port_fixture.py", "scenarios/common.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab, verify_drain=None, *, exit_before_ready=False):
    script = Path(__file__).resolve().parents[2] / "domains/python/rolling_port_fixture.py"
    role = "rollingservice"
    names = ("primary", "secondary")

    def spec(domain, generation, ports=()):
        path = lab.root / f"{domain}-{generation}.json"
        lab.save(path, {"domain_id": domain, "command": sys.executable, "working_dir": str(lab.root),
                        "args": [str(script), domain, generation], "env": {"PYTHONPATH": str(lab.sdk)},
                        "auto_restart": False, "ports": list(ports)})
        return str(path)

    assert lab.ctl("attach", "--spec", spec("inspector", "observer"))[0] == 0
    lab.names.add("inspector")
    wait_for(lambda: lab.ctl("handlers", "--target", "inspector.topology", "--json")[1]
             .get("data", {}).get("count"), "independent topology reader")
    with socket.socket() as a, socket.socket() as b:
        for sock in (a, b):
            sock.bind(("127.0.0.1", 0))
        public = {name: sock.getsockname()[1] for name, sock in zip(names, (a, b), strict=True)}
    ports = [{"name": k, "listen": f"127.0.0.1:{v}"} for k, v in public.items()]
    assert lab.ctl("attach", "--spec", spec(role, "old", ports))[0] == 0
    lab.names.add(role)

    old_identity = None

    def topology():
        nonlocal old_identity
        row = require(lab.call("inspector.topology", "Topology", {"domain": role}), "completed")["data"]
        assert row["domain_id"] == role
        if exit_before_ready and row["process"]["active_managed_ports"]:
            identity = (row["instance_id"], row["process"]["pid"])
            assert row["status"] == "Active" and all(isinstance(n, int) and n > 0 for n in identity)
            if old_identity is None:
                old_identity = identity
            assert identity == old_identity, (identity, old_identity)
        mappings = {}
        for p in row["process"]["active_managed_ports"]:
            name = p["name"]
            assert p["service_listen"] == f"127.0.0.1:{public[name]}"
            host, port = p["internal_bind"].split(":")
            assert host == "127.0.0.1" and name not in mappings
            mappings[name] = int(port)
        return mappings

    def old_ready():
        row = topology()
        return row if set(row) == set(names) else None

    old = wait_for(old_ready, "initial active topology")
    fresh_ids = set()
    phases = {}

    def connect(stack, port):
        sock = stack.enter_context(socket.create_connection(("127.0.0.1", port), timeout=3))
        assert sock.getpeername() == ("127.0.0.1", port)
        return sock, stack.enter_context(sock.makefile("rb"))

    def probe(stream, name, generation, internal, phase):
        sock, incoming = stream
        payload = f"{phase}/{name}/{generation}:".encode("ascii") + bytes(range(256))
        sock.sendall(struct.pack("!H", len(payload)) + payload)
        size = struct.unpack("!H", incoming.read(2))[0]
        header = json.loads(incoming.read(size))
        assert incoming.read(len(payload)) == payload
        conn = header.pop("connection")
        assert len(conn) == 32 and header == {"binding": name, "host": "127.0.0.1",
                                              "port": internal[name], "generation": generation}, header
        return conn

    def fresh(port, name, generation, internal, phase):
        with ExitStack() as stack:
            token = probe(connect(stack, port), name, generation, internal, phase)
        assert token not in fresh_ids
        fresh_ids.add(token)
        return token

    with ExitStack() as stack:
        existing = {k: connect(stack, public[k]) for k in names}
        original = {k: probe(existing[k], k, "old", old, "held/before") for k in names}
        assert len(set(original.values())) == len(names)
        fresh_ids.update(original.values())

        def public_checks(phase, generation, internal):
            for k in names:
                fresh(public[k], k, generation, internal, f"fresh/{phase}")
                assert probe(existing[k], k, "old", old, f"held/{phase}") == original[k]
            phases[phase] = {"fresh": generation, "preexisting": "old", "ports": len(names)}

        public_checks("before", "old", old)
        new_spec = spec(role, "new", ports)
        proc = subprocess.Popen([str(lab.args.kernel), "control", "update", role, "--spec", new_spec,
                                 "--pipe", lab.pipe], cwd=lab.root, env=lab.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            marker = lab.root / "backend-bound.json"
            wait_for(marker.exists, "replacement backend bound but Ready held", seconds=4)
            new = {k: p["port"] for k, p in json.loads(marker.read_bytes()).items()}
            assert set(new) == set(names)
            assert len(set(old.values()) | set(new.values()) | set(public.values())) == 6
            for k in names:
                fresh(new[k], k, "new", new, "candidate-loopback")
            assert topology() == old
            public_checks("during", "old", old)
            gate = lab.root / "release-ready"
            assert not gate.exists() and topology() == old
            if exit_before_ready:
                (lab.root / "exit-before-ready").touch(exist_ok=False)
                out, err = proc.communicate(timeout=6)
                assert proc.returncode != 0 and b"candidate exited or failed application readiness" in out + err, (out, err)
                assert not gate.exists() and topology() == old
                public_checks("after_rejected_update", "old", old)
                def listener_refused(port):
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=2.5):
                            return False
                    except ConnectionRefusedError:
                        return True
                    except TimeoutError:
                        # A short timeout does not independently prove listener cleanup.
                        return False

                for k in names:
                    wait_for(lambda: listener_refused(new[k]), "candidate listener refusal", seconds=6)
                return {"phases": phases, "candidate_loopback_controls": 2, "candidate_listeners_closed": 2,
                        "old_instance_and_pid_unchanged": True, "original_socket_ids_preserved": True,
                        "candidate_ready_gate_never_released": True}
            released_at = time.monotonic()
            gate.touch(exist_ok=False)
            out, err = proc.communicate(timeout=6)
            returned_at = time.monotonic()
            assert proc.returncode == 0, (out, err)
            wait_for(lambda: topology() == new, "actual replacement topology", seconds=4)
            public_checks("after_update", "new", new)
            if verify_drain is not None:
                def fresh_after_close():
                    assert topology() == new
                    for k in names:
                        fresh(public[k], k, "new", new, "after_retirement")
                phases["drain"] = verify_drain(released_at, returned_at, existing, names,
                                               lambda: public_checks("near_budget", "new", new),
                                               fresh_after_close)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)
    return {"phases": phases, "candidate_loopback_controls": 2, "preexisting_sockets": 2,
            "fresh_public_sockets": 6, "exact_echo_and_backend_socket_identity": True}
