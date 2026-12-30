"""Python C4 visibility before and after close, overwrite, and owner-local delete."""
import hashlib
import sys
import time
from pathlib import Path

from scenarios.common import require

CASE = {
    "id": "object_python_lifecycle",
    "title": "Python C4 publishes whole objects on close and supports overwrite and delete",
    "families": ["G01", "G02"], "scope": "partial family sample", "platforms": ["linux", "windows"],
    "sources": ["controller/lab.py", "domains/python/object_lifecycle_probe.py", "scenarios/common.py"],
}


def run(lab):
    role = "objectlife"
    file = Path(__file__).resolve().parents[2] / "domains/python/object_lifecycle_probe.py"
    spec = lab.root / "objectlife.json"
    lab.save(spec, {"domain_id": role, "command": sys.executable, "working_dir": str(lab.root),
                    "args": [str(file), role], "auto_restart": False, "env": {"PYTHONPATH": str(lab.sdk)}})
    rc, reply = lab.ctl("attach", "--spec", str(spec))
    if rc != 0:
        raise RuntimeError(f"fixture attach failed: {reply}")
    lab.names.add(role)
    end = time.monotonic() + 10
    while not lab.ctl("handlers", "--target", role + ".exercise", "--json")[1].get("data", {}).get("count"):
        if time.monotonic() >= end:
            raise RuntimeError("object fixture registration timed out")
        time.sleep(.05)

    def call(size, variant, delete):
        data = require(lab.call(role + ".exercise", "ObjectExercise",
                               {"size": size, "variant": variant, "delete": delete}), "completed")["data"]
        pattern = bytes(range(256)) if variant == 0 else bytes(reversed(range(256)))
        n, rest = divmod(size, len(pattern))
        assert data["sha256"] == hashlib.sha256(pattern * n + pattern[:rest]).hexdigest(), data
        assert data["size"] == size and data["owner"] == role, data
        name = f"fixture-{size}.bin"
        before = {} if variant == 0 else {name: size}
        assert data["before"] == data["during"] == before, data
        assert data["after"] == {name: size}, data
        if delete:
            assert data["after_delete"] == {} and data["missing"]["status"] == "execution_failed", data
        return data["sha256"]

    call(0, 0, True)
    first = call(257, 0, False)
    second = call(257, 1, True)
    assert first != second
    call(8 * 1024 * 1024, 0, True)
    return {"byte_sizes": [0, 257, 8 * 1024 * 1024], "successful_overwrite": True,
            "not_listed_before_close": True, "owner_local_delete_verified": True}
