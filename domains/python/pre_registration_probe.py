"""Hold a synthetic domain before it connects or registers; then run the regular fixture."""
import runpy
import sys
import time
from pathlib import Path

root = Path(sys.argv[2])
(root / "pre-registration").touch(exist_ok=False)
end = time.monotonic() + 15
while not (root / "allow-registration").exists():
    if time.monotonic() > end:
        raise RuntimeError("test did not release registration")
    time.sleep(.01)
runpy.run_path(str(Path(__file__).with_name("rolling_contract_probe.py")), run_name="__main__")
