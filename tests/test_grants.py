import json
import unittest
from datetime import date
from pathlib import Path

from wao_proof.grants import GrantAgent, find_grants, run_grant_evals

ROOT = Path(__file__).resolve().parent.parent
AGENT = GrantAgent.from_file(ROOT / "data" / "grants.json")
ARTS = ["nonprofit", "arts", "california"]


class TestGrants(unittest.TestCase):
    def test_true_grant_supported_with_refutation_attempts(self):
        r = AGENT.verify("synthetic-river-arts-2027",
                         claimed_deadline="2027-03-15",
                         claimed_amount_usd=25000, applicant_tags=ARTS)
        self.assertEqual(r.verdict, "SUPPORTED")
        self.assertTrue(r.draft_checklist)
        checks = {a.check: a for a in r.refutation_attempts}
        for name in ("deadline_not_expired", "eligibility",
                     "amount_matches_claim"):
            self.assertEqual(checks[name].outcome, "pass")
            self.assertTrue(checks[name].citation.startswith("synthetic://"))
        self.assertEqual(len(r.receipt_hash), 64)

    def test_planted_expired_grant_refuted(self):
        r = AGENT.verify("synthetic-river-arts-2025-expired",
                         applicant_tags=ARTS)
        self.assertEqual(r.verdict, "REFUTED")
        fails = [a for a in r.refutation_attempts if a.outcome == "fail"]
        self.assertEqual([a.check for a in fails], ["deadline_not_expired"])
        self.assertIn("EXPIRED", fails[0].detail)
        self.assertEqual(r.human_approval, "required")

    def test_amount_and_deadline_mismatch_refuted(self):
        r = AGENT.verify("synthetic-open-agents-2027",
                         claimed_amount_usd=50000,
                         applicant_tags=["open-source", "ai",
                                         "individual-or-team"])
        self.assertEqual(r.verdict, "REFUTED")
        r2 = AGENT.verify("synthetic-open-agents-2027",
                          claimed_deadline="2027-12-31",
                          applicant_tags=["open-source", "ai",
                                          "individual-or-team"])
        self.assertEqual(r2.verdict, "REFUTED")

    def test_ineligible_applicant_refuted(self):
        r = AGENT.verify("synthetic-film-voices-2027",
                         applicant_tags=["nonprofit", "arts"])
        self.assertEqual(r.verdict, "REFUTED")
        elig = [a for a in r.refutation_attempts
                if a.check == "eligibility"][0]
        self.assertIn("documentary", elig.detail)

    def test_missing_data_and_unknown_grant_unsupported(self):
        self.assertEqual(AGENT.verify("synthetic-mystery-fund",
                                      applicant_tags=ARTS).verdict,
                         "UNSUPPORTED")
        self.assertEqual(AGENT.verify("nope").verdict, "UNSUPPORTED")
        # No applicant tags -> eligibility cannot be verified, not assumed.
        self.assertEqual(
            AGENT.verify("synthetic-open-agents-2027").verdict,
            "UNSUPPORTED")

    def test_find_grants_excludes_expired(self):
        found = find_grants(AGENT.grants, topic="ai",
                            today=date(2026, 12, 26))
        self.assertEqual([g.id for g in found],
                         ["synthetic-open-agents-2027"])

    def test_grant_eval_set_all_pass(self):
        cases = json.loads((ROOT / "evals" / "grant_cases.json").read_text())
        self.assertEqual(len(cases), 12)
        report = run_grant_evals(ROOT / "evals" / "grant_cases.json",
                                 ROOT / "data" / "grants.json")
        self.assertEqual(report["passed"], 12)
        self.assertEqual(report["accuracy"], 1.0)


if __name__ == "__main__":
    unittest.main()
