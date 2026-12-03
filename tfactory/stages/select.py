"""Stage 3: order candidates so each successive task differs from those before it.

The language model ranks candidates on quality; a deterministic gate then enforces
diversity: one task per axis first, and no two selected tasks may share a core source file
set larger than the overlap limit or too many interface words.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import llm
from . import mine

MAX_FILE_OVERLAP = 0.67
MAX_WORD_SIMILARITY = 0.35


def _words(c: dict) -> set[str]:
    text = " ".join([c.get("interface", ""), " ".join(c.get("behaviors", []))])
    return {w for w in re.findall(r"[A-Za-z_]{5,}", text.lower())}


def similarity(a: dict, b: dict) -> dict:
    fa, fb = set(a["affected_files"]), set(b["affected_files"])
    wa, wb = _words(a), _words(b)
    return {
        "a": a["id"],
        "b": b["id"],
        "file_overlap": round(len(fa & fb) / len(fa | fb), 2) if fa | fb else 0.0,
        "interface_word_similarity": round(len(wa & wb) / len(wa | wb), 2) if wa | wb else 0.0,
        "same_axis": a["axis"] == b["axis"],
    }


def compatible(chosen: list[dict], cand: dict) -> bool:
    for c in chosen:
        s = similarity(c, cand)
        if s["same_axis"] or s["file_overlap"] > MAX_FILE_OVERLAP or s["interface_word_similarity"] > MAX_WORD_SIMILARITY:
            return False
    return True


def rank(candidates: list[dict]) -> list[str]:
    brief = [
        {k: c[k] for k in ("id", "title", "axis", "kind", "summary", "difficulty", "affected_files")}
        for c in candidates
    ]
    user = mine.prompt("select", CANDIDATES=json.dumps(brief, indent=1))
    result = llm.complete("select-rank", mine.system_prompt(), user, max_tokens=4000, effort="low")
    order = [i for i in llm.extract_json(result.text) if isinstance(i, str)]
    known = {c["id"] for c in candidates}
    order = [i for i in order if i in known]
    return order + [c["id"] for c in candidates if c["id"] not in order]


def ordered_queue(candidates: list[dict], run_dir: Path) -> list[dict]:
    """Candidates in the order they should be attempted: quality ranked, diversity enforced by the orchestrator."""
    by_id = {c["id"]: c for c in candidates}
    queue = [by_id[i] for i in rank(candidates)]
    (run_dir / "queue.json").write_text(json.dumps([c["id"] for c in queue], indent=1), encoding="utf-8")
    return queue


def diversity_report(chosen: list[dict]) -> dict:
    pairs = [similarity(chosen[i], chosen[j]) for i in range(len(chosen)) for j in range(i + 1, len(chosen))]
    return {
        "tasks": [{"id": c["id"], "axis": c["axis"], "kind": c["kind"], "files": c["affected_files"]} for c in chosen],
        "distinct_axes": len({c["axis"] for c in chosen}),
        "max_file_overlap": max((p["file_overlap"] for p in pairs), default=0.0),
        "max_interface_word_similarity": max((p["interface_word_similarity"] for p in pairs), default=0.0),
        "pairs": pairs,
    }
