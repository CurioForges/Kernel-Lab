import unittest

from scenarios.terminal_delete_fixture import check_live_rollback


class TerminalDeleteTests(unittest.TestCase):
    def test_live_started_and_outbox_retained(self):
        check_live_rollback({"live": [("started", "{}")], "audit": [], "outbox": [("id", b"frame", 0)]})

    def test_partial_commit_or_lost_started_is_rejected(self):
        good = {"live": [("started", "{}")], "audit": [], "outbox": [("id", b"frame", 0)]}
        for field, bad in [("live", []), ("live", [("received", "{}")]),
                           ("outbox", []), ("audit", [("completed", "{}")])]:
            with self.subTest(field=field, bad=bad), self.assertRaises(AssertionError):
                check_live_rollback({**good, field: bad})
