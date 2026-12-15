import unittest

from domains.python.registration_limits_probe import LIMITS, make_batch, measured, utf8_label


class RegistrationLimitFixtureTests(unittest.TestCase):
    def test_fixture_hits_the_announced_boundaries(self):
        for axis, limit in LIMITS.items():
            for n in (limit - 1, limit, limit + 1):
                with self.subTest(axis=axis, n=n):
                    self.assertEqual(measured(axis, make_batch(axis, n)), n)

    def test_label_boundary_is_in_bytes_not_codepoints(self):
        self.assertEqual(len(utf8_label(128)), 64)
        self.assertEqual(len(utf8_label(129).encode("utf-8")), 129)
