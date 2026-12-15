import copy
import json
import unittest

from scenarios import qualification_evidence as qe


class EvidenceCrosswalkTest(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(qe.PLAN.read_text(encoding="utf-8"))
        self.cross = json.loads(qe.CROSSWALK.read_text(encoding="utf-8"))
        self.variants = json.loads(qe.ORACLES.read_text(encoding="utf-8"))

    def test_existing_modules_and_rendered_crosswalk(self):
        rows = qe.validate(self.plan, self.cross, self.variants)
        self.assertEqual(len(rows), 75)
        self.assertEqual(qe.summary(rows, self.variants), qe.OUT.read_text(encoding="utf-8"))

    def test_unknown_requirement_and_unreadable_digest_rejected(self):
        broken = copy.deepcopy(self.cross)
        broken["modules"][0]["candidate_atoms"].append("Z999")
        with self.assertRaisesRegex(ValueError, "unreviewed module"):
            qe.validate(self.plan, broken, self.variants)
        row = next(r for r in self.cross["modules"] if r["runs"])
        row["runs"][0]["result_sha256"] = "not-a-hash"
        with self.assertRaisesRegex(ValueError, "bad evidence digest"):
            qe.validate(self.plan, self.cross, self.variants)

    def test_missing_required_variant_is_not_ignored(self):
        del self.variants["rows"]["D06.01"]
        with self.assertRaisesRegex(ValueError, "oracle gaps"):
            qe.validate(self.plan, self.cross, self.variants)

    def test_pointer_cannot_use_historical_or_missing_result(self):
        row = next(r for r in self.cross["modules"] if r["support"]["manifest_result_pairs"])
        platform = next(iter(row["support"]["manifest_result_pairs"]))
        row["support"]["manifest_result_pairs"][platform][1] = "0" * 64
        with self.assertRaisesRegex(ValueError, "does not bind"):
            qe.validate(self.plan, self.cross, self.variants)
