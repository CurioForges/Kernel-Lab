"""Two ordinary managed-port services share names but not physical bindings."""
from contextlib import ExitStack
import json
from pathlib import Path
import socket
import struct
import sys

from oracles.ledger import query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "instance_managed_port_isolation",
    "title": "Simultaneous instances with identical managed-port names",
    "families": ["A10"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_port_fixture.py",
                "scenarios/common.py", "oracles/ledger.py",
                "scenarios/cases/delivery_policy_trajectories.py"],
}


def run(lab):
    script = Path(__file__).resolve().parents[2] / "domains/python/rolling_port_fixture.py"
    role = "rollingservice"
    names = ("primary", "secondary")
    other = type(lab)(lab.args, lab.root / "second-instance", lab.sdk)
    observations = []

    def attach(instance, who, generation, ports=()):
        spec = instance.root / (who + ".json")
        instance.save(spec, {"domain_id": who, "command": sys.executable,
                             "working_dir": str(instance.root), "args": [str(script), who, generation],
                             "env": {"PYTHONPATH": str(instance.sdk)}, "auto_restart": False,
                             "ports": list(ports)})
        rc, receipt = instance.ctl("attach", "--spec", str(spec))
        assert rc == 0 and receipt["ok"], receipt
        instance.names.add(who)
        handler = "topology" if who == "inspector" else "health"
        wait_for(lambda: instance.ctl("handlers", "--target", who + "." + handler, "--json")[1]
                 .get("data", {}).get("count") == 1, who + " handler")

    def topology(instance, ports):
        reply = require(instance.call("inspector.topology", "Topology", {"domain": role}), "completed")
        row = reply["data"]
        if row["status"] != "Active":
            return None
        found = {p["name"]: p for p in row["process"]["active_managed_ports"]}
        if set(found) != set(names):
            return None
        assert row["domain_id"] == role
        for name, f in found.items():
            assert f["service_listen"] == f"127.0.0.1:{ports[name]}"
            assert f["internal_bind"].startswith("127.0.0.1:")
        assert query(instance.db, "SELECT target,status FROM audit WHERE message_id=?", (reply["message_id"],)) == [
            ("inspector.topology", "completed")]
        return {"message_id": reply["message_id"], "domain": row, "mappings": found}

    def probe(label, instance, portmap, topo, phase):
        for n in names:
            payload = f"lab-{label}-{n}-{phase}".encode("ascii")
            with socket.create_connection(("127.0.0.1", portmap[n]), timeout=3) as sock:
                assert sock.getpeername() == ("127.0.0.1", portmap[n])
                sock.sendall(struct.pack("!H", len(payload)) + payload)
                with sock.makefile("rb") as stream:
                    size = struct.unpack("!H", stream.read(2))[0]
                    header = json.loads(stream.read(size))
                    got = stream.read(len(payload))
            assert got == payload
            assert header["generation"] == label and header["binding"] == n
            assert f'{header["host"]}:{header["port"]}' == topo["mappings"][n]["internal_bind"]
            observations.append({"instance": label, "phase": phase, "binding": n,
                                 "public_port": portmap[n], "header": header,
                                 "sent": payload.hex(), "received": got.hex()})
        health = require(instance.call(role + ".health", "Health", {}), "completed")
        assert health["data"] == {"domain": role}
        assert query(instance.db, "SELECT target,status FROM audit WHERE message_id=?", (health["message_id"],)) == [
            (role + ".health", "completed")]
        return health

    try:
        other.start()
        assert lab.p.pid != other.p.pid and lab.pipe != other.pipe
        with ExitStack() as stack:
            slots = [stack.enter_context(socket.socket()) for _ in range(4)]
            for s in slots:
                s.bind(("127.0.0.1", 0))
            maps = [{n: s.getsockname()[1] for n, s in zip(names, slots[i:i+2])} for i in (0, 2)]
            for i, (instance, label) in enumerate(((lab, "first"), (other, "second"))):
                attach(instance, "inspector", label)
                for s in slots[2*i:2*i+2]:
                    s.close()
                attach(instance, role, label, [{"name": n, "listen": f"127.0.0.1:{maps[i][n]}"} for n in names])
            top = [wait_for(lambda i=i, inst=inst: topology(inst, maps[i]), "managed port ready")
                   for i, inst in enumerate((lab, other))]
            assert len({p["internal_bind"] for t in top for p in t["mappings"].values()}) == 4
            assert top[0]["domain"]["process"]["pid"] != top[1]["domain"]["process"]["pid"]
            controls = [probe("first", lab, maps[0], top[0], "both"),
                        probe("second", other, maps[1], top[1], "both")]
            other.close()
            retained = topology(lab, maps[0])
            assert retained["domain"] == top[0]["domain"]
            controls.append(probe("first", lab, maps[0], retained, "after_second_exit"))
        lab.save(lab.root / "managed-port-isolation.json", {"topologies": top, "retained": retained,
                 "probes": observations, "controls": controls})
        return {"observed_public_ports": 4, "successful_socket_roundtrips": 6,
                "same_domain_and_binding_names": True, "first_survives_second_exit": True}
    finally:
        other.close()
