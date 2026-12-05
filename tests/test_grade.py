"""The reward script that ships inside every task (tfactory/templates/grade.py) follows the organizer guide's rules.

Rules under test: any regression (pass_to_pass test not passing) -> 0.0; every feature (fail_to_pass) test passing
-> 1.0; otherwise the share of feature tests passing. The script is run the way the verifier runs it: as a separate
process with four path arguments, stdlib only.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GRADER = ROOT / "tfactory" / "templates" / "grade.py"


def grade(tmp_path, outcomes, f2p, p2p):
    """Run the grader on the given outcomes; return (reward as float, raw reward file text, printed output)."""
    paths = {}
    for name, data in (("outcomes", outcomes), ("f2p", f2p), ("p2p", p2p)):
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(data), encoding="utf-8")
    reward = tmp_path / "reward.txt"
    run = subprocess.run(
        [sys.executable, str(GRADER), str(paths["outcomes"]), str(paths["f2p"]), str(paths["p2p"]), str(reward)],
        capture_output=True, text=True, check=True,
    )
    raw = reward.read_text(encoding="utf-8")
    return float(raw), raw, run.stdout


F2P = ["t::feature_a", "t::feature_b", "t::feature_c", "t::feature_d"]
P2P = ["t::old_a", "t::old_b"]


def all_passed(names):
    return {n: "passed" for n in names}


def test_everything_passing_is_one(tmp_path):
    value, _, out = grade(tmp_path, all_passed(F2P + P2P), F2P, P2P)
    assert value == 1.0
    assert "feature tests passed: 4/4" in out
    assert "regression tests failing: 0/2" in out


def test_nothing_fixed_yet_is_zero(tmp_path):
    """The nop agent: old tests still pass, every feature test fails."""
    outcomes = {**all_passed(P2P), **{n: "failed" for n in F2P}}
    value, _, out = grade(tmp_path, outcomes, F2P, P2P)
    assert value == 0.0
    assert "feature tests passed: 0/4" in out
    assert out.count("FEATURE-FAIL") == 4


def test_partial_feature_progress_is_the_share_passing(tmp_path):
    outcomes = {**all_passed(P2P), "t::feature_a": "passed", "t::feature_b": "passed",
                "t::feature_c": "failed", "t::feature_d": "failed"}
    value, _, out = grade(tmp_path, outcomes, F2P, P2P)
    assert value == 0.5
    assert "feature tests passed: 2/4" in out


def test_one_regression_forces_zero_even_if_every_feature_passes(tmp_path):
    outcomes = {**all_passed(F2P + P2P), "t::old_b": "failed"}
    value, _, out = grade(tmp_path, outcomes, F2P, P2P)
    assert value == 0.0
    assert "regression tests failing: 1/2" in out
    assert "REGRESSION t::old_b -> failed" in out


def test_a_missing_regression_test_counts_as_a_regression(tmp_path):
    """A test that never ran (crash, collection error, deleted test) must not be read as a pass."""
    outcomes = all_passed(F2P + ["t::old_a"])  # t::old_b absent
    value, _, out = grade(tmp_path, outcomes, F2P, P2P)
    assert value == 0.0
    assert "REGRESSION t::old_b -> missing" in out


def test_a_missing_feature_test_counts_as_not_passed(tmp_path):
    outcomes = all_passed(["t::feature_a", "t::feature_b", "t::feature_c"] + P2P)  # t::feature_d absent
    value, _, out = grade(tmp_path, outcomes, F2P, P2P)
    assert value == 0.75
    assert "FEATURE-FAIL t::feature_d -> missing" in out


@pytest.mark.parametrize("status", ["failed", "error", "skipped", "xfailed", "xpassed", "", "PASSED"])
def test_only_the_exact_word_passed_counts(tmp_path, status):
    outcomes = {**all_passed(F2P + P2P), "t::feature_a": status}
    value, _, _ = grade(tmp_path, outcomes, F2P, P2P)
    assert value == 0.75


@pytest.mark.parametrize("status", ["skipped", "error", "xfailed"])
def test_a_regression_test_that_is_not_passed_forces_zero(tmp_path, status):
    outcomes = {**all_passed(F2P + P2P), "t::old_a": status}
    value, _, _ = grade(tmp_path, outcomes, F2P, P2P)
    assert value == 0.0


def test_extra_outcomes_outside_the_two_lists_are_ignored(tmp_path):
    outcomes = {**all_passed(F2P + P2P), "t::unrelated_new_test": "failed"}
    value, _, _ = grade(tmp_path, outcomes, F2P, P2P)
    assert value == 1.0


def test_reward_file_is_one_number_and_a_newline(tmp_path):
    _, raw, _ = grade(tmp_path, all_passed(F2P + P2P), F2P, P2P)
    assert raw == "1.0\n"
    _, raw, _ = grade(tmp_path, {**all_passed(P2P)}, F2P, P2P)
    assert raw == "0.0\n"


def test_long_regression_list_is_cut_to_twenty_lines(tmp_path):
    p2p = [f"t::old_{i}" for i in range(30)]
    value, _, out = grade(tmp_path, {}, F2P, p2p)
    assert value == 0.0
    assert "regression tests failing: 30/30" in out
    assert out.count("  REGRESSION ") == 20


def test_the_grader_is_stdlib_only():
    """It runs inside the verifier container next to the tests, so it may not import anything third-party."""
    imports = [ln.split()[1].split(".")[0] for ln in GRADER.read_text(encoding="utf-8").splitlines()
               if ln.startswith(("import ", "from "))]
    assert set(imports) <= {"json", "sys"}


@pytest.mark.parametrize("task", sorted((ROOT / "tasks" / "click-cf19179").iterdir()), ids=lambda p: p.name)
def test_every_shipped_task_carries_the_exact_template_grader(task):
    assert (task / "tests" / "grade.py").read_bytes() == GRADER.read_bytes()
