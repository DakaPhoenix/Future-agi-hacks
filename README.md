# WAO Proof Agent

**AI agents hallucinate. This one has to show its receipts.**

WAO Proof Agent checks an agent's claim before it ships. It retrieves
evidence, a verifier actively tries to *refute* the claim (numeric mismatch,
antonym flip, negation), unsupported claims are flagged for human approval
instead of invented around, and every run emits a hashed receipt: claim,
citations with sources, trace steps, verdict, and a SHA-256 receipt hash.
Mutual checking — symbiosis, not one-way inspection.

Built for Future AGI Hacks by team **WAO Skunks**. Synthetic/public data
only; no secrets, no private files, no network calls in the MVP core.

## Setup

Requires Python 3.10+. No dependencies (stdlib only).

```bash
git clone <repo-url>
cd <repo>
python3 -m unittest discover -s tests -v   # tests
python3 -m wao_proof eval                  # 20-case synthetic eval set
```

## Live demo

```bash
# True claim -> SUPPORTED with citations
python3 -m wao_proof verify "The synthetic gateway timeout is 30 seconds"

# Planted false claim -> REFUTED, human approval required
python3 -m wao_proof verify "The synthetic gateway timeout is 45 seconds"

# No evidence -> UNSUPPORTED, flagged, never invented
python3 -m wao_proof verify "The team leader approved the final track choice"
```

Each run prints the full receipt JSON, including the trace
(plan → retrieve → verifier refutation attempt → verdict → citation gate).

## How it doesn't hallucinate

- **Citation-required gate:** a claim is `SUPPORTED` only with cited evidence
  above the overlap threshold. No citation, no ship.
- **Verifier tries to refute first:** numeric mismatches, antonym flips
  (enabled/disabled, open/closed, public/private…), and negations flip the
  verdict to `REFUTED`.
- **Unsupported means flagged:** missing evidence yields `UNSUPPORTED` +
  `human_approval: required` — the agent says "I don't have proof" instead
  of making something up.
- **Receipts:** every verdict is hashed (SHA-256 over canonical JSON) so a
  run can be re-checked byte-for-byte.

## Evals

`evals/cases.json` holds 20 synthetic cases (8 supported, 7 refuted,
5 unsupported). `python3 -m wao_proof eval` reports accuracy and per-case
receipt hashes. Current result: **20/20 (accuracy 1.0)** on the synthetic set.

> Next: wire Future AGI tracing + evals around `verify()` (trace of one full
> run, eval scores, and one fix the eval forced — eval-19 caught negation
> handling refuting a true claim, so negation now refutes only when it
> negates a claim term). Keys go in `.env`,
> never in the repo.

## Layout

```
wao_proof/agent.py    verifier, receipt, retrieval agent, eval runner
wao_proof/__main__.py CLI (verify / eval)
data/corpus.json      synthetic evidence corpus
evals/cases.json      20 synthetic eval cases
tests/test_agent.py   unittest suite
```
