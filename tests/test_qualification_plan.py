"""Regression tests for the planning graph, not for Kernel qualification."""
import copy
import json
import unittest

from scenarios import qualification_plan as qp


class QualificationPlanningTest(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(qp.PLAN.read_text(encoding="utf-8"))
        self.catalog = json.loads(qp.CATALOG.read_text(encoding="utf-8"))

    def test_every_atom_and_family_is_reachable_and_rendered(self):
        result = qp.validate(self.plan, self.catalog)
        req, aliases, cases, families, inverse = result
        self.assertEqual(set(req), set(aliases) | set(inverse))
        self.assertEqual(len(families), 136)
        self.assertGreater(sum(len(paths) > 1 for paths in inverse.values()), 0)
        self.assertGreater(sum(len(c["checks"]) > 1 for c in cases.values()), 0)
        self.assertEqual(qp.render(self.plan, result), qp.SUMMARY.read_text(encoding="utf-8"))

    def test_catalog_change_and_orphan_check_fail(self):
        changed = copy.deepcopy(self.catalog)
        changed[0]["expected"] += " changed"
        with self.assertRaisesRegex(ValueError, "drifted"):
            qp.validate(self.plan, changed)
        self.plan["cases"] = [c for c in self.plan["cases"] if c["checks"] != ["A01.01"]]
        with self.assertRaisesRegex(ValueError, "missing canonical"):
            qp.validate(self.plan, self.catalog)

    def test_alias_may_not_reduce_scope(self):
        other = self.plan["aliases"][0]["alias"]
        next(r for r in self.plan["requirements"] if r["id"] == other)["platform"] = "native_windows"
        with self.assertRaisesRegex(ValueError, "scope differs"):
            qp.validate(self.plan, self.catalog)

    def test_sample_cannot_be_promoted_by_editing_design(self):
        self.plan["known_sample_candidates"][0]["verdict"] = "PASS"
        with self.assertRaisesRegex(ValueError, "must not claim a verdict"):
            qp.validate(self.plan, self.catalog)
