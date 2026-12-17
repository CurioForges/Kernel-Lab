import unittest

from scenarios.cases.database_owner_race import OWNER_ERROR, check_race


class DatabaseOwnerTests(unittest.TestCase):
    def test_race_requires_one_live_endpoint_and_specific_rejection(self):
        refused = {"exit": 1, "log": OWNER_ERROR}
        check_race(["winner"], [refused])
        for healthy, rejected in [(["a", "b"], []), ([], [refused, refused]),
                                  (["winner"], [{**refused, "exit": 0}])]:
            with self.subTest(healthy=healthy, rejected=rejected), self.assertRaises(AssertionError):
                check_race(healthy, rejected)
        with self.assertRaises(RuntimeError):
            check_race(["winner"], [{"exit": 1, "log": "wrong error"}])
