"""WAO Proof Agent: claim -> retrieve evidence -> verifier refutes -> receipt.

Stdlib only, synthetic/public data only, no secrets. Deterministic so the
live demo and evals reproduce exactly. Unsupported claims are flagged,
never invented around.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path

STOP = {"the","a","an","is","are","was","were","of","to","in","on","for","and",
        "or","with","by","at","from","it","its","this","that","be","as","has",
        "have","had","will","can","per","than","then","so","if","but","not","no"}
ANTONYMS = [("enabled","disabled"),("open","closed"),("allowed","blocked"),
            ("online","offline"),("pass","fail"),("passed","failed"),
            ("present","absent"),("up","down"),("true","false"),
            ("available","unavailable"),("active","inactive"),
            ("approved","rejected"),("public","private")]
NEGATIONS = {"not","no","never","without","cannot","isn't","aren't","doesn't"}


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP}


def numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


@dataclass
class Evidence:
    source: str
    text: str


@dataclass
class Citation:
    source: str
    overlap: float
    stance: str  # supports | refutes | neutral


@dataclass
class Receipt:
    claim: str
    verdict: str  # SUPPORTED | REFUTED | UNSUPPORTED
    confidence: float
    citations: list[Citation]
    trace: list[str]
    human_approval: str  # not_required | required
    created_at: str
    receipt_hash: str = ""

    def finalize(self) -> "Receipt":
        payload = asdict(self)
        payload.pop("receipt_hash")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        self.receipt_hash = hashlib.sha256(canonical.encode()).hexdigest()
        return self

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


def _stance(claim: str, ev: Evidence) -> tuple[float, str]:
    ct, et = tokens(claim), tokens(ev.text)
    if not ct:
        return 0.0, "neutral"
    overlap = len(ct & et) / len(ct)
    # Numeric mismatch on a well-matching source = refutation.
    cn, en = numbers(claim), numbers(ev.text)
    if overlap >= 0.4 and cn and en and not cn.issubset(en):
        return overlap, "refutes"
    # Antonym flip between claim and evidence = refutation.
    for a, b in ANTONYMS:
        if (a in ct and b in et) or (b in ct and a in et):
            if overlap >= 0.3:
                return overlap, "refutes"
    # Negation refutes only when it negates a claim term (eval-19 fix:
    # "synthetic data only, never private files" must not refute a claim
    # about synthetic data — "never" negates "private", not the claim).
    ev_words = re.findall(r"[a-z']+", ev.text.lower())
    claim_words = re.findall(r"[a-z']+", claim.lower())
    if overlap >= 0.5 and not (NEGATIONS & set(claim_words)):
        for i, w in enumerate(ev_words[:-1]):
            if w in NEGATIONS:
                nxt = ev_words[i + 1]
                if any(nxt[:5] == c[:5] for c in ct if len(c) >= 4):
                    return overlap, "refutes"
    if overlap >= 0.5:
        return overlap, "supports"
    return overlap, "neutral"


def verify(claim: str, evidence: list[Evidence],
           now: datetime | None = None) -> Receipt:
    trace = [f"plan: verify claim against {len(evidence)} evidence item(s)",
             "retrieve: keyword-rank evidence by claim-token overlap",
             "verifier: try to refute (numeric mismatch, antonym flip, negation)"]
    scored = []
    for ev in evidence:
        overlap, stance = _stance(claim, ev)
        scored.append(Citation(ev.source, round(overlap, 3), stance))
    scored.sort(key=lambda c: c.overlap, reverse=True)
    refutes = [c for c in scored if c.stance == "refutes"]
    supports = [c for c in scored if c.stance == "supports"]
    if refutes and (not supports or refutes[0].overlap >= supports[0].overlap):
        verdict, conf = "REFUTED", refutes[0].overlap
    elif supports:
        verdict, conf = "SUPPORTED", supports[0].overlap
    else:
        verdict, conf = "UNSUPPORTED", (scored[0].overlap if scored else 0.0)
    trace.append(f"verdict: {verdict} (best overlap {conf:.2f})")
    trace.append("gate: citation-required — no support means flag, don't ship"
                 if verdict != "SUPPORTED" else "gate: cited support found")
    return Receipt(
        claim=claim, verdict=verdict, confidence=round(conf, 3),
        citations=scored, trace=trace,
        human_approval="not_required" if verdict == "SUPPORTED" else "required",
        created_at=(now or datetime.now(timezone.utc)).isoformat(),
    ).finalize()


class ProofAgent:
    """Retrieves from a synthetic corpus, then verifies with citations."""

    def __init__(self, corpus: list[Evidence]):
        self.corpus = corpus

    @classmethod
    def from_file(cls, path: str | Path) -> "ProofAgent":
        data = json.loads(Path(path).read_text())
        return cls([Evidence(d["source"], d["text"]) for d in data])

    def run(self, claim: str, top_k: int = 3) -> Receipt:
        ct = tokens(claim)
        ranked = sorted(self.corpus,
                        key=lambda e: len(ct & tokens(e.text)), reverse=True)
        return verify(claim, ranked[:top_k])


def run_evals(cases_path: str | Path) -> dict:
    cases = json.loads(Path(cases_path).read_text())
    results = []
    for case in cases:
        ev = [Evidence(e["source"], e["text"]) for e in case["evidence"]]
        receipt = verify(case["claim"], ev)
        results.append({"id": case["id"], "expected": case["expected"],
                        "got": receipt.verdict,
                        "ok": receipt.verdict == case["expected"],
                        "receipt_hash": receipt.receipt_hash})
    passed = sum(r["ok"] for r in results)
    return {"total": len(results), "passed": passed,
            "accuracy": round(passed / len(results), 3) if results else 0.0,
            "results": results}
