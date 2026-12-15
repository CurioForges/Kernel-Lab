import unittest

from controller.lab import select_cases


class PlatformSelectionTests(unittest.TestCase):
    cases = {"both": {"platforms": ["linux", "windows"]}, "unix_only": {"platforms": ["linux"]}}

    def test_defaults_with_no_platform_overstatement(self):
        self.assertEqual(select_cases(self.cases, None, "linux"), ["both", "unix_only"])
        self.assertEqual(select_cases(self.cases, None, "windows"), ["both"])

    def test_explicit_cases_preserve_order_and_reject_unsupported(self):
        self.assertEqual(select_cases(self.cases, ["unix_only", "both", "both"], "linux"),
                         ["unix_only", "both"])
        with self.assertRaisesRegex(ValueError, "not supported on windows: unix_only"):
            select_cases(self.cases, ["both", "unix_only"], "windows")
        with self.assertRaisesRegex(ValueError, "requires Linux or Windows"):
            select_cases(self.cases, None, "darwin")
