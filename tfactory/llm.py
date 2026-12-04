"""LLM client: Claude Sonnet 5.5 with a hard spend cap, a call ledger and record/replay.

* Model: claude-sonnet-5-5 (declared in docs/TECHNICAL.md).
* Spend cap: TFACTORY_BUDGET_USD (default 65), one overall limit that counts everything already spent:
  the pipeline's own calls (evidence/llm_ledger.jsonl) plus the solver-agent runs
  (evidence/solver_ledger.jsonl). Before every live call the worst-case cost of that call (estimated
  input + the full max_tokens of output) is added to the running total; if that would pass the cap the
  call is refused. `tfactory agent-run` does the same with its per-attempt budget times the attempts.
  This is a client-side guard; set a spend limit on the key's workspace in the Anthropic Console too.
* Ledger: evidence/llm_ledger.jsonl, one line per live call (no prompts, no keys).
* Record/replay: responses are cached in llm_cache/ keyed by the full request. Modes via
  TFACTORY_LLM_MODE: auto (default: cache hit else live), live (always call), replay
  (cache only, never call, so judges can re-run the pipeline without a key).
* Replay is strict: a request is answered only by the response recorded for exactly that request
  (same model, prompt, max_tokens and effort). A miss stops the run with ReplayMiss. The old
  lenient behaviour (answer with the most recent response recorded for the same step label) is
  available only on explicit opt-in (TFACTORY_REPLAY_FALLBACK=1 or `tfactory --replay-fallback`);
  every fallback is counted in STATS and printed, and the run summary records the count.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import config

MODEL = config.DEFAULT_MODEL

# Claude Sonnet 5.5 list prices, USD per million tokens (claude-api reference, 2026-11).
PRICE_INPUT = 2.00
PRICE_OUTPUT = 10.00  # thinking tokens are billed as output
PRICE_CACHE_READ = 0.10
PRICE_CACHE_WRITE = 2.50  # conservative (1.25x input); prompt caching is not used

LEDGER = config.ROOT / "evidence" / "llm_ledger.jsonl"
SOLVER_LEDGER = config.ROOT / "evidence" / "solver_ledger.jsonl"
CACHE_DIR = config.ROOT / "llm_cache"
DEFAULT_BUDGET_USD = 65.0  # overall limit, including what was already spent


class BudgetExceeded(RuntimeError):
    pass


class LLMRefusal(RuntimeError):
    pass


class LLMTruncated(RuntimeError):
    pass


class ReplayMiss(RuntimeError):
    pass


# Where every request of this process was answered from: live API call, exact cache hit, or step-label fallback.
STATS = {"live": 0, "cache": 0, "fallback": 0, "fallback_steps": []}
CALLS: list[dict] = []


def replay_fallback_allowed() -> bool:
    return os.environ.get("TFACTORY_REPLAY_FALLBACK", "") == "1"


def _note(purpose: str, key: str, source: str) -> None:
    STATS[source] += 1
    if source == "fallback":
        STATS["fallback_steps"].append(purpose)
    CALLS.append({"purpose": purpose, "request": key, "source": source})


@dataclass
class LLMResult:
    text: str
    cached: bool
    cost_usd: float
    input_tokens: int = 0
    output_tokens: int = 0


def budget_usd() -> float:
    return float(os.environ.get("TFACTORY_BUDGET_USD", str(DEFAULT_BUDGET_USD)))


def _sum_ledger(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = 0.0
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            total += json.loads(line).get("cost_usd", 0.0)
    return round(total, 6)


def spent_usd() -> float:
    """Spent on the pipeline's own calls (the call ledger)."""
    return _sum_ledger(LEDGER)


def solver_spent_usd() -> float:
    """Spent on solver-agent runs (`tfactory agent-run`), which are billed outside the call ledger."""
    return _sum_ledger(SOLVER_LEDGER)


def total_spent_usd() -> float:
    return round(spent_usd() + solver_spent_usd(), 6)


def record_solver_spend(purpose: str, cost_usd: float) -> None:
    SOLVER_LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with SOLVER_LEDGER.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "purpose": purpose,
                             "cost_usd": round(cost_usd, 6)}) + "\n")


def check_budget(purpose: str, worst_case_usd: float) -> None:
    """Refuse work whose worst-case cost would take the total (pipeline + solver runs) past the overall cap."""
    spent, cap = total_spent_usd(), budget_usd()
    if spent + worst_case_usd > cap:
        raise BudgetExceeded(
            f"refusing '{purpose}': spent ${spent:.2f} (pipeline ${spent_usd():.2f} + solver runs "
            f"${solver_spent_usd():.2f}) + worst case ${worst_case_usd:.2f} would pass the ${cap:.2f} cap"
        )


def cost_of(usage) -> float:
    return (
        (getattr(usage, "input_tokens", 0) or 0) * PRICE_INPUT
        + (getattr(usage, "output_tokens", 0) or 0) * PRICE_OUTPUT
        + (getattr(usage, "cache_read_input_tokens", 0) or 0) * PRICE_CACHE_READ
        + (getattr(usage, "cache_creation_input_tokens", 0) or 0) * PRICE_CACHE_WRITE
    ) / 1_000_000


