"""Stage 2: propose candidate features from the repository outline, then drop any that already exist upstream."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import config, llm
from ..repo import RepoView

AXES = [
    "parameter-type", "option-rules", "group-behavior", "help-rendering", "prompting",
    "shell-completion", "defaults-config", "context-lifecycle", "output-utils", "testing-utils",
]


def prompt(name: str, **fields: str) -> str:
    text = (config.ROOT / "tfactory" / "prompts" / f"{name}.md").read_text(encoding="utf-8")
    for key, value in fields.items():
        text = text.replace(f"@@{key}@@", value)
    return text


def system_prompt() -> str:
    return prompt("common")


def _clean(raw: list, view: RepoView) -> tuple[list[dict], list[dict]]:
    ok, bad = [], []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        cid = re.sub(r"[^a-z0-9-]+", "-", str(item.get("id", "")).lower()).strip("-")[:60]
        reason = None
        if len(cid) < 3 or cid in seen:
            reason = "bad or duplicate id"
        elif item.get("axis") not in AXES:
            reason = f"unknown axis {item.get('axis')!r}"
        elif item.get("kind") not in ("feature", "behavior_change"):
            reason = "kind must be feature or behavior_change"
        elif not item.get("check_terms") or not isinstance(item["check_terms"], list):
            reason = "no check_terms"
        elif not all(isinstance(t, str) and len(t) >= 6 for t in item["check_terms"]):
            reason = "check_terms must be strings of at least 6 characters"
        else:
            files = [f for f in item.get("affected_files", []) if view.exists(f)]
            if not files:
                reason = "no affected file exists at the base commit"
            else:
                item["affected_files"] = files
        if reason:
            bad.append({"id": cid or str(item.get("id")), "rejected": reason})
            continue
        item["id"] = cid
        seen.add(cid)
        ok.append(item)
    return ok, bad


def mine(state: dict, repo: Path, run_dir: Path, count: int = 14, attempt: int = 0) -> dict:
    view = RepoView(repo, state["commit"])
    user = prompt("mine", TAG=state.get("tag") or state["commit"][:7], COUNT=str(count), MAP=view.repo_map())
    if attempt:
        prior = json.loads((run_dir / "candidates.json").read_text(encoding="utf-8"))
        taken = ", ".join(f"{c['id']} ({c['axis']})" for c in prior["accepted"])
        user += f"\n\nAlready proposed (do not repeat these or anything with the same core mechanic): {taken}\n"
    result = llm.complete(f"mine-{attempt}", system_prompt(), user, max_tokens=20000, effort="medium")
    raw = llm.extract_json(result.text)
    proposed, malformed = _clean(raw, view)

    accepted, dropped = [], []
    for cand in proposed:
        verdict = view.novelty(cand["check_terms"])
        cand["novelty"] = verdict
        (accepted if verdict["novel"] else dropped).append(cand)

    out = {
        "commit": state["commit"],
        "upstream_ref": view.upstream_ref(),
        "proposed": len(raw),
        "accepted": accepted,
        "dropped_not_novel": [
            {"id": c["id"], "clashes": [(x["term"], x["base"][:2], x["main"][:2], x["later_commits"][:1]) for x in c["novelty"]["clashes"]]}
            for c in dropped
        ],
        "malformed": malformed,
    }
    if attempt and (run_dir / "candidates.json").exists():
        prior = json.loads((run_dir / "candidates.json").read_text(encoding="utf-8"))
        known = {c["id"] for c in prior["accepted"]}
        out["accepted"] = prior["accepted"] + [c for c in accepted if c["id"] not in known]
        out["dropped_not_novel"] = prior["dropped_not_novel"] + out["dropped_not_novel"]
        out["malformed"] = prior["malformed"] + malformed
        out["proposed"] += prior["proposed"]
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "candidates.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out
