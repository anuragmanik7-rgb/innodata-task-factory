"""The package must contain the tests that the fairness review accepted, not the ones it asked to loosen."""

from tfactory.stages import synthesize as syn


def test_instruction_loop_returns_the_loosened_tests(monkeypatch):
    original = {"tests/test_x.py": "def test_a():\n    assert 1\n    assert incidental_detail\n"}
    loosened = {"tests/test_x.py": "def test_a():\n    assert 1\n"}
    replies = iter([
        {"verdict": "revise", "gaps": [{"test": "test_a", "asserts": "incidental_detail", "resolution": "drop",
                                         "suggestion": "remove the second assertion"}]},
        {"verdict": "ok", "gaps": []},
    ])
    seen_by_review: list[dict] = []

    def fake_review(instruction, tests, cand_id, n):
        seen_by_review.append(tests)
        return next(replies)

    monkeypatch.setattr(syn, "write_instruction", lambda *a, **k: "A feature request.\n")
    monkeypatch.setattr(syn.package, "check_spec", lambda spec: None)
    monkeypatch.setattr(syn.lint, "instruction_issues", lambda text: [])
    monkeypatch.setattr(syn.lint, "unpinned_exception_types", lambda source, instruction: [])
    monkeypatch.setattr(syn, "review", fake_review)
    monkeypatch.setattr(syn, "write_tests", lambda *a, **k: loosened)
    monkeypatch.setattr(syn, "feature_tests_pass", lambda *a, **k: True)

    cand = {"id": "x", "title": "t", "summary": "s"}
    instruction, reviews, dropped, lint_log, tests = syn._instruction_loop(
        cand, {"contract": "c"}, None, {}, {}, original, "tests/test_x.py", "patch")

    assert tests == loosened                      # what gets packaged
    assert seen_by_review == [original, loosened]  # and what the final review verdict was about
    assert [d["test"] for d in dropped] == ["test_a"]
    assert reviews[-1]["verdict"] == "ok"


def test_instruction_loop_keeps_the_tests_when_nothing_is_dropped(monkeypatch):
    original = {"tests/test_x.py": "def test_a():\n    assert 1\n"}
    monkeypatch.setattr(syn, "write_instruction", lambda *a, **k: "A feature request.\n")
    monkeypatch.setattr(syn.package, "check_spec", lambda spec: None)
    monkeypatch.setattr(syn.lint, "instruction_issues", lambda text: [])
    monkeypatch.setattr(syn.lint, "unpinned_exception_types", lambda source, instruction: [])
    monkeypatch.setattr(syn, "review", lambda *a, **k: {"verdict": "ok", "gaps": []})

    *_, tests = syn._instruction_loop({"id": "x", "title": "t", "summary": "s"}, {"contract": "c"}, None, {}, {},
                                      original, "tests/test_x.py", "patch")
    assert tests is original
