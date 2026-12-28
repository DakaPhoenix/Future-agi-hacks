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

    def test_entailment_cases_caught_by_exact_check(self):
        # Four labelled synthetic entailment traps; each must be caught
        # by its named check alone (all other checks pass).
        cases = {c["id"]: c for c in json.loads(
            (ROOT / "evals" / "grant_cases.json").read_text())}
        for cid, verdict, check, outcome in (
                ("grant-13", "REFUTED", "deadline_matches_claim", "fail"),
                ("grant-14", "UNSUPPORTED", "source_freshness", "unsupported"),
                ("grant-15", "REFUTED", "eligibility", "fail"),
                ("grant-16", "REFUTED", "eligibility", "fail")):
            with self.subTest(case=cid):
                case = cases[cid]
                self.assertTrue(case["synthetic"])
                self.assertIn("entailment", case["label"])
                r = AGENT.verify(
                    case["grant_id"],
                    claimed_deadline=case.get("claimed_deadline"),
                    claimed_amount_usd=case.get("claimed_amount_usd"),
                    applicant_tags=case.get("applicant_tags"))
                self.assertEqual(r.verdict, verdict)
                non_pass = [(a.check, a.outcome)
                            for a in r.refutation_attempts
                            if a.outcome != "pass"]
                self.assertEqual(non_pass, [(check, outcome)])
        stale = AGENT.verify("synthetic-youth-arts-stale-source",
                             claimed_deadline="2027-09-30",
                             claimed_amount_usd=18000,
                             applicant_tags=["nonprofit", "youth-arts"])
        detail = [a.detail for a in stale.refutation_attempts
                  if a.check == "source_freshness"][0]
        self.assertIn("STALE SOURCE", detail)
        self.assertEqual(stale.draft_checklist, [])

    def test_receipt_provenance_where_available(self):
        # Skye receipt ideas: version/date/retrieval/scope ride along,
        # inside the hash; absent metadata stays None, never invented.
        r = AGENT.verify("synthetic-subsidiary-threshold-2027",
                         claimed_deadline="2027-05-31",
                         claimed_amount_usd=40000,
                         applicant_tags=["nonprofit",
                                         "subsidiary-75-employees"])
        self.assertEqual(r.verdict, "REFUTED")  # draft != current policy
        self.assertIn("draft-2028", r.source_version)
        self.assertEqual(r.source_date, "2026-12-15")
        self.assertEqual(r.retrieved_at, "2026-12-26T09:05:00+00:00")
        self.assertIn("under 50", r.listing_scope)
        self.assertIn("not in effect", r.listing_scope)
        payload = json.loads(r.to_json())
        for key in ("source_version", "source_date", "retrieved_at",
                    "listing_scope"):
            self.assertEqual(payload[key], getattr(r, key))
        # Listing without provenance: fields present but None.
        bare = AGENT.verify("synthetic-river-arts-2027",
                            applicant_tags=ARTS)
        self.assertIsNone(bare.source_version)
        self.assertIsNone(bare.source_date)
        self.assertIsNone(bare.retrieved_at)
        self.assertIsNone(bare.listing_scope)
        # Unknown grant: no provenance invented either.
        unknown = AGENT.verify("nope")
        self.assertIsNone(unknown.listing_scope)
        self.assertIsNone(unknown.retrieved_at)

    def test_grant_eval_set_all_pass(self):
        cases = json.loads((ROOT / "evals" / "grant_cases.json").read_text())
        self.assertEqual(len(cases), 16)
        report = run_grant_evals(ROOT / "evals" / "grant_cases.json",
                                 ROOT / "data" / "grants.json")
        self.assertEqual(report["passed"], 16)
        self.assertEqual(report["accuracy"], 1.0)


if __name__ == "__main__":
    unittest.main()
