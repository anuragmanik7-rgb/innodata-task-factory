"""The package must be built from exactly the tests the last fairness review accepted (guard against the r2/r3 defect)."""

import pytest

from tfactory.stages import synthesize as syn


def _fake_call(reply):
    return lambda step, user, max_tokens=0: reply


def test_review_records_the_hash_of_the_text_it_sent(monkeypatch):
    sent = {}

    def fake_call(step, user, max_tokens=0):
        sent["user"] = user
        return '{"verdict": "ok", "gaps": []}'

    monkeypatch.setattr(syn, "_call", fake_call)
    tests = {"tests/test_a.py": "def test_a():\n    assert 1\n", "tests/test_b.py": "def test_b():\n    assert 2\n"}
    verdict = syn.review("A feature request.\n", tests, "x", 0)
    assert verdict["verdict"] == "ok"
    assert verdict["tests_sha256"] == syn.tests_digest(tests)
    assert "\n\n".join(tests.values()) in sent["user"]  # the hashed text is the text the reviewer saw
    assert verdict["tests_sha256"] not in sent["user"]  # and the hash itself is not part of the request


def test_review_request_is_unchanged_by_the_hash(monkeypatch):
    """The prompt must be byte-identical to the one built without the guard, so recorded answers stay valid."""
    seen = []
    monkeypatch.setattr(syn, "_call", lambda step, user, max_tokens=0: seen.append((step, user)) or '{"gaps": []}')
    tests = {"tests/test_a.py": "def test_a():\n    assert 1\n"}
    syn.review("Do X.\n", tests, "cand", 2)
    expected = syn.mine.prompt("review", INSTRUCTION="Do X.\n", TESTS="\n\n".join(tests.values()))
    assert seen == [("review-cand-2", expected)]


def test_check_reviewed_passes_for_the_reviewed_tests():
    tests = {"tests/test_a.py": "def test_a():\n    assert 1\n"}
    syn.check_reviewed([{"verdict": "revise"}, {"verdict": "ok", "tests_sha256": syn.tests_digest(tests)}], tests)


def test_check_reviewed_raises_when_other_tests_would_be_packaged():
    reviewed = {"tests/test_a.py": "def test_a():\n    assert 1\n"}
    before_review = {"tests/test_a.py": "def test_a():\n    assert 1\n    assert incidental_detail\n"}
    reviews = [{"verdict": "ok", "tests_sha256": syn.tests_digest(reviewed)}]
    with pytest.raises(syn.PackagingMismatch):
        syn.check_reviewed(reviews, before_review)


def test_check_reviewed_raises_without_an_accepting_review():
    tests = {"tests/test_a.py": "x = 1\n"}
    with pytest.raises(syn.PackagingMismatch):
        syn.check_reviewed([{"verdict": "revise", "tests_sha256": syn.tests_digest(tests)}], tests)
    with pytest.raises(syn.PackagingMismatch):
        syn.check_reviewed([], tests)


def test_packaging_mismatch_stops_the_run(tmp_path, monkeypatch):
    """A guard failure is a pipeline defect: the run stops instead of replacing the candidate."""
    from tests.test_infrastructure import _fake_run
    from tfactory.stages import orchestrate

    calls = []

    def build_one(cand, *a):
        calls.append(cand["id"])
        raise syn.PackagingMismatch("the tests to be packaged are not the tests the last fairness review accepted")

    run_dir = _fake_run(tmp_path, monkeypatch, build_one)
    with pytest.raises(syn.PackagingMismatch):
        orchestrate.run(tmp_path, run_dir, tmp_path / "tasks", count=1)
    assert calls == ["cand-0"]
    assert not (tmp_path / "evidence" / "cand-0" / "failure.txt").exists()
