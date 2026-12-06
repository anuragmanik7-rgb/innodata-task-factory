"""Opt-in issue-style descriptions (`--issue-style`): never active by default, and the default requests are unchanged."""

import json

from tfactory.stages import mine, orchestrate
from tfactory.stages import synthesize as syn

FACTS = {"PROJECT": "proj"}


def _capture(monkeypatch):
    calls = []

    def fake_call(purpose, user, *, max_tokens, effort="medium"):
        calls.append((purpose, user, max_tokens))
        return '{"verdict": "ok", "gaps": []}'

    monkeypatch.setattr(syn, "_call", fake_call)
    return calls


def test_default_instruction_request_is_the_recorded_one(monkeypatch):
    calls = _capture(monkeypatch)
    syn.write_instruction({"id": "x"}, "CONTRACT", FACTS)
    purpose, user, max_tokens = calls[0]
    assert purpose == "instruction-x-" + syn._h("")
    assert user == mine.prompt("instruction", PROJECT="proj", CONTRACT="CONTRACT", FEEDBACK="",
                               TARGET_CHARS="4000", MAX_CHARS="6500")
    assert max_tokens == 12000


def test_issue_style_uses_its_own_prompt_and_label(monkeypatch):
    calls = _capture(monkeypatch)
    syn.write_instruction({"id": "x"}, "CONTRACT", FACTS, style="issue")
    purpose, user, _ = calls[0]
    assert purpose.startswith("instruction-issue-x-")
    assert user == mine.prompt("instruction_issue", PROJECT="proj", CONTRACT="CONTRACT", FEEDBACK="",
                               TARGET_CHARS=str(syn.ISSUE_TARGET_CHARS), MAX_CHARS=str(syn.ISSUE_MAX_CHARS))
    assert syn.ISSUE_MAX_CHARS < syn.INSTRUCTION_TARGET_CHARS


def test_review_request_default_and_issue(monkeypatch):
    calls = _capture(monkeypatch)
    tests = {"tests/test_x.py": "def test_a():\n    assert 1\n"}
    syn.review("DESC", tests, "x", 0)
    syn.review("DESC", tests, "x", 0, style="issue")
    assert calls[0][0] == "review-x-0"
    assert calls[0][1] == mine.prompt("review", INSTRUCTION="DESC", TESTS=tests["tests/test_x.py"])
    assert calls[1][0] == "review-issue-x-0"
    assert calls[1][1] == mine.prompt("review_issue", INSTRUCTION="DESC", TESTS=tests["tests/test_x.py"])


def test_issue_style_loop_enforces_the_shorter_limit(monkeypatch):
    texts = iter(["x" * (syn.ISSUE_MAX_CHARS + 10) + "\n", "A short issue.\n"])
    feedbacks = []

    def fake_write(cand, contract, facts, feedback="", style="spec"):
        feedbacks.append((feedback, style))
        return next(texts)

    monkeypatch.setattr(syn, "write_instruction", fake_write)
    monkeypatch.setattr(syn.package, "check_spec", lambda spec: None)
    monkeypatch.setattr(syn.lint, "instruction_issues", lambda text: [])
    monkeypatch.setattr(syn.lint, "unpinned_exception_types", lambda source, instruction: [])
    monkeypatch.setattr(syn, "review", lambda *a, **k: {"verdict": "ok", "gaps": []})
    tests = {"tests/test_x.py": "def test_a():\n    assert 1\n"}
    instruction, reviews, *_ = syn._instruction_loop({"id": "x", "title": "t", "summary": "s"}, {"contract": "c"}, None, {}, {},
                                                    tests, "tests/test_x.py", "patch", instruction_style="issue")
    assert instruction == "A short issue.\n"
    assert reviews[0]["verdict"] == "revise" and str(syn.ISSUE_MAX_CHARS) in reviews[0]["leak"]
    assert [style for _, style in feedbacks] == ["issue", "issue"]


