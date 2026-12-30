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


def run(lab, *, verify_attach_rejections=False, verify_public_conflict=False, verify_static_rejection=False):
    script = Path(__file__).resolve().parents[2] / "domains/python/port_fixture.py"
    names = ("primary", "secondary")
    roles = ("servicea", "serviceb")

    def configuration(role, ports=()):
        config = {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                  "args": [str(script), role], "env": {"PYTHONPATH": str(lab.sdk)}, "auto_restart": False}
        if ports:
            config["ports"] = [{"name": name, "listen": f"127.0.0.1:{port}"}
                               for name, port in zip(names, ports, strict=True)]
        return config

    def attach(role, ports=()):
        spec = lab.root / (role + ".json")
        lab.save(spec, configuration(role, ports))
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
    rejections = {}
    conflict = None
    static_rejection = None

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

    with ExitStack() as stack:
        reservations = [stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) for _ in range(4)]
        for sock in reservations:
            sock.bind(("127.0.0.1", 0))
        for index, role in enumerate(roles):
            slots = reservations[2 * index : 2 * index + 2]
            endpoints = [sock.getsockname()[1] for sock in slots]
            for sock in slots:
                sock.close()
            if (verify_attach_rejections or verify_static_rejection) and index == 1:
                owner = roles[0]
                original = published_topology(owner)
                assert type(original["pid"]) is int and original["pid"] > 0
                for name in names:
                    probe((owner, name), "service", "before")
                from scenarios.cases.candidate_startup_rejections import has_running_pid
                def observer(label):
                    assert has_running_pid(original["pid"])
                    rc, discover = lab.ctl("handlers", "--target", owner + ".health", "--json")
                    assert rc == 0 and discover["data"]["count"] == 1, discover
                    instance = discover["data"]["handlers"][0]["instance_id"]
                    assert instance > 0
                    rc, hidden = lab.ctl("handlers", "--target", role + ".health", "--json")
                    assert rc == 0 and hidden["data"]["count"] == 0, hidden
                    for endpoint in endpoints:
                        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_socket:
                            if sys.platform == "win32":
                                probe_socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                            probe_socket.bind(("127.0.0.1", endpoint))
                            probe_socket.listen(1)
                    receipt = require(lab.call(owner + ".health", "Health", {}), "completed")
                    assert receipt["data"] == {"domain": owner}, receipt
                    return {"checkpoint": label, "native_pid": original["pid"], "instance_id": instance,
                            "unused_endpoints": sorted(endpoints), "call_id": receipt["message_id"]}

                observations = [observer("before")]
                valid = configuration(role, endpoints)
                if verify_static_rejection:
                    root = lab.root / "static-candidate-objects"
                    db = lab.root / "static-candidate.db"
                    marker = lab.root / "static-candidate-entered"
                    first, second = valid["ports"]
                    rejected = {**valid, "ports": [first, {**second, "name": first["name"]}],
                                "env": {**valid["env"], "LAB_PORT_FIXTURE_MARKER": str(marker)}}
                    boot = lab.root / "static-invalid-boot.json"
                    lab.save(boot, {"db_path": str(db), "project_root": str(root), "domains": [rejected]})
                    assert not any(p.exists() for p in (marker, db, root))
                    rc, reply = lab.cli("--config", str(boot), "--headless", timeout=12)
                    output = reply.get("stdout", "") + reply.get("stderr", "")
                    reason = "port bindings require unique nonempty names and nonzero public ports"
                    assert rc != 0 and "ConfigValidationFailed" in output and reason in output, reply
                    assert not any(p.exists() for p in (marker, db, root))
                    assert published_topology(owner) == original
                    for name in names:
                        probe((owner, name), "service", "static_rejected")
                    observed = observer("after")
                    assert observed["instance_id"] == observations[0]["instance_id"]
                    observations.append(observed)
                    lab.save(lab.root / "static-endpoint-observations.json", observations)
                    static_rejection = {"return_code": rc, "reason": reason, "candidate_marker_absent": True,
                                        "isolated_db_and_root_absent": True, "old_public_tcp_round_trips": 2}
                if verify_attach_rejections:
                    a, b = valid["ports"]
                    validation_reason = "port bindings require unique nonempty names and nonzero public ports"
                    for label, ports, reason in (
                        ("duplicate_name", [a, {**b, "name": a["name"]}], validation_reason),
                        ("illegal_port", [a, {**b, "listen": "127.0.0.1:0"}], validation_reason),
                        ("illegal_address", [a, {**b, "listen": "127.0.0.999:12345"}],
                         "does not match DomainProcessSpec"),
                    ):
                        path = lab.root / (label + ".json")
                        lab.save(path, {**valid, "ports": ports})
                        rc, reply = lab.ctl("attach", "--spec", str(path))
                        assert rc != 0 and reply.get("error") == "invalid_spec", (label, reply)
                        assert reason in reply["message"], (label, reply)
                        rc, state = lab.ctl("list")
                        assert rc == 0 and role not in {row["domain_id"] for row in state["data"]["domains"]}
                        assert published_topology(owner) == original
                        for name in names:
                            probe((owner, name), "service", label)
                        probe_result = observer(label)
                        assert probe_result["instance_id"] == observations[0]["instance_id"]
                        observations.append(probe_result)
                        lab.save(lab.root / "attach-endpoint-observations.json", observations)
                        rejections[label] = {"verdict": reply["error"], "cause": reason,
                                             "challenger_absent": True, "original_process_preserved": True,
                                             "original_public_tcp_bytes_verified": 2}
            if verify_public_conflict and index == 1:
                owner = roles[0]
                original = published_topology(owner)
                assert type(original["pid"]) is int and original["pid"] > 0
                for name in names:
                    probe((owner, name), "service", "before_conflict")
                candidate = configuration(role, endpoints)
                candidate["ports"][0]["listen"] = f"127.0.0.1:{public[(owner, names[0])]}"
                path = lab.root / "public-address-conflict.json"
                lab.save(path, candidate)
                log = lab.root / "kernel.log"
                offset = log.stat().st_size
                rc, reply = lab.ctl("attach", "--spec", str(path))
                assert rc != 0 and reply.get("error") == "spawn_failed", reply
                assert f"failed to spawn process for domain '{role}'" in reply["message"], reply
                # The control error is generic. Require OS evidence in the isolated run's
                # new log bytes, not merely an attach failure or an elapsed timeout.
                code = 10048 if sys.platform == "win32" else 98
                def bind_refusal():
                    with log.open("rb") as stream:
                        stream.seek(offset)
                        return f"code: {code},".encode() in stream.read()
                wait_for(bind_refusal, "OS address already in use")
                rc, state = lab.ctl("list")
                assert rc == 0, state
                challenger = [row for row in state["data"]["domains"] if row["domain_id"] == role]
                assert len(challenger) <= 1, challenger
                if challenger:
                    assert challenger[0]["status"] == "faulted" and challenger[0]["pid"] is None, challenger
                assert published_topology(owner) == original
                for name in names:
                    probe((owner, name), "service", "after_conflict")
                conflict = {"verdict": "spawn_failed", "os_address_in_use": code,
                            "challenger_status": challenger[0]["status"] if challenger else "absent",
                            "challenger_running": False, "original_process_preserved": True,
                            "original_public_tcp_bytes_verified": 2}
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

    with ThreadPoolExecutor(max_workers=8) as pool:
        calls = [pool.submit(probe, key, endpoint, index) for key in public
                 for endpoint in ("service", "internal") for index in range(4)]
        total = sum(work.result() for work in calls)
    result = {"domains": len(roles), "bindings_per_domain": len(names),
            "actual_public_tcp_connections": 16, "actual_loopback_backend_connections": 16,
            "unique_endpoints": 8, "verified_payload_bytes": total,
            "declared_and_active_service_addresses_match_spec": True,
            "backend_addresses_are_distinct_diagnostic_fields": True}
    if verify_attach_rejections:
        result["rejections"] = rejections
        result["same_challenger_corrected_config_positive_control"] = True
    if verify_static_rejection:
        assert static_rejection is not None
        result["static_rejection"] = static_rejection
        result["corrected_domain_started_by_dynamic_attach"] = True
    if verify_public_conflict:
        assert conflict is not None
        result["public_conflict"] = conflict
        result["same_challenger_corrected_config_positive_control"] = True
    return result
