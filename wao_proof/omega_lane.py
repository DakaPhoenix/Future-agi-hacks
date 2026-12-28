"""Omega lane: grants verification through a real Omega turn + checkpoints.

Honest scope (no secrets, keyless):
- A real Omega CLI turn runs with the built-in ``echo`` backend
  (``omega chat --backend echo --json``); its turn receipt
  (runId / traceId / content) is recorded verbatim. Echo does no
  reasoning -- it proves the Omega runtime path end to end.
- The verdict itself comes from the deterministic field-by-field
  verifier in ``grants.py``. No LLM claim is made for echo.
- The job is checkpointed step by step with a SHA-256 hash chain, so
  a run stopped halfway (``--stop-after``) resumes from the state
  file without redoing completed steps or duplicating side effects
  (there are none: verification is read-only, human approves).
- Arbitrary grant input: a JSON file (same fields as data/grants.json,
  one object) or a plain-text listing parsed for deadline / amount /
  eligibility tags. Missing fields stay missing -> UNSUPPORTED.

Switching to a real model later is one flag: ``--backend <vendor>``
with that vendor's key in the environment (never in the repo), and
Future AGI tracing keys FI_API_KEY / FI_SECRET_KEY likewise.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from dataclasses import asdict
from datetime import date
from pathlib import Path

from .grants import DEMO_TODAY, Grant, verify_grant

OMEGA_VERSION = "1.7.0"
STEPS = ["omega_turn", "extract", "verify", "receipt"]


def _hash(obj) -> str:
    canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


# ---------------------------------------------------------------- input
def parse_grant_input(path: str | Path) -> Grant:
    """Arbitrary input: .json object, or text listing with labelled fields."""
    text = Path(path).read_text()
    if Path(path).suffix == ".json":
        d = json.loads(text)
        return Grant(
            id=d.get("id", "user-supplied"), name=d.get("name", "User-supplied grant"),
            funder=d.get("funder", "unknown"), source=d.get("source", f"file://{Path(path).name}"),
            deadline=d.get("deadline"), amount_usd=d.get("amount_usd"),
            eligibility=list(d.get("eligibility", [])), topics=list(d.get("topics", [])),
            text=d.get("text", ""), source_as_of=d.get("source_as_of"),
            source_version=d.get("source_version"),
            retrieved_at=d.get("retrieved_at"),
            listing_scope=d.get("listing_scope"))
    deadline = re.search(r"deadline[:\s]+(\d{4}-\d{2}-\d{2})", text, re.I)
    amount = re.search(r"amount[:\s]+\$?([\d,]+)", text, re.I)
    elig = re.search(r"eligibility[:\s]+(.+)", text, re.I)
    name = re.search(r"name[:\s]+(.+)", text, re.I)
    source = re.search(r"source[:\s]+(\S+)", text, re.I)
    as_of = re.search(r"source_as_of[:\s]+(\d{4}-\d{2}-\d{2})", text, re.I)
    version = re.search(r"source_version[:\s]+(\S+)", text, re.I)
    retrieved = re.search(r"retrieved_at[:\s]+(\S+)", text, re.I)
    scope = re.search(r"listing_scope[:\s]+(.+)", text, re.I)
    return Grant(
        id="user-supplied",
        name=name.group(1).strip() if name else "User-supplied grant",
        funder="unknown",
        source=source.group(1).strip() if source else f"file://{Path(path).name}",
        deadline=deadline.group(1) if deadline else None,
        amount_usd=int(amount.group(1).replace(",", "")) if amount else None,
        eligibility=[t.strip() for t in elig.group(1).split(",")] if elig else [],
        topics=[], text=text.strip(),
        source_as_of=as_of.group(1) if as_of else None,
        source_version=version.group(1) if version else None,
        retrieved_at=retrieved.group(1) if retrieved else None,
        listing_scope=scope.group(1).strip() if scope else None)


# ---------------------------------------------------------------- omega
def omega_command() -> list[str] | None:
    if shutil.which("omega"):
        return ["omega"]
    if shutil.which("npx"):
        return ["npx", "-y", f"@future-agi/omega@{OMEGA_VERSION}"]
    return None


def run_omega_turn(prompt: str, backend: str = "echo",
                   cmd: list[str] | None = None, timeout: int = 120) -> dict:
    """One real Omega turn. Returns its receipt fields, or an honest
    unavailable record -- never a fabricated trace."""
    base = cmd or omega_command()
    if not base:
        return {"status": "unavailable", "reason": "omega CLI / npx not found",
                "backend": backend}
    try:
        proc = subprocess.run(base + ["chat", "--backend", backend, "--json"],
                              input=prompt, capture_output=True, text=True,
                              timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"status": "unavailable", "reason": type(e).__name__,
                "backend": backend}
    receipt = None
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                receipt = json.loads(line)
            except json.JSONDecodeError:
                pass
    if proc.returncode != 0 or not receipt:
        return {"status": "failed", "exit_code": proc.returncode,
                "backend": backend,
                "stderr_tail": proc.stderr.strip()[-300:]}
    return {"status": "ok", "backend": backend,
            "run_id": receipt.get("runId"), "trace_id": receipt.get("traceId"),
            "turn": receipt.get("turn"), "content": receipt.get("content"),
            "tool_calls": receipt.get("toolCalls", []),
            "note": "echo backend: runtime proof only, no model reasoning"
                    if backend == "echo" else "model turn via Omega"}


# ---------------------------------------------------------------- job
def run_job(grant: Grant, *, claimed_deadline=None, claimed_amount_usd=None,
            applicant_tags=None, today: date = DEMO_TODAY,
            checkpoint: str | Path | None = None, stop_after: int | None = None,
            use_omega: bool = True, backend: str = "echo",
            omega_cmd: list[str] | None = None) -> dict:
    """Checkpointed grants job. Re-running with the same checkpoint
    resumes: completed steps are loaded, not repeated, and the hash
    chain proves the resumed run continues the stopped one."""
    state: dict = {"grant_id": grant.id, "steps": {}, "chain": []}
    if checkpoint and Path(checkpoint).exists():
        state = json.loads(Path(checkpoint).read_text())
        if state.get("grant_id") != grant.id:
            raise ValueError("checkpoint is for a different grant")
    done = state["steps"]

    def record(step: str, payload) -> None:
        prev = state["chain"][-1]["hash"] if state["chain"] else "genesis"
        entry = {"step": step, "prev": prev,
                 "hash": _hash({"prev": prev, "step": step, "payload": payload})}
        state["chain"].append(entry)
        done[step] = payload
        if checkpoint:
            Path(checkpoint).write_text(json.dumps(state, indent=2))

    def stopped() -> bool:
        return stop_after is not None and len(done) >= stop_after \
            and len(done) < len(STEPS)

    if "omega_turn" not in done:
        prompt = (f"WAO grants job: verify grant '{grant.name}' ({grant.id}) "
                  f"field by field (deadline, eligibility, amount) against "
                  f"{grant.source}; verdict must cite sources; human approves.")
        record("omega_turn", run_omega_turn(prompt, backend, omega_cmd)
               if use_omega else {"status": "skipped", "backend": backend})
    if stopped():
        return _result(state, complete=False)
    if "extract" not in done:
        record("extract", asdict(grant))
    if stopped():
        return _result(state, complete=False)
    if "verify" not in done:
        receipt = verify_grant(grant, claimed_deadline=claimed_deadline,
                               claimed_amount_usd=claimed_amount_usd,
                               applicant_tags=applicant_tags, today=today)
        record("verify", json.loads(receipt.to_json()))
    if stopped():
        return _result(state, complete=False)
    if "receipt" not in done:
        record("receipt", {
            "verdict": done["verify"]["verdict"],
            "grant_receipt_hash": done["verify"]["receipt_hash"],
            "omega_run_id": done["omega_turn"].get("run_id"),
            "omega_trace_id": done["omega_turn"].get("trace_id"),
            "human_approval": "required"})
    return _result(state, complete=True)


def _result(state: dict, complete: bool) -> dict:
    return {"complete": complete,
            "steps_done": [c["step"] for c in state["chain"]],
            "checkpoint_chain": state["chain"],
            "omega_turn": state["steps"].get("omega_turn"),
            "grant_receipt": state["steps"].get("verify"),
            "final": state["steps"].get("receipt")}
