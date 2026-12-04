"""Environment failures stop the run; candidate failures are replaced. Docker preflight gives a clear message."""

import json
import subprocess

import pytest

from tfactory import config, llm, sandbox
from tfactory.stages import orchestrate


def test_classification_of_failures():
    up = lambda: True  # noqa: E731
    down = lambda: False  # noqa: E731
    paging = OSError(22, "The paging file is too small for this operation to complete")
    assert sandbox.is_infrastructure_failure(paging, probe_docker=up)
    assert sandbox.is_infrastructure_failure(MemoryError(), probe_docker=up)
    assert sandbox.is_infrastructure_failure(sandbox.InfrastructureError("docker create failed"), probe_docker=up)
    assert sandbox.is_infrastructure_failure(PermissionError("access denied"), probe_docker=up)
    # candidate problems stay replaceable while Docker answers
    assert not sandbox.is_infrastructure_failure(RuntimeError("validation matrix failed: oracle=0.0"), probe_docker=up)
    assert not sandbox.is_infrastructure_failure(FileNotFoundError("src/pkg/missing.py"), probe_docker=up)
    assert not sandbox.is_infrastructure_failure(ValueError("reply was not valid JSON"), probe_docker=up)
    assert not sandbox.is_infrastructure_failure(subprocess.TimeoutExpired("pytest", 900), probe_docker=up)
    # ... unless the Docker daemon stopped answering meanwhile
    assert sandbox.is_infrastructure_failure(RuntimeError("docker build failed"), probe_docker=down)


def test_preflight_without_docker_binary(monkeypatch):
    monkeypatch.setattr(sandbox.shutil, "which", lambda name: None)
    monkeypatch.setattr(sandbox.os.path, "exists", lambda p: False)
    with pytest.raises(sandbox.InfrastructureError, match="docker not found"):
        sandbox.check_docker()


def test_preflight_daemon_down(monkeypatch):
    monkeypatch.setattr(sandbox, "docker_bin", lambda: "docker")
    monkeypatch.setattr(sandbox.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a[0], 1, "", "Cannot connect to the Docker daemon at unix:///var/run/docker.sock"))
    with pytest.raises(sandbox.InfrastructureError, match="Start Docker"):
        sandbox.check_docker()
    assert sandbox.docker_reachable() is False


def test_cli_reports_environment_problem_with_exit_code_3(monkeypatch, capsys):
    from tfactory import cli

    def down():
        raise sandbox.InfrastructureError("Docker is not reachable (test)")

    monkeypatch.setattr(sandbox, "check_docker", down)
    assert cli.main(["build", "--repo", ".", "--id", "x"]) == 3
    assert "Docker is not reachable" in capsys.readouterr().err


def _fake_run(tmp_path, monkeypatch, build_one):
    """orchestrate.run with every model, git and Docker step replaced by stubs."""
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(llm, "LEDGER", tmp_path / "evidence" / "llm_ledger.jsonl")
    (tmp_path / "evidence").mkdir()
    run_dir = tmp_path / "runs" / "current"
    run_dir.mkdir(parents=True)
    (run_dir / "state.json").write_text(json.dumps({"commit": "c" * 40, "repo_name": "pkg"}), encoding="utf-8")
    cands = [{"id": f"cand-{i}", "axis": f"area-{i}", "change_kind": f"kind-{i}", "difficulty": "easy"} for i in range(3)]
    monkeypatch.setattr(orchestrate, "RepoView", lambda repo, commit: None)
    monkeypatch.setattr(orchestrate, "project_facts", lambda view, state: {})
    monkeypatch.setattr(orchestrate.mine, "mine", lambda *a, **k: {"accepted": cands, "dropped_not_novel": [], "malformed": []})
    monkeypatch.setattr(orchestrate.select, "ordered_queue", lambda accepted, run_dir, facts: list(accepted))
    monkeypatch.setattr(orchestrate.select, "structural_conflicts", lambda *a: [])
    monkeypatch.setattr(orchestrate.select, "novelty_check", lambda *a: {"exists_already": False})
    monkeypatch.setattr(orchestrate.select, "mechanic_check", lambda *a: {"conflict": False})
    monkeypatch.setattr(orchestrate.select, "diversity_report", lambda *a: {})
    monkeypatch.setattr(orchestrate.sandbox, "docker_reachable", lambda: True)
    monkeypatch.setattr(orchestrate, "build_one", build_one)
    return run_dir


def _built(cand):
    return {"id": cand["id"], "lists": {"fail_to_pass": 8, "pass_to_pass": 100},
            "mutation": {"score": 1.0, "killed": 10, "total": 10}, "llm_cost_usd": 0.0, "seconds": 1}


def test_environment_error_stops_the_run(tmp_path, monkeypatch):
    calls = []

    def build_one(cand, *a):
        calls.append(cand["id"])
        raise OSError(1455, "The paging file is too small for this operation to complete")

    run_dir = _fake_run(tmp_path, monkeypatch, build_one)
    with pytest.raises(sandbox.InfrastructureError, match="environment, not the candidate"):
        orchestrate.run(tmp_path, run_dir, tmp_path / "tasks", count=1)
    assert calls == ["cand-0"]  # no second candidate was tried
    decisions = json.loads((tmp_path / "evidence" / "stages" / "selection.json").read_text(encoding="utf-8"))
    assert decisions[-1]["outcome"] == "stopped (infrastructure failure)"
    assert not (tmp_path / "evidence" / "cand-0" / "failure.txt").exists()  # not recorded as a failed candidate


def test_candidate_failure_is_replaced(tmp_path, monkeypatch):
    def build_one(cand, *a):
        if cand["id"] == "cand-0":
            raise RuntimeError("validation matrix failed: nop=0.0 oracle=0.0 lint_ok=True")
        return _built(cand)

    run_dir = _fake_run(tmp_path, monkeypatch, build_one)
    summary = orchestrate.run(tmp_path, run_dir, tmp_path / "tasks", count=1)
    assert [b["id"] for b in summary["built"]] == ["cand-1"]
    assert summary["log"][0]["status"] == "failed"
    assert (tmp_path / "evidence" / "cand-0" / "failure.txt").exists()
