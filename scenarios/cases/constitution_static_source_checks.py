"""Run the product constitution checker on never-executed source samples."""
import re

CASE = {
    "id": "constitution_static_source_checks", "title": "Python, Node and Rust static domain-boundary positives and negatives",
    "families": ["A07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py"],
}

SAMPLES = {
    "py-public": ("py", "from atelier_sdk import AtelierDomain\nimport json\n", []),
    "py-db": ("py", "import sqlite3\n", ["M4"]),
    "py-relative": ("py", "from ..other import private_state\n", ["M4"]),
    "py-ipc": ("py", "import os\nendpoint = os.environ['ATELIER_IPC_IN']\n", ["M5"]),
    "js-public": ("js", "const { AtelierDomain } = require('atelier-sdk');\nconst fs = require('node:util');\n", []),
    "js-db": ("js", "const sqlite = require('better-sqlite3');\n", ["M4"]),
    "js-relative": ("js", "const privateState = require('../other/private-state');\n", ["M4"]),
    "js-ipc": ("js", "const p = process.env.ATELIER_IPC_OUT;\n", ["M5"]),
    "rust-public": ("rs", "use atelier_sdk::AtelierDomain;\nuse serde_json::Value;\n", []),
    "rust-db": ("rs", "use rusqlite::Connection as LocalDb;\n", ["M4"]),
    "rust-relative": ("rs", 'include!("../other/private_state.rs");\n', ["M4"]),
    "rust-ipc": ("rs", 'const PATH: &str = env!("ATELIER_IPC_IN");\n', ["M5"]),
    "rust-native-path": ("rs", 'fn prompt() { let _ = std::fs::read("fixture-data.txt"); }\n', ["C4"]),
    "rust-native-exemption": ("rs", 'fn prompt() { let _ = std::fs::read("fixture-data.txt"); } // native-file: test fixture\n', []),
}


def run(lab):
    results = {}
    for label, (suffix, text, expected) in SAMPLES.items():
        root = lab.root / label / "domains" / "worker"
        root.mkdir(parents=True)
        path = root / ("application." + suffix)
        path.write_text(text, encoding="utf-8")
        # Direct file selection fixes the domain boundary for path checks; none
        # of the examples is executed or imports real neighboring source.
        rc, reply = lab.cli("--check", str(path), timeout=15)
        output = reply.get("stdout", "") + reply.get("stderr", "")
        if "ConstitutionCheck" not in output:
            raise RuntimeError("static checker did not return a recognizable verdict")
        observed = sorted(set(re.findall(r"\[(M[0-9]|C4)\]\s", output)))
        assert observed == expected and (rc == 0) == (not expected), (label, rc, observed, output)
        assert path.read_text(encoding="utf-8") == text
        results[label] = observed
    return {"checked_sources": len(results), "rule_codes": results,
            "runtime_or_indirect_calls_not_tested": True}
