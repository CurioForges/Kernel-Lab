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

    def test_incremental_index_reuses_same_run_without_closing_unlisted_variants(self):
        index = json.loads(qe.WITNESSES.read_text(encoding="utf-8"))
        records = qe.validate_witnesses(index, self.variants, self.plan)
        detach = next(b for b in records if b["batch"] == 57)
        self.assertEqual(set(detach["variants"]), {"D02.02", "C09.01"})
        self.assertEqual(set(detach["runs"]), {"linux", "windows"})
        self.assertFalse(any("D08.03" in b["variants"] for b in records if b["batch"] <= 58))
        detach["variants"]["D02.02"][0]["target"] = "never_received"
        with self.assertRaisesRegex(ValueError, "bad indexed variant"):
            qe.validate_witnesses(index, self.variants, self.plan)

    def test_incremental_run_pair_cannot_be_counted_twice(self):
        index = json.loads(qe.WITNESSES.read_text(encoding="utf-8"))
        index["batches"][1]["runs"]["linux"] = index["batches"][0]["runs"]["linux"]
        with self.assertRaisesRegex(ValueError, "duplicate run pair"):
            qe.validate_witnesses(index, self.variants, self.plan)

    def test_platform_specific_witness_does_not_count_for_other_host(self):
        index = json.loads(qe.WITNESSES.read_text(encoding="utf-8"))
        record = next(b for b in index["batches"] if b["batch"] == 128)
        self.assertEqual(set(record["runs"]), {"windows"})
        qe.validate_witnesses(index, self.variants, self.plan)
        record["variants"]["J11.01"][0]["platform"] = "linux_x64"
        with self.assertRaisesRegex(ValueError, "matching explicit platform"):
            qe.validate_witnesses(index, self.variants, self.plan)

    def test_portable_variant_still_requires_both_native_runs(self):
        index = json.loads(qe.WITNESSES.read_text(encoding="utf-8"))
        del index["batches"][0]["runs"]["windows"]
        with self.assertRaisesRegex(ValueError, "matching explicit platform"):
            qe.validate_witnesses(index, self.variants, self.plan)

    def test_formally_linux_only_requirement_without_platform_axis(self):
        index = json.loads(qe.WITNESSES.read_text(encoding="utf-8"))
        record = next(b for b in index["batches"] if b["batch"] == 461)
        self.assertEqual(record["variants"], {"J12.02": [{"linux_guard": "success_control"}]})
        self.assertEqual(set(record["runs"]), {"linux"})
        qe.validate_witnesses(index, self.variants, self.plan)
        record["runs"]["windows"] = record["runs"].pop("linux")
        with self.assertRaisesRegex(ValueError, "matching explicit platform"):
            qe.validate_witnesses(index, self.variants, self.plan)
