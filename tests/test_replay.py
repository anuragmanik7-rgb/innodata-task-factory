"""Strict replay: a request is answered only by the response recorded for exactly that request."""

import json

import pytest

from tfactory import llm


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(llm, "LEDGER", tmp_path / "ledger.jsonl")
    monkeypatch.setenv("TFACTORY_LLM_MODE", "replay")
    monkeypatch.delenv("TFACTORY_REPLAY_FALLBACK", raising=False)
    for key in ("live", "cache", "fallback"):
        monkeypatch.setitem(llm.STATS, key, 0)
    monkeypatch.setitem(llm.STATS, "fallback_steps", [])
    (tmp_path / "cache").mkdir()

    def record(purpose, system, user, max_tokens=100, effort="low", text="recorded answer"):
        key = llm._key(purpose, system, user, max_tokens, effort)
        (tmp_path / "cache" / f"{key}.json").write_text(json.dumps({"purpose": purpose, "text": text}), encoding="utf-8")
        with (tmp_path / "ledger.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"purpose": purpose, "request": key, "cost_usd": 0.01}) + "\n")
        return key

    return record


def test_exact_request_is_replayed(store):
    store("step-a", "sys", "user prompt")
    result = llm.complete("step-a", "sys", "user prompt", max_tokens=100, effort="low")
    assert result.text == "recorded answer" and result.cached
    assert llm.STATS["cache"] == 1 and llm.STATS["fallback"] == 0


def test_a_changed_request_is_a_miss_by_default(store):
    store("step-a", "sys", "user prompt")
    with pytest.raises(llm.ReplayMiss, match="strict replay"):
        llm.complete("step-a", "sys", "user prompt, slightly different", max_tokens=100, effort="low")
    assert llm.STATS["fallback"] == 0


def test_step_label_fallback_only_on_opt_in_and_counted(store, monkeypatch, capsys):
    store("step-a", "sys", "user prompt")
    monkeypatch.setenv("TFACTORY_REPLAY_FALLBACK", "1")
    result = llm.complete("step-a", "sys", "different prompt", max_tokens=100, effort="low")
    assert result.text == "recorded answer"
    assert llm.STATS["fallback"] == 1 and llm.STATS["fallback_steps"] == ["step-a"]
    assert "FALLBACK" in capsys.readouterr().err


def test_replay_never_calls_the_api(store, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "_client", lambda: pytest.fail("replay must not create an API client"))
    with pytest.raises(llm.ReplayMiss):
        llm.complete("never-recorded", "sys", "user", max_tokens=100, effort="low")
