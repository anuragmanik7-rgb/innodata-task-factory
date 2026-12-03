"""Stage 4: turn one candidate into a complete task spec.

contract -> tests (from the contract only) -> reference patch (repair loop against the tests and
the existing suite) -> instruction.md (from contract + tests) -> fairness review.

Every model call goes through tfactory.llm (Claude Sonnet 5.5, ledgered, capped, cached).
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from .. import llm, runner, sandbox
from ..repo import RepoView
from . import mine, package

MAX_SOLVER_ROUNDS = 5
MAX_REVIEW_ROUNDS = 2
MIN_FEATURE_TESTS = 8
EDITABLE_PREFIXES = ("src/", "docs/")
EDITABLE_FILES = ("CHANGES.md",)


class Rejected(RuntimeError):
    """The candidate could not be turned into a valid task; the orchestrator moves to the next one."""


# ---------------------------------------------------------------- parsing
# The terminator is matched loosely: models sometimes write "===END===" or split it over two lines.
_BLOCK = re.compile(
    r"^=== (EDIT|FILE): (.+?) ===[ \t]*\n(.*?)(?:^===[ \t]*\n?[ \t]*END[ \t]*===|(?=^=== (?:EDIT|FILE): )|\Z)",
    re.M | re.S,
)
_HUNK = re.compile(r"<<<<<<< OLD\n(.*?)\n=======\n(.*?)\n?>>>>>>> NEW", re.S)


def _strip_fence(text: str) -> str:
    m = re.match(r"^\s*```[a-zA-Z]*\n(.*?)\n```\s*$", text, re.S)
    return m.group(1) if m else text


def parse_blocks(text: str) -> tuple[dict[str, list[tuple[str, str]]], dict[str, str]]:
    edits: dict[str, list[tuple[str, str]]] = {}
    files: dict[str, str] = {}
    for kind, path, body in _BLOCK.findall(text):
        path = path.strip().replace("\\", "/")
        if kind == "EDIT":
            hunks = _HUNK.findall(body)
            if not hunks:
                raise ValueError(f"EDIT block for {path} has no OLD/NEW hunk")
            edits.setdefault(path, []).extend(hunks)
        else:
            files[path] = _strip_fence(body).rstrip("\n") + "\n"
    return edits, files


def _editable(path: str) -> bool:
    return path in EDITABLE_FILES or path.startswith(EDITABLE_PREFIXES)


def build_patch(view: RepoView, edits: dict, new_files: dict[str, str]) -> str:
    """Apply edit blocks to the base files in a scratch git repo and return a real `git diff`."""
    for path in list(edits) + list(new_files):
        if not _editable(path):
            raise ValueError(f"not allowed to change {path} (only src/, docs/ and CHANGES.md)")
    tmp = Path(tempfile.mkdtemp(prefix="tfactory-patch-"))
    try:
        sandbox.git(tmp, "init", "-q")
        sandbox.git(tmp, "config", "core.autocrlf", "false")
        originals: dict[str, str] = {}
        for path in edits:
            text = view.read(path)
            if text is None:
                raise ValueError(f"EDIT of {path}: file does not exist at the base commit")
            originals[path] = text
            _write(tmp / path, text)
        for path in new_files:
            if view.exists(path):
                raise ValueError(f"FILE {path} already exists; use EDIT blocks to change existing files")
        sandbox.git(tmp, "add", "-A")
        ident = ["-c", "user.name=tfactory", "-c", "user.email=tfactory@example.invalid"]
        if originals:
            sandbox.git(tmp, *ident, "commit", "-q", "-m", "base")
        else:
            sandbox.git(tmp, *ident, "commit", "-q", "--allow-empty", "-m", "base")

        for path, hunks in edits.items():
            text = originals[path]
            for i, (old, new) in enumerate(hunks, 1):
                n = text.count(old)
                if n != 1:
                    first = old.strip().splitlines()[0][:100] if old.strip() else "<empty>"
                    raise ValueError(
                        f"EDIT of {path}, hunk {i}: OLD text {'not found' if n == 0 else f'occurs {n} times'} "
                        f"(starts with: {first!r}). Copy it exactly from the file and make it unique."
                    )
                text = text.replace(old, new, 1)
            _write(tmp / path, text)
        for path, content in new_files.items():
            _write(tmp / path, content)
        sandbox.git(tmp, "add", "-A")
        patch = sandbox.git(tmp, "diff", "--cached", "--binary", "HEAD", strip=False)
        if not patch.strip():
            raise ValueError("the edits produce no change")
        return patch.replace("\r\n", "\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


# ---------------------------------------------------------------- helpers
def files_block(view: RepoView, paths: list[str], max_chars: int = 320_000) -> str:
    parts, used = [], 0
    for p in paths:
        text = view.read(p)
        if text is None:
            continue
        note = ""
        if p == "CHANGES.md":
            text = "\n".join(text.splitlines()[:30]) + "\n"
            note = " (first 30 lines only; edits are applied to the whole file)"
        if used + len(text) > max_chars:
            raise Rejected(f"context too large with {p}")
        used += len(text)
        parts.append(f"--- {p}{note} ---\n{text}")
    return "\n".join(parts)


_ASCII_MAP = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "→": "->", "…": "...", " ": " "})


def _ascii(text: str) -> str:
    return text.translate(_ASCII_MAP)


def _h(text: str) -> str:
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:8]


def _call(purpose: str, user: str, *, max_tokens: int, effort: str = "medium") -> str:
    try:
        return llm.complete(purpose, mine.system_prompt(), user, max_tokens=max_tokens, effort=effort).text
    except (llm.LLMTruncated, llm.LLMRefusal) as exc:
        raise Rejected(f"{purpose}: {exc}") from exc


def _failure_excerpt(log_path: Path, limit: int = 7000) -> str:
    if not log_path.exists():
        return "(no pytest log)"
    text = log_path.read_text(encoding="utf-8", errors="replace")
    start = text.find("= FAILURES =")
    if start == -1:
        start = text.find("= ERRORS =")
    body = text[start:] if start != -1 else text[-limit:]
    return body[:limit]


def _style_example(view: RepoView) -> str:
    text = view.read("tests/test_types.py") or view.read("tests/test_options.py") or ""
    return "\n".join(text.splitlines()[:70])


# ---------------------------------------------------------------- stages
def write_contract(cand: dict, view: RepoView, tag: str) -> dict:
    wanted = list(dict.fromkeys(cand["affected_files"] + ["src/click/__init__.py", "CHANGES.md"]))
    user = mine.prompt("spec", CANDIDATE=json.dumps({k: v for k, v in cand.items() if k != "novelty"}, indent=1),
                       FILES=files_block(view, wanted))
    for attempt in range(2):
        try:
            data = llm.extract_json(_call(f"spec-{cand['id']}-{attempt}", user, max_tokens=14000))
            if isinstance(data, dict) and data.get("contract"):
                files = [f for f in data.get("files_to_change", []) if view.exists(f)]
                for must in ("CHANGES.md",):
                    if must not in files:
                        files.append(must)
                data["files_to_change"] = files
                return data
        except (ValueError, json.JSONDecodeError):
            pass
        user += "\n\nYour previous reply was not valid JSON with a `contract` field. Reply with the JSON object only.\n"
    raise Rejected("could not obtain a contract")


def write_tests(cand: dict, contract: str, view: RepoView, test_path: str, feedback: str = "") -> dict[str, str]:
    user = mine.prompt("tests", TEST_PATH=test_path, STYLE_EXAMPLE=_style_example(view),
                       CONTRACT=contract, FEEDBACK=feedback)
    text = _call(f"tests-{cand['id']}-{_h(feedback)}", user, max_tokens=24000)
    _, files = parse_blocks(text)
    if test_path not in files:
        raise Rejected("test writer did not produce the requested file")
    source = files[test_path]
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise Rejected(f"generated tests are not valid Python: {exc}") from exc
    n_tests = sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test") for n in ast.walk(tree))
    if n_tests < 6:
        raise Rejected(f"only {n_tests} test functions generated")
    return {test_path: source}


def solve(
    cand: dict, contract: dict, view: RepoView, image: str, tests: dict[str, str], test_path: str,
    baseline_passing: set[str], evidence: Path,
) -> tuple[str, dict[str, str], list[dict]]:
    """Repair loop. Returns (patch, tests, round log). Tests may be corrected when the solver disputes them."""
    rounds: list[dict] = []
    feedback = ""
    patch = ""
    for n in range(1, MAX_SOLVER_ROUNDS + 1):
        rd = {"round": n}
        rounds.append(rd)
        user = mine.prompt(
            "solve", CONTRACT=contract["contract"], TESTS=tests[test_path],
            FILES=files_block(view, contract["files_to_change"]), FEEDBACK=feedback,
        )
        text = _call(f"solve-{cand['id']}-r{n}", user, max_tokens=32000)
        disputes = re.findall(r"^TEST-DISPUTE:\s*(.+)$", text, re.M)
        rd["disputes"] = disputes
        try:
            edits, new_files = parse_blocks(text)
            patch = build_patch(view, edits, new_files)
        except ValueError as exc:
            rd["error"] = str(exc)
            feedback = f"Your previous answer could not be applied: {exc}\nFix this and send the complete change again."
            continue
        rd["patch_lines"] = patch.count("\n")

        logdir = evidence / "rounds" / f"round-{n}"
        outcomes = runner.run_suite(image, patch=patch, feature_files=tests, keep_logs_in=logdir / "feature", targets=[test_path])
        mine_ids = {k: v for k, v in outcomes.items() if k.startswith(test_path)}
        failed = sorted(k for k, v in mine_ids.items() if v != "passed")
        rd["feature_tests"] = {"total": len(mine_ids), "failed": len(failed)}
        if not mine_ids:
            feedback = "The test module did not collect with your change:\n" + _failure_excerpt(logdir / "feature" / "pytest.log")
            continue
        if failed:
            rd["failed_ids"] = failed[:30]
            feedback = (
                "Your previous change was applied, but these tests fail:\n" + "\n".join(failed[:25])
                + "\n\nPytest output:\n" + _failure_excerpt(logdir / "feature" / "pytest.log")
                + "\n\nIf a failing test contradicts the contract or asserts something the contract does not say, "
                "start your answer with one line `TEST-DISPUTE: <test name>: <reason>` for each such test (I will have the "
                "tests corrected), and still send the complete change. Otherwise fix your implementation."
            )
            if disputes:
                tests = write_tests(cand, contract["contract"], view, test_path,
                                    feedback="Corrections requested by the implementer (apply only the justified ones, "
                                             "keep everything else):\n" + "\n".join(disputes))
                rd["tests_revised"] = True
            continue

        full = runner.run_suite(image, patch=patch, feature_files=tests, keep_logs_in=logdir / "full")
        regressions = sorted(t for t in baseline_passing if full.get(t) != "passed")
        rd["regressions"] = len(regressions)
        if regressions:
            feedback = (
                "Your change makes the feature tests pass but breaks existing tests:\n" + "\n".join(regressions[:25])
                + "\n\nPytest output:\n" + _failure_excerpt(logdir / "full" / "pytest.log")
                + "\n\nFix the implementation without changing existing behaviour."
            )
            continue
        verdict = review_patch(contract["contract"], patch, cand["id"], n)
        rd["patch_review"] = verdict
        if verdict["verdict"] != "ok":
            feedback = (
                "Your change passes every test, but a code reviewer rejected it as unrealistic for a real pull request:\n"
                + "\n".join(f"- {i.get('file')}: {i.get('what')} ({i.get('why')})" for i in verdict["issues"])
                + "\n\nImplement the feature the way a maintainer would, without workarounds whose only purpose is to keep "
                "tests passing. If an existing test truly cannot pass with a faithful implementation of the contract, "
                "say so with a TEST-DISPUTE line."
            )
            continue
        rd["ok"] = True
        return patch, tests, rounds
    raise Rejected("reference solution did not converge: " + json.dumps(rounds[-1])[:400])


def review_patch(contract: str, patch: str, cand_id: str, n: int) -> dict:
    """Maintainer-style review of the reference patch: reject workarounds that only exist to satisfy tests."""
    user = mine.prompt("patch_review", CONTRACT=contract, PATCH=patch)
    try:
        data = llm.extract_json(_call(f"patch-review-{cand_id}-{n}", user, max_tokens=8000, effort="medium"))
    except (ValueError, json.JSONDecodeError):
        return {"verdict": "ok", "issues": [], "note": "reviewer reply was not valid JSON; treated as ok"}
    data.setdefault("issues", [])
    data["verdict"] = "ok" if not data["issues"] else "revise"
    return data


def write_instruction(cand: dict, contract: str, tests: dict[str, str], tag: str, feedback: str = "") -> str:
    user = mine.prompt("instruction", TAG=tag, CONTRACT=contract, TESTS="\n\n".join(tests.values()), FEEDBACK=feedback)
    text = _call(f"instruction-{cand['id']}-{_h(feedback)}", user, max_tokens=12000)
    return _strip_fence(text.strip()) + "\n"


def review(instruction: str, tests: dict[str, str], cand_id: str, n: int) -> dict:
    user = mine.prompt("review", INSTRUCTION=instruction, TESTS="\n\n".join(tests.values()))
    try:
        data = llm.extract_json(_call(f"review-{cand_id}-{n}", user, max_tokens=10000))
    except (ValueError, json.JSONDecodeError):
        return {"verdict": "revise", "gaps": [{"test": "?", "asserts": "?", "missing_or_conflicting": "reviewer reply was not valid JSON"}]}
    data.setdefault("gaps", [])
    data["verdict"] = "ok" if not data["gaps"] else "revise"
    return data


def synthesize(cand: dict, state: dict, repo: Path, evidence: Path, baseline_passing: set[str]) -> dict:
    view = RepoView(repo, state["commit"])
    tag = state.get("tag") or state["commit"][:7]
    cand = {**cand, "title": _ascii(cand["title"]), "summary": _ascii(cand["summary"])}
    evidence.mkdir(parents=True, exist_ok=True)
    test_path = f"tests/test_{cand['id'].replace('-', '_')}.py"

    contract = write_contract(cand, view, tag)
    (evidence / "contract.md").write_text(contract["contract"], encoding="utf-8")

    tests = write_tests(cand, contract["contract"], view, test_path)
    patch, tests, rounds = solve(cand, contract, view, state["image"], tests, test_path, baseline_passing, evidence)

    instruction = write_instruction(cand, contract["contract"], tests, tag)
    reviews = []
    for n in range(MAX_REVIEW_ROUNDS + 1):
        leak = None
        try:
            package.check_spec({
                "id": cand["id"], "title": cand["title"], "summary": cand["summary"], "instruction_md": instruction,
                "solution_patch": patch, "feature_files": tests,
            })
        except ValueError as exc:
            leak = str(exc)
        verdict = review(instruction, tests, cand["id"], n) if not leak else {"verdict": "revise", "gaps": [], "leak": leak}
        reviews.append(verdict)
        if verdict["verdict"] == "ok":
            break
        if n == MAX_REVIEW_ROUNDS:
            raise Rejected("instruction still leaves test assertions unpinned after revisions")
        problems = leak or "\n".join(
            f"- {g.get('test')}: asserts {g.get('asserts')}; description lacks/contradicts: {g.get('missing_or_conflicting')}"
            for g in verdict["gaps"]
        )
        instruction = write_instruction(
            cand, contract["contract"], tests, tag,
            feedback="A reviewer found problems with your previous description:\n" + problems
            + "\nFix every one of them. Keep everything else. Previous description:\n" + instruction,
        )

    (evidence / "review.json").write_text(json.dumps(reviews, indent=1), encoding="utf-8")
    (evidence / "synthesis.json").write_text(json.dumps({"candidate": cand["id"], "rounds": rounds}, indent=1), encoding="utf-8")
    return {
        "id": cand["id"],
        "title": cand["title"],
        "summary": cand["summary"],
        "difficulty": cand.get("difficulty", "medium"),
        "keywords": [cand["axis"], cand["kind"]],
        "instruction_md": instruction,
        "solution_patch": patch,
        "feature_files": tests,
        "axis": cand["axis"],
        "check_terms": cand["check_terms"],
    }
