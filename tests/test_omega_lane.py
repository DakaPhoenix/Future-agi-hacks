import json
import tempfile
import unittest
from pathlib import Path

from wao_proof.omega_lane import parse_grant_input, run_job, run_omega_turn

ROOT = Path(__file__).resolve().parent.parent
FAKE_OMEGA = ["python3", "-c",
              "import sys,json; p=sys.stdin.read(); "
              "print(json.dumps({'turn':1,'runId':'run_test',"
              "'traceId':'trace_test','content':'Echo: '+p,'toolCalls':[]}))"]


class TestOmegaLane(unittest.TestCase):
    def test_parse_json_and_text(self):
        g = parse_grant_input(ROOT / "examples/unseen-grant.json")
        self.assertEqual((g.deadline, g.amount_usd), ("2027-06-01", 10000))
        t = parse_grant_input(ROOT / "examples/unseen-grant.txt")
        self.assertEqual((t.deadline, t.amount_usd, t.eligibility),
                         ("2027-07-01", 5000, ["nonprofit", "arts"]))

    def test_omega_turn_receipt_parsed(self):
        r = run_omega_turn("hello", cmd=FAKE_OMEGA)
        self.assertEqual((r["status"], r["run_id"]), ("ok", "run_test"))

    def test_omega_unavailable_is_honest(self):
        r = run_omega_turn("hello", cmd=["/nonexistent/omega"])
        self.assertEqual(r["status"], "unavailable")

    def test_checkpoint_stop_and_resume(self):
        grant = parse_grant_input(ROOT / "examples/unseen-grant.json")
        with tempfile.TemporaryDirectory() as d:
            ck = Path(d) / "state.json"
            kw = dict(claimed_deadline="2027-06-01", claimed_amount_usd=10000,
                      applicant_tags=["nonprofit"], checkpoint=ck,
                      omega_cmd=FAKE_OMEGA)
            first = run_job(grant, stop_after=2, **kw)
            self.assertFalse(first["complete"])
            self.assertEqual(first["steps_done"], ["omega_turn", "extract"])
            resumed = run_job(grant, **kw)
            self.assertTrue(resumed["complete"])
            self.assertEqual(resumed["steps_done"],
                             ["omega_turn", "extract", "verify", "receipt"])
            # resumed run continues the same chain / same Omega run
            self.assertEqual(resumed["checkpoint_chain"][:2],
                             first["checkpoint_chain"])
            self.assertEqual(resumed["omega_turn"]["run_id"], "run_test")
            self.assertEqual(resumed["grant_receipt"]["verdict"], "SUPPORTED")
            self.assertEqual(resumed["final"]["human_approval"], "required")
            # rerun is idempotent: no duplicate steps
            again = run_job(grant, **kw)
            self.assertEqual(len(again["checkpoint_chain"]), 4)

    def test_expired_unseen_input_refuted(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "g.json"
            p.write_text(json.dumps(
                {"id": "x", "name": "Old", "source": "https://example.org",
                 "deadline": "2020-01-01", "amount_usd": 1,
                 "eligibility": ["nonprofit"]}))
            r = run_job(parse_grant_input(p), applicant_tags=["nonprofit"],
                        omega_cmd=FAKE_OMEGA)
            self.assertEqual(r["grant_receipt"]["verdict"], "REFUTED")


if __name__ == "__main__":
    unittest.main()
