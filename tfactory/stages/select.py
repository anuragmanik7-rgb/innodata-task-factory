"""Stage 3: rank candidates, then admit a candidate only if it is new and different from the tasks already chosen.

The model ranks candidates on quality. A gate then decides, before any money is spent on building a candidate:

1. Structural checks (deterministic): a different feature area, a different change kind and a different extended class
   or function than every chosen task; source-file overlap and interface-vocabulary similarity under limits; no source
   module touched by more than MAX_TASKS_PER_SOURCE_FILE chosen tasks; no more than MAX_PER_DIFFICULTY tasks of one
   difficulty (so the set mixes small and large features).
2. Behaviour-level novelty (model call): the candidate is compared with the passages of the docs, changelog and source
   that share the most words with it, to catch behaviour the library already has under another name (a search for the
   candidate's own invented identifiers cannot find that).
3. Mechanic check (model call): the candidate is compared pairwise with every chosen task: same core mechanic or same
   user-visible behaviour rejects it, even if the names and the object differ.

Every decision, with the model's answers, is written to evidence/stages/selection.json by the orchestrator.
Nothing here names a particular repository or task.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import llm
from ..repo import RepoView
from . import mine

MAX_FILE_OVERLAP = 0.67
MAX_WORD_SIMILARITY = 0.35
MAX_TASKS_PER_SOURCE_FILE = 2
MAX_PER_DIFFICULTY = 2


def _words(c: dict) -> set[str]:
    text = " ".join([c.get("interface", ""), " ".join(c.get("behaviors", []))])
    return {w for w in re.findall(r"[A-Za-z_]{5,}", text.lower())}


def extension_key(c: dict) -> str | None:
    """The extended class (or the function, if no class) named by the candidate; None for stand-alone additions."""
    point = str(c.get("extension_point") or "").strip().strip("`")
    if not point or point.lower() in ("new", "none", "n/a"):
        return None
    parts = [p for p in re.split(r"[.:]", point.split("(")[0]) if p]
    classes = [p for p in parts if p[:1].isupper()]
    return (classes[-1] if classes else parts[-1]) if parts else None


def _source_files(c: dict, facts: dict | None) -> set[str]:
    skip = {(facts or {}).get("PACKAGE_INIT"), (facts or {}).get("CHANGELOG")}
    return {f for f in c["affected_files"] if f.endswith(".py") and f not in skip and not f.startswith("docs/")}


def similarity(a: dict, b: dict) -> dict:
    fa, fb = set(a["affected_files"]), set(b["affected_files"])
    wa, wb = _words(a), _words(b)
    return {
        "a": a["id"],
        "b": b["id"],
        "file_overlap": round(len(fa & fb) / len(fa | fb), 2) if fa | fb else 0.0,
        "interface_word_similarity": round(len(wa & wb) / len(wa | wb), 2) if wa | wb else 0.0,
        "same_axis": a["axis"] == b["axis"],
        "same_change_kind": bool(a.get("change_kind")) and a.get("change_kind") == b.get("change_kind"),
        "same_extension_point": extension_key(a) is not None and extension_key(a) == extension_key(b),
    }


def structural_conflicts(chosen: list[dict], cand: dict, facts: dict | None = None,
                         max_per_difficulty: int = MAX_PER_DIFFICULTY) -> list[str]:
    reasons = []
    for c in chosen:
        s = similarity(c, cand)
        if s["same_axis"]:
            reasons.append(f"same feature area as {c['id']} ({c['axis']})")
        if s["same_change_kind"]:
            reasons.append(f"same change kind as {c['id']} ({c.get('change_kind')})")
        if s["same_extension_point"]:
            reasons.append(f"extends the same class or function as {c['id']} ({extension_key(c)})")
        if s["file_overlap"] > MAX_FILE_OVERLAP:
            reasons.append(f"file overlap {s['file_overlap']} with {c['id']} > {MAX_FILE_OVERLAP}")
        if s["interface_word_similarity"] > MAX_WORD_SIMILARITY:
            reasons.append(f"interface vocabulary similarity {s['interface_word_similarity']} with {c['id']} > {MAX_WORD_SIMILARITY}")
    for f in sorted(_source_files(cand, facts)):
        users = [c["id"] for c in chosen if f in _source_files(c, facts)]
        if len(users) >= MAX_TASKS_PER_SOURCE_FILE:
            reasons.append(f"{f} is already changed by {MAX_TASKS_PER_SOURCE_FILE} chosen tasks ({', '.join(users)})")
    same_level = [c["id"] for c in chosen if c.get("difficulty") == cand.get("difficulty")]
    if len(same_level) >= max_per_difficulty:
        reasons.append(f"already {len(same_level)} chosen tasks of difficulty {cand.get('difficulty')}")
    return reasons


def _brief(c: dict) -> dict:
    return {k: c.get(k) for k in ("id", "title", "change_kind", "mechanic", "summary", "interface", "behaviors")}


def novelty_check(cand: dict, view: RepoView, facts: dict) -> dict:
    """Does the library already offer this behaviour under another name? One model call over retrieved passages."""
    text = " ".join([cand.get("title", ""), cand.get("summary", ""), cand.get("interface", ""), " ".join(cand.get("behaviors", []))])
    passages = view.related_text(text)
    outline = "\n\n".join(f"### {f}\n{view.outline(f)}" for f in sorted(_source_files(cand, facts)))[:12000]
    user = mine.prompt("novelty", PROJECT=facts["PROJECT"], CANDIDATE=json.dumps(_brief(cand), indent=1), OUTLINE=outline,
                       PASSAGES="\n\n".join(f"[{p['file']} #{p['paragraph']}]\n{p['text']}" for p in passages) or "(none)")
    try:
        data = llm.extract_json(llm.complete(f"novelty-{cand['id']}", mine.system_prompt(), user, max_tokens=3000, effort="low").text)
    except (ValueError, json.JSONDecodeError, llm.LLMTruncated, llm.LLMRefusal) as exc:
        data = {"exists": "unknown", "reason": f"no usable answer: {exc}"}
    if not isinstance(data, dict):
        data = {"exists": "unknown", "reason": "no usable answer"}
    data["passages"] = [f"{p['file']} #{p['paragraph']} ({p['shared_words']} shared words)" for p in passages]
    data["exists_already"] = str(data.get("exists", "")).lower() == "yes"
    return data


def mechanic_check(chosen: list[dict], cand: dict, facts: dict) -> dict:
    """Pairwise: does the candidate share a core mechanic or user-visible behaviour with any chosen task?"""
    if not chosen:
        return {"comparisons": [], "conflict": False}
    user = mine.prompt("mechanic", PROJECT=facts["PROJECT"], CANDIDATE=json.dumps(_brief(cand), indent=1),
                       CHOSEN=json.dumps([_brief(c) for c in chosen], indent=1))
    ids = "+".join(c["id"] for c in chosen)
    try:
        data = llm.extract_json(llm.complete(f"mechanic-{cand['id']}-vs-{ids}", mine.system_prompt(), user,
                                             max_tokens=3000, effort="low").text)
        rows = data.get("comparisons", []) if isinstance(data, dict) else []
    except (ValueError, json.JSONDecodeError, llm.LLMTruncated, llm.LLMRefusal) as exc:
        # Without an answer the candidate is not admitted: variation must be shown, not assumed.
        return {"comparisons": [], "conflict": True, "error": str(exc)[:200]}
    answered = {str(r.get("chosen")) for r in rows if isinstance(r, dict)}
    missing = [c["id"] for c in chosen if c["id"] not in answered]
    conflict = bool(missing) or any(r.get("same_core_mechanic") is True or r.get("same_user_visible_behaviour") is True
                                    for r in rows if isinstance(r, dict))
    return {"comparisons": rows, "conflict": conflict, **({"unanswered": missing} if missing else {})}


def rank(candidates: list[dict], facts: dict) -> list[str]:
    brief = [
        {k: c.get(k) for k in ("id", "title", "axis", "change_kind", "summary", "difficulty", "affected_files")}
        for c in candidates
    ]
    user = mine.prompt("select", CANDIDATES=json.dumps(brief, indent=1), PROJECT=facts["PROJECT"])
    result = llm.complete("select-rank", mine.system_prompt(), user, max_tokens=4000, effort="low")
    order = [i for i in llm.extract_json(result.text) if isinstance(i, str)]
    known = {c["id"] for c in candidates}
    order = list(dict.fromkeys(i for i in order if i in known))
    return order + [c["id"] for c in candidates if c["id"] not in order]


def ordered_queue(candidates: list[dict], run_dir: Path, facts: dict) -> list[dict]:
    """Candidates in the order they should be attempted: quality ranked; the gate is applied by the orchestrator."""
    by_id = {c["id"]: c for c in candidates}
    queue = [by_id[i] for i in rank(candidates, facts)]
    (run_dir / "queue.json").write_text(json.dumps([c["id"] for c in queue], indent=1), encoding="utf-8")
    return queue


def diversity_report(chosen: list[dict], decisions: list[dict] | None = None, facts: dict | None = None) -> dict:
    pairs = [similarity(chosen[i], chosen[j]) for i in range(len(chosen)) for j in range(i + 1, len(chosen))]
    verdicts = {}
    for d in decisions or []:
        for row in (d.get("mechanic") or {}).get("comparisons", []):
            if isinstance(row, dict):
                verdicts[frozenset((d["id"], str(row.get("chosen"))))] = row
    for p in pairs:
        row = verdicts.get(frozenset((p["a"], p["b"])), {})
        p["model_same_core_mechanic"] = row.get("same_core_mechanic")
        p["model_same_user_visible_behaviour"] = row.get("same_user_visible_behaviour")
        p["model_reason"] = row.get("reason")
    files: dict[str, list[str]] = {}
    for c in chosen:
        for f in _source_files(c, facts):
            files.setdefault(f, []).append(c["id"])
    return {
        "tasks": [{"id": c["id"], "axis": c["axis"], "change_kind": c.get("change_kind"), "extension_point": c.get("extension_point"),
                   "difficulty": c.get("difficulty"), "files": c["affected_files"]} for c in chosen],
        "distinct_axes": len({c["axis"] for c in chosen}),
        "distinct_change_kinds": len({c.get("change_kind") for c in chosen}),
        "distinct_extension_points": len({extension_key(c) or c["id"] for c in chosen}),
        "difficulties": {lvl: sum(c.get("difficulty") == lvl for c in chosen) for lvl in ("easy", "medium", "hard")},
        "source_file_use": files,
        "max_file_overlap": max((p["file_overlap"] for p in pairs), default=0.0),
        "max_interface_word_similarity": max((p["interface_word_similarity"] for p in pairs), default=0.0),
        "pairs_judged_same_mechanic": sum(bool(p["model_same_core_mechanic"]) for p in pairs),
        "pairs": pairs,
    }