def _worst_case(system: str, user: str, max_tokens: int) -> float:
    est_input = (len(system) + len(user)) / 2.5  # deliberately pessimistic chars-per-token
    return (est_input * PRICE_INPUT + max_tokens * PRICE_OUTPUT) / 1_000_000


def _key(purpose: str, system: str, user: str, max_tokens: int, effort: str) -> str:
    blob = json.dumps([MODEL, system, user, max_tokens, effort], ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]


def _recorded_for_purpose(purpose: str) -> Path | None:
    """Cache file of the most recent live call with this purpose, according to the ledger."""
    if not LEDGER.exists():
        return None
    found = None
    for line in LEDGER.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        if entry.get("purpose") == purpose and (CACHE_DIR / f"{entry.get('request')}.json").exists():
            found = CACHE_DIR / f"{entry['request']}.json"
    return found


def _client():
    import anthropic

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set (environment variable or gitignored .env)")
    return anthropic.Anthropic(max_retries=3, timeout=900.0)


def complete(
    purpose: str,
    system: str,
    user: str,
    *,
    max_tokens: int = 16000,
    effort: str = "medium",
) -> LLMResult:
    """One Claude call with budget guard, ledger and record/replay."""
    mode = os.environ.get("TFACTORY_LLM_MODE", "auto")
    key = _key(purpose, system, user, max_tokens, effort)
    cache_file = CACHE_DIR / f"{key}.json"

    if mode != "live" and cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        _note(purpose, key, "cache")
        return LLMResult(data["text"], True, 0.0, data.get("input_tokens", 0), data.get("output_tokens", 0))
    if mode == "replay":
        fallback = _recorded_for_purpose(purpose) if replay_fallback_allowed() else None
        if fallback is not None:
            print(f"[replay] FALLBACK for '{purpose}': the exact request is not recorded; using the response recorded "
                  f"for the same step label (opt-in, not an exact reproduction)", file=sys.stderr, flush=True)
            data = json.loads(fallback.read_text(encoding="utf-8"))
            _note(purpose, key, "fallback")
            return LLMResult(data["text"], True, 0.0, data.get("input_tokens", 0), data.get("output_tokens", 0))
        raise ReplayMiss(
            f"strict replay: no response recorded for exactly this request of step '{purpose}' (request {key}). "
            "Either the inputs differ from the recorded run, or the run was recorded with other prompts. "
            "Run with a key (TFACTORY_LLM_MODE=auto) or, to accept the step-label fallback, set TFACTORY_REPLAY_FALLBACK=1."
        )

    check_budget(f"call '{purpose}'", _worst_case(system, user, max_tokens))

    client = _client()
    started = time.time()
    with client.messages.stream(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort},
    ) as stream:
        message = stream.get_final_message()

    cost = cost_of(message.usage)
    _note(purpose, key, "live")
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(
            json.dumps(
                {
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "purpose": purpose,
                    "model": MODEL,
                    "effort": effort,
                    "input_tokens": message.usage.input_tokens,
                    "output_tokens": message.usage.output_tokens,
                    "cost_usd": round(cost, 6),
                    "seconds": round(time.time() - started, 1),
                    "stop_reason": message.stop_reason,
                    "request": key,
                }
            )
            + "\n"
        )

    if message.stop_reason == "refusal":
        raise LLMRefusal(f"model refused '{purpose}'")
    if message.stop_reason == "max_tokens":
        raise LLMTruncated(f"'{purpose}' hit max_tokens={max_tokens}; raise it or shorten the task")

    text = "".join(b.text for b in message.content if b.type == "text")
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file.write_text(
        json.dumps(
            {
                "purpose": purpose,
                "model": MODEL,
                "text": text,
                "input_tokens": message.usage.input_tokens,
                "output_tokens": message.usage.output_tokens,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return LLMResult(text, False, cost, message.usage.input_tokens, message.usage.output_tokens)


def extract_json(text: str):
    """Parse the JSON answer in a model reply that may also contain prose, code fences and code.

    Every top-level JSON value in the text is decoded (values nested in an earlier one are skipped). Prose that quotes
    code can contain small JSON-looking fragments such as `x or []` or a quoted `{"key": 1}`, so the answer is the longest
    JSON object if there is one, otherwise the longest array.
    """
    decoder = json.JSONDecoder()
    found: list[tuple[object, int]] = []
    i = 0
    while i < len(text):
        if text[i] in "{[":
            try:
                value, end = decoder.raw_decode(text, i)
            except json.JSONDecodeError:
                i += 1
                continue
            found.append((value, end - i))
            i = end
        else:
            i += 1
    objects = [f for f in found if isinstance(f[0], dict)]
    if objects or found:
        return max(objects or found, key=lambda f: f[1])[0]
    raise ValueError("no JSON found in model reply")
