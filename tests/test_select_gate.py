"""The selection gate: structural limits, the pairwise mechanic check and the behaviour-level novelty check."""

import json
from pathlib import Path

import pytest

from tfactory import config, llm
from tfactory.stages import select

FACTS = {"PROJECT": "pallets/click (Python package `click`, version 8.5.1)", "PACKAGE_INIT": "src/click/__init__.py",
         "CHANGELOG": "CHANGES.md"}


def cand(id, **kw):
    base = {"id": id, "title": id, "axis": id + "-area", "change_kind": "new-" + id, "extension_point": "new",
            "difficulty": "medium", "affected_files": [f"src/pkg/{id}.py"], "interface": "", "behaviors": []}
    return {**base, **kw}


def test_same_change_kind_or_extension_point_is_rejected():
    a = cand("a", change_kind="new-keyword", extension_point="click.core.Option.__init__")
    b = cand("b", change_kind="rendering", extension_point="click.core.Option")
    c = cand("c", change_kind="new-keyword", extension_point="click.core.Command")
    assert any("extends the same class" in r for r in select.structural_conflicts([a], b, FACTS))
    assert any("same change kind" in r for r in select.structural_conflicts([a], c, FACTS))
    assert select.structural_conflicts([a], cand("d"), FACTS) == []


def test_extension_key_normalises_to_the_class():
    assert select.extension_key({"extension_point": "click.core.Option.__init__"}) == "Option"
    assert select.extension_key({"extension_point": "click.termui.echo"}) == "echo"
    assert select.extension_key({"extension_point": "new"}) is None


def test_a_source_module_is_shared_by_at_most_two_tasks():
    core = ["src/click/core.py", "docs/x.md", "CHANGES.md"]
    chosen = [cand("a", affected_files=core), cand("b", affected_files=core + ["src/click/types.py"])]
    reasons = select.structural_conflicts(chosen, cand("c", affected_files=["src/click/core.py"]), FACTS)
    assert any("src/click/core.py is already changed by 2" in r for r in reasons)
    # the package's __init__, docs and the changelog do not count
    assert select.structural_conflicts(chosen[:1], cand("d", affected_files=["src/click/__init__.py", "CHANGES.md"]), FACTS) == []


def test_difficulty_spread():
    chosen = [cand("a"), cand("b")]
    assert any("difficulty medium" in r for r in select.structural_conflicts(chosen, cand("c"), FACTS))
    assert select.structural_conflicts(chosen, cand("c", difficulty="hard"), FACTS) == []
    assert select.structural_conflicts(chosen, cand("c"), FACTS, max_per_difficulty=3) == []


def test_mechanic_conflict_and_missing_answers(monkeypatch):
    answers = iter([
        {"comparisons": [{"chosen": "a", "same_core_mechanic": True, "same_user_visible_behaviour": False, "reason": "same"}]},
        {"comparisons": []},
        {"comparisons": [{"chosen": "a", "same_core_mechanic": False, "same_user_visible_behaviour": False, "reason": "no"}]},
    ])
    monkeypatch.setattr(llm, "complete", lambda *a, **k: llm.LLMResult(json.dumps(next(answers)), True, 0.0))
    assert select.mechanic_check([cand("a")], cand("b"), FACTS)["conflict"] is True
    assert select.mechanic_check([cand("a")], cand("b"), FACTS)["conflict"] is True  # an unanswered pair is not admitted
    assert select.mechanic_check([cand("a")], cand("b"), FACTS)["conflict"] is False


def test_the_near_duplicate_pair_the_judges_found_is_rejected(monkeypatch):
    """Regression check with a real, recorded model answer (strict replay; no API call when run).

    commands-help-sections and help-option-groups passed the old gate (word similarity 0.3 < 0.35)."""
    data = json.loads((Path(__file__).parent / "data" / "near_duplicate_pair.json").read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in data["candidates"]}
    if not any(config.ROOT.joinpath("llm_cache").glob("*.json")):
        pytest.skip("no recorded model responses")
    monkeypatch.setenv("TFACTORY_LLM_MODE", "replay")
    monkeypatch.delenv("TFACTORY_REPLAY_FALLBACK", raising=False)
    old = select.similarity(by_id["help-option-groups"], by_id["commands-help-sections"])
    assert old["interface_word_similarity"] <= select.MAX_WORD_SIMILARITY  # what let them through before
    verdict = select.mechanic_check([by_id["help-option-groups"]], by_id["commands-help-sections"], FACTS)
    assert verdict["conflict"] is True
    # ... while clearly different features from the same mining run are admitted (no over-rejection)
    other = {c["id"]: c for c in data["different"]}
    assert select.mechanic_check([other["bytesize-param-type"], other["echo-table"], by_id["help-option-groups"]],
                                 other["option-requires-if"], FACTS)["conflict"] is False
    assert select.mechanic_check([other["option-requires-if"]], other["option-deprecated-alias"], FACTS)["conflict"] is False
