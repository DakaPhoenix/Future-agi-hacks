"""CLI: python -m wao_proof verify "claim" | eval"""
import argparse
import json
from pathlib import Path

from .agent import ProofAgent, run_evals

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(prog="wao_proof")
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="verify one claim against the synthetic corpus")
    v.add_argument("claim")
    sub.add_parser("eval", help="run the 20-case synthetic eval set")
    args = parser.parse_args()
    if args.cmd == "verify":
        agent = ProofAgent.from_file(ROOT / "data" / "corpus.json")
        print(agent.run(args.claim).to_json())
        return 0
    report = run_evals(ROOT / "evals" / "cases.json")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
