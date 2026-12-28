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

## Grants mode — WAO Proof Agent for Grants

Finds grants, then tries to *refute* each one before trusting it. Deadline
(published? matches the claim? not expired?), eligibility (applicant tags
cover the required tags?), and amount (published? matches the claim?) are
checked field by field against the cited source. The receipt shows every
**refutation attempt** — check, claim, source value, citation, outcome —
not just the verdict: the audit trail is the product. Expired, mismatched,
or ineligible grants are `REFUTED`; missing data is `UNSUPPORTED` and
flagged, never invented. A human always approves before anything is
submitted; a supported grant comes with a draft checklist. Synthetic
corpus (`data/grants.json`: current + planted expired + missing-data
listings), fixed demo date 2026-12-26 so the demo reproduces exactly.

```bash
# Demo: true grant SUPPORTED, planted expired grant REFUTED (EXPIRED check)
python3 -m wao_proof grants demo

# Find current grants by topic (expired excluded)
python3 -m wao_proof grants list --topic ai

# Verify one grant against claimed deadline / amount / applicant tags
python3 -m wao_proof grants verify synthetic-river-arts-2027 \
  --deadline 2027-03-15 --amount 25000 --tags nonprofit,arts,california

python3 -m wao_proof grants eval   # 16-case grant eval set
```

Grant receipts also carry provenance where the listing states it
(Skye's receipt ideas): `source_version`, `source_date` (as-of date),
`retrieved_at`, and `listing_scope` (who/what the listing covers) --
inside the hashed payload, `None` when unstated, never invented.

Grant evals: `evals/grant_cases.json`, 16 synthetic cases (supported,
expired, amount/deadline mismatch, ineligible, missing-data, unknown),
including 4 labelled entailment traps (grant-13..16): a real-like grant
with one subtly altered field (transposed deadline digits), an
out-of-date source whose fields all match but whose `source_as_of` is
stale (>365 days, so it does not entail current terms -> `UNSUPPORTED`),
an accurate source whose eligibility scope (`california-based`)
does not cover the applicant (`california-serving`), and a draft
future policy raising a subsidiary threshold (under 50 -> under 100
employees) that does not entail current eligibility for a
75-employee subsidiary. Each entailment case pins the exact check
that must catch it.
Current result: **16/16 (accuracy 1.0)**.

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
wao_proof/grants.py   grants mode: find + field-by-field refutation receipts
wao_proof/__main__.py CLI (verify / eval / grants list|verify|demo|eval)
data/corpus.json      synthetic evidence corpus
data/grants.json      synthetic grants corpus (current + expired + missing)
evals/cases.json      20 synthetic eval cases
evals/grant_cases.json 16 synthetic grant eval cases (incl. 4 entailment)
tests/                unittest suites (22 tests)
wao_proof/omega_lane.py Omega lane: real Omega turn + checkpoint/resume
omega/                Omega scaffold (omega init, echo model) + real tool
examples/             unseen-input grant examples (json + txt)
```

## Omega lane — Track 1 (Real business problems)

Confirmed lane: Omega in our submission/demo code; Greg owns Future AGI
tracing/Observe proof. Minimal real integration, keyless:

- `omega/` was scaffolded with the real CLI:
  `npx -y @future-agi/omega@1.7.0 init omega --model echo --name "WAO Proof Agent"`.
  `omega validate` passes; `npm install && npm run typecheck && npm start`
  runs the echo agent through `@future-agi/omega-core`. In `omega/tools.ts`,
  `quote_sources` is a real tool: it executes the Python grants verifier
  and returns its cited receipt (the other scaffold tools remain labelled
  stubs).
- Python job runs one real Omega turn (`omega chat --backend echo --json`,
  or the pinned npx fallback) and records its runId/traceId receipt.
  **Echo does no reasoning** — it proves the Omega runtime path; the verdict
  is the deterministic verifier's. A real model is `--backend <vendor>`
  with that vendor's key in the environment only.
- Arbitrary unseen input (JSON or labelled text), checkpointed steps
  `omega_turn -> extract -> verify -> receipt` with a SHA-256 hash chain.
  Stop halfway, rerun with the same checkpoint, and it resumes without
  repeating steps or duplicating side effects (read-only; human approves).

```bash
# stop after 2 steps (exit 2), then resume to completion
python3 -m wao_proof omega verify --input examples/unseen-grant.json \
  --deadline 2027-06-01 --amount 10000 --tags nonprofit \
  --checkpoint /tmp/wao.checkpoint.json --stop-after 2
python3 -m wao_proof omega verify --input examples/unseen-grant.json \
  --deadline 2027-06-01 --amount 10000 --tags nonprofit \
  --checkpoint /tmp/wao.checkpoint.json
```

Requires Node 22.18+ for Omega; Python core stays stdlib-only.
Future AGI tracing keys (`FI_API_KEY`/`FI_SECRET_KEY`) go in `.env` only,
never in the repo — that wiring is Greg's tracing lane.
