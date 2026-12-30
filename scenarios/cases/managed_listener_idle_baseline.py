"""Idle listener ownership returns to the measured loopback baseline after ordinary cycles."""
import json
from pathlib import Path
from contextlib import ExitStack
import socket
import struct
import sys
from oracles.ledger import query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "managed_listener_idle_baseline", "title": "Managed listeners released after ordinary attach/update/detach rounds",
    "families": ["J14"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/rolling_port_fixture.py", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}

def run(lab):
    script = Path(__file__).resolve().parents[2]/"domains/python/rolling_port_fixture.py"
    host="127.0.0.1"
    names=("primary","secondary")
    role="rollingservice"

    def listener(port=0):
        sock=socket.socket()
        try:
            if sys.platform=="win32":
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            else:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            sock.bind((host,port))
            sock.listen()
            return sock
        except BaseException:
            sock.close()
            raise

    def spec(name,generation,ports=()):
        path=lab.root/f"{name}-{generation}.json"
        lab.save(path,{"domain_id":name,"command":sys.executable,"working_dir":str(lab.root),
                       "args":[str(script),name,generation],"env":{"PYTHONPATH":str(lab.sdk)},
                       "ports":list(ports),"auto_restart":False})
        return str(path)

    def checked(target,kind,data):
        r=require(lab.call(target,kind,data),"completed")
        assert query(lab.db,"SELECT target,status FROM audit WHERE message_id=?",(r["message_id"],))==[(target,"completed")]
        return r

    assert lab.ctl("attach","--spec",spec("inspector","observer"))[0]==0
    lab.names.add("inspector")
    wait_for(lambda:lab.ctl("handlers","--target","inspector.topology","--json")[1].get("data",{}).get("count")==1,"inspector ready")
    with ExitStack() as stack:
        public={name:stack.enter_context(listener()).getsockname()[1] for name in names}
    ports=[{"name":name,"listen":f"{host}:{port}"} for name,port in public.items()]

    def independently_claim(port_set):
        records=[]
        with ExitStack() as stack:
            bound={port:stack.enter_context(listener(port)) for port in sorted(port_set)}
            for port,sock in bound.items():
                sock.settimeout(3)
                with socket.create_connection((host,port),timeout=3) as client:
                    accepted,_=sock.accept()
                    with accepted:
                        accepted.settimeout(3)
                        client.sendall(b"lab")
                        with accepted.makefile("rb") as pipe:
                            assert pipe.read(3)==b"lab"
                        accepted.sendall(b"owned")
                        with client.makefile("rb") as pipe:
                            assert pipe.read(5)==b"owned"
                        client.shutdown(socket.SHUT_WR)
                        assert accepted.recv(1)==b""
                        records.append({"port":port,"sent":"lab","received":"owned"})
        return records

    baseline=independently_claim(set(public.values()))
    rounds=[]
    def topology():
        reply=checked("inspector.topology","Topology",{"domain":role})
        row=reply["data"]
        if row["status"]!="Active":
            return None
        assert row["domain_id"]==role
        mapping={p["name"]:p for p in row["process"]["active_managed_ports"]}
        if set(mapping)!=set(names):
            return None
        assert all(mapping[n]["service_listen"]==f"{host}:{public[n]}" for n in names)
        internal={n:int(mapping[n]["internal_bind"].split(":")[1]) for n in names}
        assert len(set(internal.values())|set(public.values()))==4
        assert all(mapping[n]["internal_bind"]==f"{host}:{internal[n]}" for n in names)
        return {"reply":reply,"internal":internal}

    def probe(generation,topo):
        evidence=[]
        for n in names:
            payload=f"lab-{generation}-{n}".encode("ascii")
            with socket.create_connection((host,public[n]),timeout=3) as client, client.makefile("rb") as stream:
                client.sendall(struct.pack("!H",len(payload))+payload)
                size=struct.unpack("!H",stream.read(2))[0]
                header=json.loads(stream.read(size))
                got=stream.read(len(payload))
                assert got==payload and header["generation"]==generation and header["binding"]==n
                assert header["host"]==host and header["port"]==topo["internal"][n]
                client.shutdown(socket.SHUT_WR)
                assert stream.read(1)==b""
            evidence.append({"public":public[n],"header":header,"payload":got.decode("ascii")})
        return evidence

    for i in range(4):
        old,new=f"round{i}-base",f"round{i}-replacement"
        assert lab.ctl("attach","--spec",spec(role,old,ports))[0]==0
        lab.names.add(role)
        first=wait_for(topology,"first active mapping")
        p1=probe(old,first)
        assert lab.ctl("update",role,"--spec",spec(role,new,ports))[0]==0
        second=wait_for(lambda: (candidate if (candidate:=topology()) and candidate["reply"]["data"]["instance_id"]!=first["reply"]["data"]["instance_id"] else None),"replacement active mapping")
        assert first["reply"]["data"]["instance_id"]!=second["reply"]["data"]["instance_id"]
        p2=probe(new,second)
        health=checked(role+".health","Health",{})
        assert health["data"]=={"domain":role}
        assert lab.ctl("detach",role)[0]==0
        lab.names.remove(role)
        # All measured endpoints, including internal bindings of both generations, must
        # be independently claimable together after this domain's normal detach.
        endpoints=set(public.values())|set(first["internal"].values())|set(second["internal"].values())
        released=independently_claim(endpoints)
        assert lab.ctl("handlers","--target",role+".health","--json")[1]["data"]["count"]==0
        rounds.append({"cycle":i,"old":first,"replacement":second,"socket_probes":p1+p2,
                       "health":health,"released":released})
    lab.save(lab.root/"listener-baseline.json",{"public":public,"baseline":baseline,"rounds":rounds})
    return {"rounds":4,"public_loopback_listeners":2,"active_socket_roundtrips":16,
            "independent_reclaims":sum(len(r["released"]) for r in rounds),"long_run":False}
