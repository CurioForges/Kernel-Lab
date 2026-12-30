"""Run the locally generated example in the host shell, on the selected test instance."""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

from domains.python.cli_example_probe import DATA, KIND, PARAMS
from oracles.ledger import jsonl
from scenarios.common import require

CASE = {
    "id": "cli_example_roundtrip", "title": "Generated CLI examples round-trip on POSIX and PowerShell",
    "families": ["B11"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/cli_example_probe.py", "oracles/ledger.py",
                "scenarios/common.py"],
}
TARGET = "quotes.example"


def attach(lab, generation):
    script = Path(__file__).resolve().parents[2] / "domains/python/cli_example_probe.py"
    spec = {"domain_id": "quotes", "command": sys.executable, "working_dir": str(lab.root),
            "args": [str(script), "quotes", generation, str(lab.root)], "env": {"PYTHONPATH": str(lab.sdk)},
            "auto_restart": False}
    path = lab.root / "example-spec.json"
    lab.save(path, spec)
    rc, reply = lab.ctl("attach", "--spec", str(path))
    if rc:
        raise RuntimeError(f"fixture attach failed: {reply}")
    lab.names.add("quotes")
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        rc, result = lab.ctl("handlers", "--target", TARGET, "--json")
        if not rc and result["data"]["count"] == 1:
            return
        time.sleep(0.05)
    raise RuntimeError("example route did not register")


def read_help(lab):
    rc, output = lab.ctl("handlers", "--target", TARGET, "--view", "full")
    assert rc == 0, output
    text = output["stdout"]
    lines = [line.strip() for line in text.splitlines() if line.strip().startswith("atelier-kernel call ")]
    assert len(lines) == 2, text
    return lines


def run_local(lab, line, path, field):
    windows = sys.platform == "win32"
    # Compare the complete generated command against the restricted, known fixture before
    # invoking a shell. Never execute an arbitrary discovered command or arbitrary tokens.
    envelope = json.dumps({"message_type": KIND, "params": PARAMS, "data": DATA},
                          sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    if windows:
        quoted = "'" + "".join(c * 2 if c in "'\u2018\u2019\u201a\u201b" else c for c in envelope) + "'"
    else:
        quoted = "'" + envelope.replace("'", "'\"'\"'") + "'"
    suffix = " --envelope --db 'KERNEL_DB'"
    assert line == f"atelier-kernel call '{TARGET}' {quoted}{suffix}", line

    env = {**lab.env, "LAB_KERNEL": str(lab.args.kernel), "LAB_LOCATOR": str(path)}
    stem = "example-" + field
    if windows:
        shell = shutil.which("pwsh")
        if not shell:
            raise RuntimeError("PowerShell 7.3+ is required for native Windows verification")
        script = lab.root / (stem + ".ps1")
        script.write_text("$PSNativeCommandArgumentPassing = 'Standard'\n"
                          "function atelier-kernel { & $env:LAB_KERNEL @args }\n"
                          + line.removesuffix(suffix) + f" --envelope --{field} $env:LAB_LOCATOR\n"
                          + "exit $LASTEXITCODE\n", encoding="utf-8")
        command = [shell, "-NoProfile", "-File", str(script)]
    else:
        shell = shutil.which("sh")
        if not shell:
            raise RuntimeError("POSIX sh is unavailable")
        tools = lab.root / "shell-tools"
        tools.mkdir(exist_ok=True)
        executable = tools / "atelier-kernel"
        if not executable.exists():
            executable.symlink_to(lab.args.kernel)
        assert executable.resolve() == lab.args.kernel.resolve()
        env["PATH"] = str(tools) + ":" + env.get("PATH", "")
        script = lab.root / (stem + ".sh")
        script.write_text(line.removesuffix(suffix) + f' --envelope --{field} "$LAB_LOCATOR"\n',
                          encoding="utf-8")
        command = [shell, str(script)]
    proc = subprocess.run(command, cwd=lab.root, env=env, capture_output=True, encoding="utf-8", timeout=20)
    (lab.root / (stem + ".json")).write_text(proc.stdout, encoding="utf-8")
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    return require((proc.returncode, json.loads(proc.stdout)), "completed")


def run(lab):
    other = type(lab)(lab.args, lab.root / "second", lab.sdk)
    try:
        other.start()
        attach(lab, "first")
        attach(other, "second")
        commands = read_help(lab)
        assert all(not jsonl(x.root / "example-execution.jsonl") for x in (lab, other)), "help invoked business"
        command = commands[1 if sys.platform == "win32" else 0]
        config = other.root / "boot-config.json"
        lab.save(config, {"db_path": str(other.db), "domains": []})
        observed = [run_local(lab, command, lab.db, "db"), run_local(lab, command, config, "config")]
        for owner, receipt, generation in zip((lab, other), observed, ("first", "second")):
            expected = {"type": KIND, "params": PARAMS, "data": DATA, "generation": generation}
            assert receipt["data"] == expected, receipt
            assert jsonl(owner.root / "example-execution.jsonl") == [{"message_id": receipt["message_id"], **expected}]
        assert observed[0]["message_id"] != observed[1]["message_id"]
        return {"locators": ["db", "config"], "listener_generations": ["first", "second"],
                "discovery_did_not_execute": True}
    finally:
        other.close()
