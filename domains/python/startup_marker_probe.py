"""Mark process entry before running the shared public-SDK worker fixture."""
import json
import os
from pathlib import Path
import runpy
import sys

marker = Path(sys.argv.pop(1))
with marker.open("x", encoding="utf-8") as f:
    json.dump({"pid": os.getpid()}, f)
runpy.run_path(str(Path(__file__).with_name("probe.py")), run_name="__main__")
