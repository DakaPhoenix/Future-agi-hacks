"""CLI: python -m wao_proof verify "claim" | eval | grants ..."""
import argparse
import json
from datetime import date
from pathlib import Path

from .agent import ProofAgent, run_evals
from .grants import DEMO_TODAY, GrantAgent, find_grants, run_grant_evals
from .omega_lane import parse_grant_input, run_job

ROOT = Path(__file__).resolve().parent.parent
GRANTS = ROOT / "data" / "grants.json"


def main() -> int:
    parser = argparse.ArgumentParser(prog="wao_proof")
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="verify one claim against the synthetic corpus")
    v.add_argument("claim")
    sub.add_parser("eval", help="run the 20-case synthetic eval set")
    g = sub.add_parser("grants", help="grants mode: list / verify / demo / eval")
    gsub = g.add_subparsers(dest="gcmd", required=True)
    gl = gsub.add_parser("list", help="find grants (expired excluded)")
    gl.add_argument("--topic")
    gl.add_argument("--include-expired", action="store_true")
    gv = gsub.add_parser("verify", help="verify one grant with citations")
    gv.add_argument("grant_id")
    gv.add_argument("--deadline", help="claimed deadline YYYY-MM-DD")
    gv.add_argument("--amount", type=int, help="claimed amount USD")
    gv.add_argument("--tags", help="applicant tags, comma-separated")
    gv.add_argument("--today", help="check date YYYY-MM-DD (demo default)")
    gsub.add_parser("demo", help="true grant passes, planted expired grant caught")
    gsub.add_parser("eval", help="run the 16-case grant eval set")
    o = sub.add_parser("omega", help="Omega lane: checkpointed grants job")
    osub = o.add_subparsers(dest="ocmd", required=True)
    ov = osub.add_parser("verify", help="verify arbitrary grant input via Omega turn")
    ov.add_argument("--input", required=True, help="grant .json or .txt listing")
    ov.add_argument("--deadline"); ov.add_argument("--amount", type=int)
    ov.add_argument("--tags"); ov.add_argument("--today")
    ov.add_argument("--checkpoint", help="state file; rerun to resume")
    ov.add_argument("--stop-after", type=int, help="stop after N steps (resume demo)")
    ov.add_argument("--backend", default="echo")
    ov.add_argument("--no-omega", action="store_true")
    args = parser.parse_args()

    if args.cmd == "verify":
        agent = ProofAgent.from_file(ROOT / "data" / "corpus.json")
        print(agent.run(args.claim).to_json())
        return 0
    if args.cmd == "eval":
        report = run_evals(ROOT / "evals" / "cases.json")
        print(json.dumps(report, indent=2))
        return 0 if report["passed"] == report["total"] else 1

    if args.cmd == "omega":
        grant = parse_grant_input(args.input)
        result = run_job(
            grant, claimed_deadline=args.deadline,
            claimed_amount_usd=args.amount,
            applicant_tags=args.tags.split(",") if args.tags else None,
            today=date.fromisoformat(args.today) if args.today else DEMO_TODAY,
            checkpoint=args.checkpoint, stop_after=args.stop_after,
            use_omega=not args.no_omega, backend=args.backend)
        print(json.dumps(result, indent=2))
        return 0 if result["complete"] else 2
    agent = GrantAgent.from_file(GRANTS)
    if args.gcmd == "list":
        found = find_grants(agent.grants, topic=args.topic,
                            include_expired=args.include_expired)
        print(json.dumps([{"id": x.id, "name": x.name,
                           "deadline": x.deadline,
                           "amount_usd": x.amount_usd,
                           "source": x.source} for x in found], indent=2))
        return 0
    if args.gcmd == "verify":
        receipt = agent.verify(
            args.grant_id, claimed_deadline=args.deadline,
            claimed_amount_usd=args.amount,
            applicant_tags=args.tags.split(",") if args.tags else None,
            today=date.fromisoformat(args.today) if args.today else DEMO_TODAY)
        print(receipt.to_json())
        return 0
    if args.gcmd == "demo":
        true = agent.verify("synthetic-river-arts-2027",
                            claimed_deadline="2027-03-15",
                            claimed_amount_usd=25000,
                            applicant_tags=["nonprofit", "arts", "california"])
        expired = agent.verify("synthetic-river-arts-2025-expired",
                               claimed_deadline="2025-03-15",
                               claimed_amount_usd=20000,
                               applicant_tags=["nonprofit", "arts", "california"])
        print(json.dumps({"true_grant": json.loads(true.to_json()),
                          "planted_expired_grant":
                              json.loads(expired.to_json())}, indent=2))
        return 0 if (true.verdict, expired.verdict) == ("SUPPORTED", "REFUTED") else 1
    report = run_grant_evals(ROOT / "evals" / "grant_cases.json", GRANTS)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
