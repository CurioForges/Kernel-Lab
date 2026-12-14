import unittest

from scenarios.stage_update_fixture import check_failure


class StageUpdateTests(unittest.TestCase):
    def test_stage_write_abort_controls(self):
        for stage, previous in [("received", "sent"), ("started", "received")]:
            reply = {"status": "execution_failed", "data": {
                "error": "kernel_persistence_failed", "execution_outcome": "unknown",
                "reason": "sqlite error: marker", "previous_status": stage, "persisted": False,
            }}
            old = {"live": [(previous, None)], "audit": [], "outbox": [("frame",)]}
            with self.subTest(stage=stage):
                check_failure(stage, "marker", 1, reply, old)
                with self.assertRaises(AssertionError):
                    check_failure(stage, "marker", 0, {"status": "completed"}, old)
                with self.assertRaises(AssertionError):
                    check_failure(stage, "marker", 1, reply, {**old, "live": [(stage, None)]})
                with self.assertRaises(RuntimeError):
                    check_failure(stage, "unused-marker", 1, reply, old)
