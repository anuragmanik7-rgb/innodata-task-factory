"""The overall spend cap counts everything already spent: pipeline calls and solver-agent runs."""

import json

import pytest

from tfactory import llm


@pytest.fixture
def ledgers(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "LEDGER", tmp_path / "llm_ledger.jsonl")
    monkeypatch.setattr(llm, "SOLVER_LEDGER", tmp_path / "solver_ledger.jsonl")
    monkeypatch.delenv("TFACTORY_BUDGET_USD", raising=False)
    return tmp_path


def _write(path, *costs):
    path.write_text("".join(json.dumps({"cost_usd": c}) + "\n" for c in costs), encoding="utf-8")


def test_default_cap_is_65_overall(ledgers):
    assert llm.budget_usd() == 65.0


def test_total_counts_both_ledgers(ledgers):
    _write(llm.LEDGER, 30.0, 3.5)
    _write(llm.SOLVER_LEDGER, 2.1)
    assert llm.spent_usd() == 33.5
    assert llm.solver_spent_usd() == 2.1
    assert llm.total_spent_usd() == 35.6


def test_check_budget_refuses_when_total_would_pass_cap(ledgers):
    _write(llm.LEDGER, 60.0)
    _write(llm.SOLVER_LEDGER, 3.0)
    llm.check_budget("fits", 2.0)  # 63 + 2 = 65: allowed
    with pytest.raises(llm.BudgetExceeded, match="would pass the \\$65.00 cap"):
        llm.check_budget("too much", 2.01)


def test_solver_spend_alone_can_stop_a_call(ledgers):
    _write(llm.LEDGER, 10.0)
    _write(llm.SOLVER_LEDGER, 54.5)
    with pytest.raises(llm.BudgetExceeded):
        llm.check_budget("call", 1.0)


def test_env_var_overrides_the_default(ledgers, monkeypatch):
    monkeypatch.setenv("TFACTORY_BUDGET_USD", "40")
    _write(llm.LEDGER, 39.0)
    with pytest.raises(llm.BudgetExceeded, match="\\$40.00 cap"):
        llm.check_budget("x", 1.5)


def test_record_solver_spend_appends_a_line(ledgers):
    llm.record_solver_spend("agent run on t", 0.1234567)
    llm.record_solver_spend("agent run on u", 0.5)
    lines = [json.loads(x) for x in llm.SOLVER_LEDGER.read_text(encoding="utf-8").splitlines()]
    assert [x["cost_usd"] for x in lines] == [0.123457, 0.5]
    assert llm.total_spent_usd() == 0.623457


def test_missing_ledgers_count_as_zero(ledgers):
    assert llm.total_spent_usd() == 0.0
    llm.check_budget("first", 64.99)
