"""`tfactory run --exclude ID`: the operator rules a candidate out before the gate; the run is otherwise unchanged."""

import json

from tfactory.stages import orchestrate


def _fake_run(tmp_path, monkeypatch, exclude):
    cands = [{"id": i, "axis": f"area-{i}", "change_kind": "k", "difficulty": "medium"} for i in ("a", "b", "c")]
    root = tmp_path / "root"
    (root / "evidence").mkdir(parents=True)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "state.json").write_text(json.dumps({"commit": "0" * 40, "repo_name": "x"}), encoding="utf-8")
    monkeypatch.setattr(orchestrate.config, "ROOT", root)
    monkeypatch.setattr(orchestrate, "RepoView", lambda *a, **k: None)
    monkeypatch.setattr(orchestrate, "project_facts", lambda *a, **k: {})
    monkeypatch.setattr(orchestrate.mine, "mine", lambda *a, **k: {"accepted": cands * 4, "dropped_not_novel": [], "malformed": []})
    monkeypatch.setattr(orchestrate.select, "ordered_queue", lambda accepted, *a: cands)
    monkeypatch.setattr(orchestrate.select, "structural_conflicts", lambda *a: [])
    monkeypatch.setattr(orchestrate.select, "novelty_check", lambda *a: {"exists_already": False})
    monkeypatch.setattr(orchestrate.select, "mechanic_check", lambda *a: {"conflict": False})
    monkeypatch.setattr(orchestrate.select, "diversity_report", lambda *a: {})
    built = []

    def build_one(cand, *a):
        built.append(cand["id"])
        return {"id": cand["id"], "lists": {"fail_to_pass": 1, "pass_to_pass": 1}, "mutation": {"killed": 1, "total": 1, "score": 1.0},
                "llm_cost_usd": 0, "seconds": 0}

    monkeypatch.setattr(orchestrate, "build_one", build_one)
    summary = orchestrate.run(tmp_path, run_dir, tmp_path / "tasks", count=2, exclude=exclude)
    selection = json.loads((root / "evidence" / "stages" / "selection.json").read_text(encoding="utf-8"))
    return built, summary, selection


def test_no_exclude_builds_in_queue_order(tmp_path, monkeypatch):
    built, summary, _ = _fake_run(tmp_path, monkeypatch, ())
    assert built == ["a", "b"]
    assert summary["options"] == {"count": 2, "exclude": []}


def test_excluded_candidate_is_skipped_and_recorded(tmp_path, monkeypatch):
    built, summary, selection = _fake_run(tmp_path, monkeypatch, ("b",))
    assert built == ["a", "c"]
    assert summary["options"]["exclude"] == ["b"]
    assert any(d["id"] == "b" and "excluded by the operator" in d["decision"] for d in selection)
    assert any(e["id"] == "b" and e["status"] == "skipped" for e in summary["log"])
