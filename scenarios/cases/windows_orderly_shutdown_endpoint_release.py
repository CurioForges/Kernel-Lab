"""Verify Windows orderly host shutdown releases the actual managed TCP endpoints."""
from contextlib import ExitStack
import errno
import json
from pathlib import Path
import socket
import struct
import sys
from oracles.ledger import query
from scenarios.common import require
from scenarios.cases.database_owner_orderly_exit import request_exit
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id":"windows_orderly_shutdown_endpoint_release",
    "title":"Windows normal host shutdown releases real managed TCP endpoints",
    "families":["J11"], "scope":"partial family sample", "platforms":["windows"],
    "sources":["controller/lab.py","domains/python/rolling_port_fixture.py","oracles/ledger.py",
               "scenarios/common.py","scenarios/cases/database_owner_orderly_exit.py",
               "scenarios/cases/delivery_policy_trajectories.py"],
}

def run(lab):
    names=("primary","secondary")
    host="127.0.0.1"
    fixture=Path(__file__).resolve().parents[2]/"domains/python/rolling_port_fixture.py"
    def claim(endpoint):
        sock=socket.socket()
        try:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            sock.bind(endpoint)
            sock.listen()
            return sock
        except OSError as e:
            sock.close()
            if e.errno==errno.EADDRINUSE or getattr(e,"winerror",0) in {10013,10048}:return None
            raise
    with ExitStack() as stack:
        ports={}
        for key in names:
            sock=stack.enter_context(claim((host,0)))
            ports[key]=sock.getsockname()[1]
    assert len(set(ports.values()))==2
    def attach(role, generation, bindings=()):
        path=lab.root/(role+".json")
        lab.save(path,{"domain_id":role,"working_dir":str(lab.root),"command":sys.executable,
                       "args":[str(fixture),role,generation],"ports":list(bindings),
                       "auto_restart":False,"env":{"PYTHONPATH":str(lab.sdk)}})
        rc,reply=lab.ctl("attach","--spec",str(path)); assert rc==0,reply
        lab.names.add(role)
    attach("inspector","observer")
    wait_for(lambda:lab.ctl("handlers","--target","inspector.topology","--json")[1]["data"]["count"],"inspector")
    attach("worker0","old",({"name":k,"listen":f"{host}:{ports[k]}"} for k in names))
    wait_for(lambda:lab.ctl("handlers","--target","worker0.health","--json")[1]["data"]["count"],"worker")
    topology=require(lab.call("inspector.topology","Topology",{"domain":"worker0"}),"completed")
    obj=topology["data"]; assert obj["status"]=="Active"
    binds={p["name"]:p for p in obj["process"]["active_managed_ports"]};assert set(binds)==set(names)
    before=[]
    for key in names:
        p=binds[key]; assert p["service_listen"]==f"{host}:{ports[key]}"
        payload=f"before-{key}".encode()
        with socket.create_connection((host,ports[key]),timeout=3) as sock,sock.makefile("rb") as f:
            sock.sendall(struct.pack("!H",len(payload))+payload)
            length=struct.unpack("!H",f.read(2))[0];header=json.loads(f.read(length));got=f.read(len(payload))
            assert got==payload and header["binding"]==key and header["generation"]=="old"
            assert p["internal_bind"]==f'{header["host"]}:{header["port"]}'
            before.append({"key":key,"public":ports[key],"header":header,"sent":payload.hex(),"received":got.hex()})
            sock.shutdown(socket.SHUT_WR);assert f.read(1)==b""
    owner=lab.p
    assert owner.poll() is None
    method=request_exit(lab,owner); assert owner.wait(timeout=15)==0
    after=[]
    with ExitStack() as stack:
        for key in names:
            listener=stack.enter_context(wait_for(lambda:claim((host,ports[key])),"independent public port reclamation"))
            listener.settimeout(3)
            sent=f"new-{key}".encode();ack=f"ack-{key}".encode()
            with socket.create_connection((host,ports[key]),timeout=3) as client:
                peer,_=listener.accept()
                with peer:
                    client.sendall(sent)
                    with peer.makefile('rb') as inp: received=inp.read(len(sent))
                    assert received==sent
                    peer.sendall(ack)
                    with client.makefile('rb') as inp: returned=inp.read(len(ack))
                    assert returned==ack
                    after.append({"key":key,"endpoint":list(listener.getsockname()),"sent":sent.hex(),"received":received.hex(),"ack":ack.hex(),"returned":returned.hex()})
    assert query(lab.db,"SELECT target,status FROM audit WHERE message_id=?",(topology["message_id"],))==[("inspector.topology","completed")]
    lab.save(lab.root/"orderly-endpoint-proof.json",{"method":method,"exit":owner.returncode,"kernel_pid":owner.pid,"topology":topology,"before":before,"after":after})
    return {"method":method,"kernel_exit":owner.returncode,"before":len(before),"independent_rebind":len(after)}
