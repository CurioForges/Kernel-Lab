import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from controller.lab import Lab


class CliEncodingTests(unittest.TestCase):
    def test_cli_reads_utf8_independent_of_operating_system_locale(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = Lab(SimpleNamespace(kernel=sys.executable), Path(tmp) / "run", None)
            script = 'import sys; sys.stdout.buffer.write(bytes.fromhex("7b2276616c7565223a22c3a9227d"))'
            rc, result = lab.cli("-c", script)
            self.assertEqual((rc, result), (0, {"value": "\u00e9"}))
