"""Install the verified release Rust crate into a fresh consumer of the frozen documentation example."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tomllib

from oracles.ledger import query
from scenarios.common import require
from scenarios.cases.delivery_policy_trajectories import wait_for

CASE = {
    "id": "rust_crate_documented_example", "title": "Verified Rust crate executes unchanged documented echo example",
    "families": ["L08"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/rust_documented_order_example.rs", "oracles/ledger.py",
                "scenarios/common.py", "scenarios/cases/delivery_policy_trajectories.py"],
}
CRATE_SHA = "4d52e0f9a750c88e2163e8c1378b6782eca054200367ea72f81e6a9c9fd27c21"
EXAMPLE_SHA = "f564aceb53e0b0d60f6afd92cdcefafc424e9fb14d42ba2e7744d8184d5528c6"
FROZEN_FILES = {
    "Cargo.toml.orig": "118ceabcfe580cc5785d143e3e82bbd09642cfe8fc7d22aa7a53d0c91bf7c3af",
    "examples/domain.rs": "e4e6d01c9245cdaa17ba9cc29994fe94663487b5d6edd4c51140dcb8a6f1d939",
    "examples/support/strict_contract.rs": "495c010a67d3628efa7ed426d8bf16d681b6549a0a5115c779388a7111eec6a3",
    "src/facilities.rs": "a60691b4354c3ec56516e77f1e38a0fe5c5ade44f4f70d9a6fcc6a19443cbb19",
    "src/lib.rs": "35f1813f4d81725df2cb898c3d0ff0d88837e5d70ae3865e8e35cd2d2f0c110c",
    "src/tests.rs": "86a0032388c48530132d084646f2610a3466950bb996f2a0a1d525303edb1fc9",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(lab):
    crate = Path(os.environ["LAB_RUST_SDK_CRATE"]).resolve(strict=True)
    assert sha(crate.read_bytes()) == CRATE_SHA
    root = lab.root / "rust-consumer"
    root.mkdir()
    package = root / "atelier-sdk-0.0.9"
    with tarfile.open(crate, "r:gz") as archive:
        for member in archive.getmembers():
            name = PurePosixPath(member.name)
            assert member.isfile() and name.parts[0] == package.name and ".." not in name.parts
            dest = root.joinpath(*name.parts)
            assert dest.resolve().is_relative_to(package.resolve())
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.extractfile(member).read())
    for name, digest in FROZEN_FILES.items():
        assert sha((package / name).read_bytes().replace(b"\r\n", b"\n")) == digest
    meta = tomllib.loads((package / "Cargo.toml").read_text(encoding="utf-8"))
    assert (meta["package"]["name"], meta["package"]["version"]) == ("atelier-sdk", "0.0.9")
    fixture = Path(__file__).resolve().parents[2] / "domains/rust_documented_order_example.rs"
    sample = fixture.read_bytes().replace(b"\r\n", b"\n")
    assert sha(sample) == EXAMPLE_SHA
    (root / "src").mkdir()
    (root / "src/main.rs").write_bytes(sample)
    (root / "Cargo.toml").write_text("""[package]
name = "qualification-rust-example"
version = "0.1.0"
edition = "2021"
[dependencies]
atelier-sdk = { path = "atelier-sdk-0.0.9" }
serde_json = "1"
tokio = { version = "1", features = ["macros", "rt-multi-thread"] }
""", encoding="utf-8")
    shutil.copyfile(package / "Cargo.lock", root / "Cargo.lock")
    env = {k:v for k,v in lab.env.items() if k not in ("RUSTFLAGS", "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER")}
    cargo = shutil.which("cargo")
    assert cargo
    commands = [[cargo,"build","--offline","--message-format=json"],
                [cargo,"metadata","--offline","--locked","--format-version","1","--no-deps"]]
    results=[]
    for i, command in enumerate(commands):
        output = subprocess.run(command,cwd=root,env=env,capture_output=True,timeout=180)
        (root / f"cargo-{i}.stdout").write_bytes(output.stdout)
        (root / f"cargo-{i}.stderr").write_bytes(output.stderr)
        assert output.returncode == 0, output.stderr.decode(errors="replace")
        results.append(output)
    artifacts = [json.loads(line) for line in results[0].stdout.splitlines()]
    sdk = [x for x in artifacts if x.get("reason") == "compiler-artifact" and x.get("target",{}).get("name") == "atelier_sdk"]
    assert len(sdk) == 1 and Path(sdk[0]["manifest_path"]).resolve() == (package/"Cargo.toml").resolve(), sdk
    binary = next(Path(x["executable"]) for x in artifacts if x.get("reason")=="compiler-artifact" and x.get("executable"))
    local = root / binary.name
    shutil.copyfile(binary, local)
    local.chmod(0o755)
    witness = {"crate_sha256":CRATE_SHA,"sample_sha256":EXAMPLE_SHA,"sdk_version":"0.0.9",
               "frozen_files":FROZEN_FILES,"binary_sha256":sha(local.read_bytes()),
               "lock_sha256":sha((root/"Cargo.lock").read_bytes()),"cargo_commands":commands}
    lab.save(root/"package-witness.json",witness)
    spec = lab.root / "documented-rust-order.json"
    lab.save(spec,{"domain_id":"order","command":str(local),"working_dir":str(root),"auto_restart":False})
    rc,reply=lab.ctl("attach","--spec",str(spec))
    assert rc==0,reply
    lab.names.add("order")
    wait_for(lambda:lab.ctl("handlers","--target","order.echo","--json")[1].get("data",{}).get("count")==1,"documented Rust echo ready")
    payload={"text":"hello"}
    receipt=require(lab.call("order.echo","echo",payload),"completed")
    assert receipt["data"]=={"echo":payload}
    audit=query(lab.db,"SELECT target,status,data FROM audit WHERE message_id=?",(receipt["message_id"],))
    assert len(audit)==1 and (*audit[0][:2],json.loads(audit[0][2]))==("order.echo","completed",{"echo":payload})
    witness["receipt"]=receipt
    lab.save(root/"package-witness.json",witness)
    return witness
