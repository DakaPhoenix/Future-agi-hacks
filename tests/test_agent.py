import json
import unittest
from pathlib import Path

from wao_proof import Evidence, ProofAgent, run_evals, verify

ROOT = Path(__file__).resolve().parent.parent


class TestVerifier(unittest.TestCase):
    def test_supported_claim_cited(self):
        r = verify("The synthetic gateway timeout is 30 seconds",
                   [Evidence("synthetic://cfg",
                             "The synthetic gateway timeout is 30 seconds.")])
        self.assertEqual(r.verdict, "SUPPORTED")
        self.assertEqual(r.human_approval, "not_required")
        self.assertEqual(r.citations[0].stance, "supports")
        self.assertEqual(len(r.receipt_hash), 64)

    def test_numeric_mismatch_refuted(self):
        r = verify("The synthetic gateway timeout is 45 seconds",
                   [Evidence("synthetic://cfg",
                             "The synthetic gateway timeout is 30 seconds.")])
        self.assertEqual(r.verdict, "REFUTED")
        self.assertEqual(r.human_approval, "required")

    def test_antonym_refuted(self):
        r = verify("The synthetic cache is enabled by default",
                   [Evidence("synthetic://cfg",
                             "The synthetic cache is disabled by default.")])
        self.assertEqual(r.verdict, "REFUTED")

    def test_unsupported_flagged_not_invented(self):
        r = verify("The moon base cafeteria serves soup on Fridays",
                   [Evidence("synthetic://cfg",
                             "The synthetic gateway timeout is 30 seconds.")])
        self.assertEqual(r.verdict, "UNSUPPORTED")
        self.assertEqual(r.human_approval, "required")

    def test_no_evidence_unsupported(self):
        self.assertEqual(verify("Anything at all", []).verdict, "UNSUPPORTED")

    def test_receipt_hash_deterministic(self):
        from datetime import datetime, timezone
        now = datetime(2026, 12, 26, tzinfo=timezone.utc)
        ev = [Evidence("synthetic://cfg", "The demo queue is open.")]
        a = verify("The demo queue is open", ev, now=now)
        b = verify("The demo queue is open", ev, now=now)
        self.assertEqual(a.receipt_hash, b.receipt_hash)

    def test_agent_retrieves_from_corpus(self):
        agent = ProofAgent.from_file(ROOT / "data" / "corpus.json")
        self.assertEqual(
            agent.run("The synthetic gateway timeout is 30 seconds").verdict,
            "SUPPORTED")
        self.assertEqual(
            agent.run("The team leader approved the final track").verdict,
            "UNSUPPORTED")

    def test_eval_set_20_cases_all_pass(self):
        cases = json.loads((ROOT / "evals" / "cases.json").read_text())
        self.assertEqual(len(cases), 20)
        report = run_evals(ROOT / "evals" / "cases.json")
        self.assertEqual(report["passed"], 20)
        self.assertEqual(report["accuracy"], 1.0)


if __name__ == "__main__":
    unittest.main()