def test_run_passes_issue_style_only_to_the_named_candidate(tmp_path, monkeypatch):
    cands = [{"id": i, "axis": f"area-{i}", "change_kind": "k", "difficulty": "medium"} for i in ("a", "b")]
    root = tmp_path / "root"
    (root / "evidence").mkdir(parents=True)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "state.json").write_text(json.dumps({"commit": "0" * 40, "repo_name": "x"}), encoding="utf-8")
    monkeypatch.setattr(orchestrate.config, "ROOT", root)
    monkeypatch.setattr(orchestrate, "RepoView", lambda *a, **k: None)
    monkeypatch.setattr(orchestrate, "project_facts", lambda *a, **k: {})
    monkeypatch.setattr(orchestrate.mine, "mine", lambda *a, **k: {"accepted": cands * 5, "dropped_not_novel": [], "malformed": []})
    monkeypatch.setattr(orchestrate.select, "ordered_queue", lambda accepted, *a: cands)
    monkeypatch.setattr(orchestrate.select, "structural_conflicts", lambda *a: [])
    monkeypatch.setattr(orchestrate.select, "novelty_check", lambda *a: {"exists_already": False})
    monkeypatch.setattr(orchestrate.select, "mechanic_check", lambda *a: {"conflict": False})
    monkeypatch.setattr(orchestrate.select, "diversity_report", lambda *a: {})
    seen = []

    def build_one(cand, *a, **k):
        seen.append((cand["id"], a[4:], k))
        return {"id": cand["id"], "lists": {"fail_to_pass": 1, "pass_to_pass": 1}, "mutation": {"killed": 1, "total": 1, "score": 1.0},
                "llm_cost_usd": 0, "seconds": 0}

    monkeypatch.setattr(orchestrate, "build_one", build_one)
    summary = orchestrate.run(tmp_path, run_dir, tmp_path / "tasks", count=2, issue_style=("b",))
    assert seen == [("a", (), {}), ("b", (), {"instruction_style": "issue"})]  # the default call is exactly as before
    assert summary["options"] == {"count": 2, "exclude": [], "issue_style": ["b"]}
    selection = json.loads((root / "evidence" / "stages" / "selection.json").read_text(encoding="utf-8"))
    assert [d.get("instruction_style") for d in selection] == [None, "issue (operator option --issue-style)"]


def test_remove_test_functions_is_exact():
    from tfactory import lint

    source = ("import pytest\n\n\ndef helper():\n    return 1\n\n\n@pytest.mark.parametrize('x', [1, 2])\n"
              "def test_a(x):\n    assert x\n\n\ndef test_b():\n    assert helper()\n")
    text, removed = lint.remove_test_functions(source, {"test_a", "missing"})
    assert removed == ["test_a"]
    assert "test_a" not in text and "parametrize" not in text
    assert "def test_b():" in text and "def helper():" in text
    compile(text, "x", "exec")


def test_issue_loop_removes_a_test_flagged_twice(monkeypatch):
    original = {"tests/test_x.py": "def test_a():\n    assert detail\n\n\ndef test_b():\n    assert 1\n"}
    loosened = {"tests/test_x.py": "def test_a():\n    assert looser\n\n\ndef test_b():\n    assert 1\n"}
    gap = {"test": "test_a", "asserts": "detail", "resolution": "drop", "suggestion": "loosen"}
    replies = iter([{"verdict": "revise", "gaps": [gap]}, {"verdict": "revise", "gaps": [gap]}, {"verdict": "ok", "gaps": []}])
    writer_calls = []
    monkeypatch.setattr(syn, "write_instruction", lambda *a, **k: "An issue.\n")
    monkeypatch.setattr(syn.package, "check_spec", lambda spec: None)
    monkeypatch.setattr(syn.lint, "instruction_issues", lambda text: [])
    monkeypatch.setattr(syn.lint, "unpinned_exception_types", lambda source, instruction: [])
    monkeypatch.setattr(syn, "review", lambda *a, **k: next(replies))
    monkeypatch.setattr(syn, "write_tests", lambda *a, **k: writer_calls.append(1) or loosened)
    monkeypatch.setattr(syn, "feature_tests_pass", lambda *a, **k: True)
    *_, dropped, _, tests = syn._instruction_loop({"id": "x", "title": "t", "summary": "s"}, {"contract": "c"}, None, {}, {},
                                                 original, "tests/test_x.py", "patch", instruction_style="issue")
    assert len(writer_calls) == 1                      # the second flag did not go back to the test writer
    assert "test_a" not in tests["tests/test_x.py"] and "def test_b" in tests["tests/test_x.py"]
    assert dropped[-1]["asserts"] == "whole test removed"
