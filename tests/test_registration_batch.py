import unittest

from scenarios.cases.registration_reject_atomic import EXPECTED, ROUTES, check_rejections


class RegistrationOracleTests(unittest.TestCase):
    def test_partial_publication_and_wrong_error_rejected(self):
        values = {label: {"receipt": {"status": "contract_invalid",
            "data": {"error": code, "field": field, "target":
                     "contractlab.new_ok" if label == "duplicate_name" else "contractlab.bad"}},
            "routes": list(ROUTES), "instances": [3] * len(ROUTES)}
            for label, (code, field) in EXPECTED.items()}
        check_rejections(values, 3)
        values["zero_version"]["routes"].append("contractlab.new_ok")
        with self.assertRaises(AssertionError):
            check_rejections(values, 3)
        values["zero_version"]["routes"].pop()
        values["zero_version"]["receipt"]["data"]["field"] = "unexpected"
        with self.assertRaises(AssertionError):
            check_rejections(values, 3)
