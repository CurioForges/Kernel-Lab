"""Static C4 diagnostics for ordinary literal paths; samples are never executed."""
import hashlib
import re

CASE = {
    "id": "constitution_c4_literal_paths",
    "title": "Python and Node static C4 literal-path diagnostics",
    "families": ["A07"], "scope": "partial family sample",
    "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py"],
}

SAMPLES = {
    "python-native": ("py", 'value = open("fixture-data.txt")\n', ["C4"]),
    "python-virtual": ("py", 'value = open("vfs://demo/fixture-data.txt")\n', []),
    "node-native": ("js", 'const fs = require("node:fs");\nconst value = fs.readFileSync("fixture-data.txt");\n', ["C4"]),
    "node-virtual": ("js", 'const fs = require("node:fs");\nconst value = fs.readFileSync("vfs://demo/fixture-data.txt");\n', []),
}


def run(lab):
    observed = {}
    for label, (suffix, text, expected) in SAMPLES.items():
        root = lab.root / label / "domains" / "worker"
        root.mkdir(parents=True)
        path = root / ("application." + suffix)
        raw = text.encode("utf-8")
        path.write_bytes(raw)
        rc, reply = lab.cli("--check", str(path), timeout=15)
        output = reply.get("stdout", "") + reply.get("stderr", "")
        assert "ConstitutionCheck" in output and str(path) in output, output
        rules = sorted(set(re.findall(r"\[(M[0-9]|C4)\]\s", output)))
        assert rules == expected and (rc == 0) == (not expected), (label, rc, output)
        if expected:
            line = 1 if suffix == "py" else 2
            assert re.search(r"\[C4\]\s+" + re.escape(str(path)) + rf":{line}:", output), output
            assert "fixture-data.txt" in output and "vfs://" in output
        assert path.read_bytes() == raw
        assert not (root / "fixture-data.txt").exists()
        observed[label] = {"rules": rules, "source_sha256": hashlib.sha256(raw).hexdigest()}
    lab.save(lab.root / "static-c4-witness.json", observed)
    return {"rule_codes": observed, "static_only": True, "samples_never_executed": True}
