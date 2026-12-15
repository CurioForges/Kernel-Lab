"""Isolated native black-box runner for real release binaries and SDK wheels."""
import argparse
import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scenarios.registry import discover

CASES = discover(REPO)


def emit(path, row):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def save(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Lab:
    save = staticmethod(save)

    def __init__(self, args, root, sdk):
        self.args, self.root, self.sdk = args, root, sdk
        root.mkdir()
        self.db = root / "ledger.db"
        self.pipe = "atl-lab-" + uuid.uuid4().hex[:20]
        self.token = uuid.uuid4().hex
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("ATELIER_")}
        self.env["ATELIER_CONTROL_TOKEN"] = self.token
        self.p = None
        self.names = set()

    def cli(self, *args, timeout=30):
        r = subprocess.run([str(self.args.kernel), *args], cwd=self.root, env=self.env,
                           capture_output=True, encoding="utf-8", timeout=timeout)
        try:
            data = json.loads(r.stdout)
        except ValueError:
            data = {"stdout": r.stdout, "stderr": r.stderr}
        emit(self.root / "client.jsonl", {"args": args, "returncode": r.returncode, "reply": data})
        return r.returncode, data

    def ctl(self, *args):
        return self.cli("control", *args, "--pipe", self.pipe)

    def start(self):
        self.names.clear()
        process_options = ({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32"
                           else {"start_new_session": True})
        with (self.root / "kernel.log").open("ab") as log:
            self.p = subprocess.Popen([str(self.args.kernel), "--control-pipe", self.pipe,
                "--control-token", self.token, "--db", str(self.db), "--root", str(self.root / "objects"),
                "--headless"], cwd=self.root, env=self.env, stdout=log, stderr=log, **process_options)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.p.poll() is not None:
                raise RuntimeError("kernel exited during startup; see kernel.log")
            if self.ctl("ping")[0] == 0:
                return
            time.sleep(.05)
        raise RuntimeError("kernel startup deadline exceeded")

    def attach(self, role, generation="old", update=False):
        spec = {"domain_id": role, "command": sys.executable, "working_dir": str(self.root),
                "args": [str(REPO / "domains/python/probe.py"), role, generation, str(self.root)],
                "env": {"PYTHONPATH": str(self.sdk)}, "auto_restart": False}
        path = self.root / (role + "-" + generation + ".json")
        save(path, spec)
        result = self.ctl("update", role, "--spec", str(path)) if update else self.ctl("attach", "--spec", str(path))
        if not update:
            if result[0] != 0:
                raise RuntimeError("attach failed: " + repr(result))
            self.names.add(role)
            deadline = time.monotonic() + 15
            target = role + (".batch" if role == "driver" else ".echo")
            while time.monotonic() < deadline:
                rc, reply = self.ctl("handlers", "--target", target, "--json")
                if rc == 0 and reply.get("data", {}).get("count") == 1:
                    break
                time.sleep(.05)
            else:
                raise RuntimeError("handler registration deadline exceeded: " + target)
        return result

    def call_args(self, target, kind, data):
        return ("call", target, json.dumps({"message_type": kind, "params": {}, "data": data}),
                "--envelope", "--db", str(self.db))

    def call(self, target, kind, data):
        return self.cli(*self.call_args(target, kind, data), timeout=300)

    def echo(self, ident, mode="echo", target="worker0.echo", kind="Echo"):
        return self.call(target, kind, {"id": ident, "mode": mode})

    def kill(self, reason):
        if self.p is None or self.p.poll() is not None:
            raise RuntimeError("fault did not target a running kernel")
        pid = self.p.pid
        os.kill(pid, signal.SIGKILL)
        rc = self.p.wait(timeout=15)
        if rc != -signal.SIGKILL:
            raise RuntimeError("SIGKILL not verified")
        emit(self.root / "faults.jsonl", {"kind": "SIGKILL", "reason": reason, "pid": pid, "exit": rc})
        self.p = None

    def close(self):
        if self.p is not None and self.p.poll() is None:
            try:
                for name in sorted(self.names):
                    if self.ctl("detach", name)[0] != 0:
                        raise RuntimeError("detach failed: " + name)
            finally:
                if self.p.poll() is None:
                    self.p.kill()
                self.p.wait(timeout=15)



def select_cases(cases, requested, native_platform):
    if native_platform not in {"linux", "windows"}:
        raise ValueError("bootstrap requires Linux or Windows")
    supported = [name for name, case in cases.items() if native_platform in case["platforms"]]
    if requested:
        selected = list(dict.fromkeys(requested))
        unsupported = [name for name in selected if name not in supported]
        if unsupported:
            raise ValueError(f"not supported on {native_platform}: {', '.join(unsupported)}")
        return selected
    if not supported:
        raise ValueError(f"no executable samples on {native_platform}")
    return supported


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("kernel", "wheel", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    for name in ("build-sha", "kernel-sha256", "wheel-sha256"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--case", choices=CASES, action="append")
    p.add_argument("--messages", type=int, default=100)
    p.add_argument("--concurrency", type=int, default=16)
    a = p.parse_args()
    if not __debug__:
        p.error("bootstrap requires assertions enabled")
    native_platform = "windows" if sys.platform == "win32" else sys.platform
    try:
        selected = select_cases(CASES, a.case, native_platform)
    except ValueError as exc:
        p.error(str(exc))
    if not re.fullmatch(r"[0-9a-fA-F]{40}", a.build_sha) or not (1 <= a.messages <= 10000 and 1 <= a.concurrency <= 128):
        p.error("invalid build SHA, message count or concurrency")
    a.kernel, a.wheel, a.output = (x.resolve() for x in (a.kernel, a.wheel, a.output))
    if sha(a.kernel) != a.kernel_sha256.lower() or sha(a.wheel) != a.wheel_sha256.lower():
        p.error("artifact hash mismatch")
    a.output.mkdir(parents=True, exist_ok=False)
    sdk = a.output / "sdk"
    manifest = {"build_sha_declared": a.build_sha, "kernel_sha256": sha(a.kernel), "wheel_sha256": sha(a.wheel),
                "kernel_version": subprocess.check_output([str(a.kernel), "--version"], text=True).strip(),
                "platform": platform.platform(), "case_platform": native_platform, "python": sys.version, "messages": a.messages,
                "concurrency": a.concurrency, "selected": selected, "qualification": "NOT_QUALIFIED",
                "started_at": datetime.now(timezone.utc).isoformat(),
                "case_sources": {name: CASES[name]["source_hashes"] for name in selected}}
    save(a.output / "manifest.json", manifest)
    subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--no-index", "--target", str(sdk), str(a.wheel)], check=True)
    results = []
    for name in manifest["selected"]:
        case = CASES[name]
        families, run = case["families"], case["run"]
        lab = Lab(a, a.output / name, sdk)
        started = time.monotonic()
        result = {"case": name, "families": families, "scope": case["scope"], "status": "INFRA_ERROR"}
        try:
            lab.start()
            result.update(status="PASS", evidence=run(lab))
        except AssertionError:
            result.update(status="FAIL", error=traceback.format_exc())
        except Exception:
            result.update(status="INFRA_ERROR", error=traceback.format_exc())
        finally:
            try:
                lab.close()
            except Exception:
                result.update(cleanup_error=traceback.format_exc())
                if result["status"] == "PASS":
                    result["status"] = "INFRA_ERROR"
        result["elapsed_seconds"] = round(time.monotonic() - started, 3)
        results.append(result)
        emit(a.output / "results.jsonl", result)
        print(name, result["status"], flush=True)
    catalog = json.loads((REPO / "scenarios/catalog.json").read_text(encoding="utf-8"))
    coverage = [{"family": c["id"], "status": "NOT_RUN", "samples": [{"case": r["case"], "status": r["status"]} for r in results if c["id"] in r["families"]]} for c in catalog]
    save(a.output / "coverage.json", coverage)
    save(a.output / "summary.json", {"qualification": "NOT_QUALIFIED", "finished_at": datetime.now(timezone.utc).isoformat(), "results": results})
    (a.output / "report.md").write_text("# Bootstrap evidence (not qualification)\n\n" + "\n".join("- " + r["case"] + ": " + r["status"] for r in results) + "\n\nFull families remain NOT_RUN.\n", encoding="utf-8")
    return 2 if any(r["status"] == "INFRA_ERROR" for r in results) else int(any(r["status"] == "FAIL" for r in results))


if __name__ == "__main__":
    sys.exit(main())
