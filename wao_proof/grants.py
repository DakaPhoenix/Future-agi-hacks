"""Grants mode: find grants, then try to refute them before trusting them.

WAO Proof Agent for Grants. Every listing is checked field by field --
deadline (published, matches the claim, not expired), eligibility
(applicant tags cover the required tags), amount (published, matches the
claim) -- and each check is recorded in the receipt as a refutation
attempt with its citation, not just a verdict (audit trail is the product).
Expired / mismatched / ineligible -> REFUTED. Missing data or unknown
grant -> UNSUPPORTED, flagged for a human, never invented around.

Stdlib only, synthetic corpus only, no secrets, no network.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timezone
from pathlib import Path

DEMO_TODAY = date(2026, 12, 26)  # fixed demo "today" so the demo reproduces


@dataclass
class Grant:
    id: str
    name: str
    funder: str
    source: str
    deadline: str | None
    amount_usd: int | None
    eligibility: list[str]
    topics: list[str]
    text: str


@dataclass
class RefutationAttempt:
    check: str            # deadline_published | deadline_matches_claim |
                          # deadline_not_expired | eligibility |
                          # amount_published | amount_matches_claim | grant_found
    claim: str            # what was claimed / assumed
    source_value: str     # what the cited source actually says
    citation: str         # source URL/id backing source_value
    outcome: str          # pass | fail | unsupported
    detail: str


@dataclass
class GrantReceipt:
    grant_id: str
    grant_name: str
    verdict: str          # SUPPORTED | REFUTED | UNSUPPORTED
    checked_on: str
    citations: list[str]
    refutation_attempts: list[RefutationAttempt]
    draft_checklist: list[str]
    trace: list[str]
    human_approval: str   # required | not_required
    created_at: str
    receipt_hash: str = ""

    def finalize(self) -> "GrantReceipt":
        payload = asdict(self)
        payload.pop("receipt_hash")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        self.receipt_hash = hashlib.sha256(canonical.encode()).hexdigest()
        return self

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


def load_grants(path: str | Path) -> list[Grant]:
    return [Grant(**d) for d in json.loads(Path(path).read_text())]


def find_grants(grants: list[Grant], topic: str | None = None,
                today: date = DEMO_TODAY,
                include_expired: bool = False) -> list[Grant]:
    """Find candidate grants by topic; expired ones excluded unless asked."""
    out = []
    for g in grants:
        if topic and topic.lower() not in [t.lower() for t in g.topics]:
            continue
        if not include_expired and g.deadline:
            if date.fromisoformat(g.deadline) < today:
                continue
        out.append(g)
    return out


def verify_grant(grant: Grant | None, *, claimed_deadline: str | None = None,
                 claimed_amount_usd: int | None = None,
                 applicant_tags: list[str] | None = None,
                 today: date = DEMO_TODAY,
                 now: datetime | None = None) -> GrantReceipt:
    attempts: list[RefutationAttempt] = []
    trace = ["plan: verify grant deadline, eligibility, amount with citations",
             "verifier: try to refute each field against the cited source"]
    if grant is None:
        attempts.append(RefutationAttempt(
            "grant_found", "grant exists in corpus", "no matching listing",
            "synthetic://grants", "unsupported",
            "No cited listing found; flagged, not invented."))
        return _receipt("", "", "UNSUPPORTED", today, [], attempts, [], trace, now)

    src = grant.source

    # --- deadline: published? matches claim? not expired? ---
    if not grant.deadline:
        attempts.append(RefutationAttempt(
            "deadline_published", "a deadline is published", "none published",
            src, "unsupported", "Source publishes no deadline."))
    else:
        attempts.append(RefutationAttempt(
            "deadline_published", "a deadline is published", grant.deadline,
            src, "pass", "Deadline cited from source."))
        if claimed_deadline is not None:
            ok = claimed_deadline == grant.deadline
            attempts.append(RefutationAttempt(
                "deadline_matches_claim", claimed_deadline, grant.deadline, src,
                "pass" if ok else "fail",
                "Claimed deadline matches source." if ok
                else "Claimed deadline does NOT match source."))
        expired = date.fromisoformat(grant.deadline) < today
        attempts.append(RefutationAttempt(
            "deadline_not_expired", f"open on {today.isoformat()}",
            grant.deadline, src, "fail" if expired else "pass",
            f"EXPIRED: deadline {grant.deadline} is before {today}."
            if expired else "Deadline is in the future."))

    # --- eligibility: applicant tags cover required tags? ---
    required = [t.lower() for t in grant.eligibility]
    if not required:
        attempts.append(RefutationAttempt(
            "eligibility", "eligibility is published", "none published", src,
            "unsupported", "Source publishes no eligibility criteria."))
    elif applicant_tags is None:
        attempts.append(RefutationAttempt(
            "eligibility", "applicant eligibility unknown",
            ", ".join(required), src, "unsupported",
            "Required tags cited; no applicant tags supplied to check."))
    else:
        have = {t.lower() for t in applicant_tags}
        missing = [t for t in required if t not in have]
        attempts.append(RefutationAttempt(
            "eligibility", ", ".join(sorted(have)), ", ".join(required), src,
            "fail" if missing else "pass",
            f"Applicant missing required: {', '.join(missing)}."
            if missing else "Applicant covers all required tags."))

    # --- amount: published? matches claim? ---
    if grant.amount_usd is None:
        attempts.append(RefutationAttempt(
            "amount_published", "an amount is published", "none published",
            src, "unsupported", "Source publishes no amount."))
    else:
        attempts.append(RefutationAttempt(
            "amount_published", "an amount is published",
            f"${grant.amount_usd:,}", src, "pass", "Amount cited from source."))
        if claimed_amount_usd is not None:
            ok = claimed_amount_usd == grant.amount_usd
            attempts.append(RefutationAttempt(
                "amount_matches_claim", f"${claimed_amount_usd:,}",
                f"${grant.amount_usd:,}", src, "pass" if ok else "fail",
                "Claimed amount matches source." if ok
                else "Claimed amount does NOT match source."))

    outcomes = {a.outcome for a in attempts}
    if "fail" in outcomes:
        verdict = "REFUTED"
    elif "unsupported" in outcomes:
        verdict = "UNSUPPORTED"
    else:
        verdict = "SUPPORTED"
    trace.append(f"verdict: {verdict} "
                 f"({sum(a.outcome=='pass' for a in attempts)} pass, "
                 f"{sum(a.outcome=='fail' for a in attempts)} fail, "
                 f"{sum(a.outcome=='unsupported' for a in attempts)} unsupported)")
    trace.append("gate: human approves before anything is submitted"
                 if verdict != "SUPPORTED" else
                 "gate: cited checks pass; human still approves submission")

    checklist = []
    if verdict == "SUPPORTED":
        checklist = [f"Confirm eligibility documents for: {', '.join(required)}",
                     f"Draft application before {grant.deadline}",
                     f"Budget plan for ${grant.amount_usd:,}",
                     "Human review + submit (agent never submits alone)"]
    return _receipt(grant.id, grant.name, verdict, today, [src],
                    attempts, checklist, trace, now)


def _receipt(gid, name, verdict, today, citations, attempts, checklist,
             trace, now) -> GrantReceipt:
    return GrantReceipt(
        grant_id=gid, grant_name=name, verdict=verdict,
        checked_on=today.isoformat(), citations=citations,
        refutation_attempts=attempts, draft_checklist=checklist, trace=trace,
        human_approval="required",  # grants: a human always approves
        created_at=(now or datetime.now(timezone.utc)).isoformat(),
    ).finalize()


class GrantAgent:
    def __init__(self, grants: list[Grant]):
        self.grants = grants

    @classmethod
    def from_file(cls, path: str | Path) -> "GrantAgent":
        return cls(load_grants(path))

    def get(self, grant_id: str) -> Grant | None:
        return next((g for g in self.grants if g.id == grant_id), None)

    def verify(self, grant_id: str, **kw) -> GrantReceipt:
        return verify_grant(self.get(grant_id), **kw)


def run_grant_evals(cases_path: str | Path, grants_path: str | Path) -> dict:
    agent = GrantAgent.from_file(grants_path)
    cases = json.loads(Path(cases_path).read_text())
    results = []
    for case in cases:
        kw = {k: case[k] for k in
              ("claimed_deadline", "claimed_amount_usd", "applicant_tags")
              if k in case}
        if "today" in case:
            kw["today"] = date.fromisoformat(case["today"])
        receipt = agent.verify(case["grant_id"], **kw)
        results.append({"id": case["id"], "expected": case["expected"],
                        "got": receipt.verdict,
                        "ok": receipt.verdict == case["expected"],
                        "receipt_hash": receipt.receipt_hash})
    passed = sum(r["ok"] for r in results)
    return {"total": len(results), "passed": passed,
            "accuracy": round(passed / len(results), 3) if results else 0.0,
            "results": results}
