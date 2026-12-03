"""Stage 2: propose candidate features from the repository outline, then drop any that already exist upstream.

The model first divides the library into feature areas of its own (so nothing here is specific to one repository),
then proposes candidates, each with an area, a change kind, the existing class or function it extends and a size.
A candidate whose new identifiers already occur in the base commit, on upstream main or in later commits is dropped.
A behaviour-level novelty check (does the library already do this under another name?) runs in the selection stage.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .. import config, llm
from ..repo import RepoView, project_facts

CHANGE_KINDS = ("new-type", "new-function", "new-decorator", "new-class", "new-keyword", "behaviour-change",
                "rendering", "parsing-rule", "testing-support", "integration")
DIFFICULTIES = ("easy", "medium", "hard")


def prompt(name: str, **fields: str) -> str:
    text = (config.ROOT / "tfactory" / "prompts" / f"{name}.md").read_text(encoding="utf-8")
    for key, value in fields.items():
        text = text.replace(f"@@{key}@@", value)
    return text


def system_prompt() -> str:
    python = config.PYTHON_IMAGE.split(":")[1].split("-")[0] if ":" in config.PYTHON_IMAGE else "3"
    return prompt("common", PYTHON_VERSION=python, PYTEST_VERSION=config.PYTEST_VERSION)


def _clean(raw: list, areas: list[str], view: RepoView) -> tuple[list[dict], list[dict]]:
    ok, bad = [], []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        cid = re.sub(r"[^a-z0-9-]+", "-", str(item.get("id", "")).lower()).strip("-")[:60]
        reason = None
        if len(cid) < 3 or cid in seen:
            reason = "bad or duplicate id"
        elif item.get("axis") not in areas:
            reason = f"area {item.get('axis')!r} is not one of the declared areas"
        elif item.get("kind") not in ("feature", "behavior_change"):
            reason = "kind must be feature or behavior_change"
        elif item.get("change_kind") not in CHANGE_KINDS:
            reason = f"unknown change_kind {item.get('change_kind')!r}"
        elif item.get("difficulty") not in DIFFICULTIES:
            reason = f"unknown difficulty {item.get('difficulty')!r}"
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
        item["extension_point"] = str(item.get("extension_point") or "new").strip()
        seen.add(cid)
        ok.append(item)
    return ok, bad


def mine(state: dict, repo: Path, run_dir: Path, count: int = 16, attempt: int = 0) -> dict:
    view = RepoView(repo, state["commit"])
    facts = project_facts(view, state)
    user = prompt("mine", PROJECT=facts["PROJECT"], COUNT=str(count), MAP=view.repo_map())
    prior = json.loads((run_dir / "candidates.json").read_text(encoding="utf-8")) if attempt else None
    if prior:
        taken = ", ".join(f"{c['id']} ({c['axis']}, {c.get('change_kind')})" for c in prior["accepted"])
        user += (f"\n\nAlready proposed (do not repeat these or anything with the same core mechanic): {taken}\n"
                 f"Reuse these areas where they fit: {', '.join(prior.get('areas', []))}\n")
    result = llm.complete(f"mine-{attempt}", system_prompt(), user, max_tokens=24000, effort="medium")
    data = llm.extract_json(result.text)
    if isinstance(data, list):  # tolerate a bare list
        data = {"areas": sorted({str(c.get("axis")) for c in data if isinstance(c, dict)}), "candidates": data}
    areas = [str(a) for a in data.get("areas", [])] + (prior.get("areas", []) if prior else [])
    raw = data.get("candidates", [])
    proposed, malformed = _clean(raw, areas, view)

    accepted, dropped = [], []
    for cand in proposed:
        verdict = view.novelty(cand["check_terms"])
        cand["novelty"] = verdict
        (accepted if verdict["novel"] else dropped).append(cand)

    out = {
        "commit": state["commit"],
        "upstream_ref": view.upstream_ref(),
        "areas": list(dict.fromkeys(areas)),
        "proposed": len(raw),
        "accepted": accepted,
        "dropped_not_novel": [
            {"id": c["id"], "clashes": [(x["term"], x["base"][:2], x["main"][:2], x["later_commits"][:1]) for x in c["novelty"]["clashes"]]}
            for c in dropped
        ],
        "malformed": malformed,
    }
    if prior:
        known = {c["id"] for c in prior["accepted"]}
        out["accepted"] = prior["accepted"] + [c for c in accepted if c["id"] not in known]
        out["dropped_not_novel"] = prior["dropped_not_novel"] + out["dropped_not_novel"]
        out["malformed"] = prior["malformed"] + malformed
        out["proposed"] += prior["proposed"]
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "candidates.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out
