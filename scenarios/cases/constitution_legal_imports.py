"""Static acceptance of legal SDK and third-party source usage."""
import hashlib

CASE = {
    "id": "constitution_legal_imports",
    "title": "Static checker accepts SDK and allowed library imports",
    "families": ["A07"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py"],
}
SAMPLES = {
    "python": ("py", b"from atelier_sdk import AtelierDomain\n", b"from numpy import array\n"),
    "node": ("js", b"const { AtelierDomain } = require('atelier-sdk');\n", b"const { z } = require('zod');\n"),
    "rust": ("rs", b"use atelier_sdk::AtelierDomain;\n", b"use serde_json::Value;\n"),
}


def run(lab):
    evidence = {}
    for lang, (suffix, public, third_party) in SAMPLES.items():
        for label, content in (("public_sdk", public), ("allowed_third_party", third_party)):
            root = lab.root / f"{lang}-{label}" / "domains" / "worker"
            root.mkdir(parents=True)
            source = root / f"app.{suffix}"
            source.write_bytes(content)
            before = hashlib.sha256(source.read_bytes()).hexdigest()
            rc, reply = lab.cli("--check", str(source), timeout=15)
            output = reply.get("stdout", "") + reply.get("stderr", "")
            assert rc == 0 and "ConstitutionCheck" in output, (source, rc, reply)
            after = hashlib.sha256(source.read_bytes()).hexdigest()
            assert before == after and source.read_bytes() == content
            evidence[f"{lang}/{label}"] = {"path": str(source.relative_to(lab.root)),
                                          "before": before, "after": after}
    lab.save(lab.root / "legal-source-checks.json", evidence)
    return {"verdicts": len(evidence), "static_only": True}
