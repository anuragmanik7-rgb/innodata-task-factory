"""Stage 4: turn one candidate into a complete task spec.

contract -> tests (from the contract only) -> reference patch (repair loop against the tests and
the existing suite) -> mutation-guided test strengthening -> instruction.md (from the contract only)
-> fairness review (each unpinned assertion is either described or dropped from the tests).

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
from . import mine, mutate, package

MAX_SOLVER_ROUNDS = 5
MAX_REVIEW_ROUNDS = 2
MAX_STRENGTHEN_ROUNDS = 1
INSTRUCTION_TARGET_CHARS = 4500  # a feature request, not a transcript of the tests
INSTRUCTION_MAX_CHARS = 6500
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


_COMPLEMENT = {ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In}


def tautologies(source: str) -> list[int]:
    """Line numbers of assertions that can never fail, e.g. `assert x is None or x is not None`."""
    bad = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Assert):
            continue
        test = node.test
        if isinstance(test, ast.Constant) and test.value:
            bad.append(node.lineno)
        elif isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], (ast.Eq, ast.Is)) \
                and ast.dump(test.left) == ast.dump(test.comparators[0]):
            bad.append(node.lineno)
        elif isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
            seen = {}
            for value in test.values:
                if isinstance(value, ast.Compare) and len(value.ops) == 1 and type(value.ops[0]) in _COMPLEMENT:
                    key = (ast.dump(value.left), ast.dump(value.comparators[0]))
                    if _COMPLEMENT[type(value.ops[0])] in seen.get(key, set()):
                        bad.append(node.lineno)
                    seen.setdefault(key, set()).add(type(value.ops[0]))
    return sorted(set(bad))


def write_tests(cand: dict, contract: str, view: RepoView, test_path: str, feedback: str = "") -> dict[str, str]:
    for attempt in range(2):
        user = mine.prompt("tests", TEST_PATH=test_path, STYLE_EXAMPLE=_style_example(view),
                           CONTRACT=contract, FEEDBACK=feedback)
        text = _call(f"tests-{cand['id']}-{_h(feedback)}", user, max_tokens=24000)
        _, files = parse_blocks(text)
        if test_path not in files:
            raise Rejected("test writer did not produce the requested file")
        source = files[test_path]
        try:
            bad = tautologies(source)
        except SyntaxError:
            bad = []  # reported below
        if not bad:
            break
        feedback += ("\n\nThese assertions in your previous file can never fail (line numbers): " + ", ".join(map(str, bad))
                     + ". Replace each with a real check of the contract or delete it. Previous file:\n" + source)
    else:
        raise Rejected(f"tests contain assertions that can never fail (lines {bad})")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise Rejected(f"generated tests are not valid Python: {exc}") from exc
    n_tests = sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test") for n in ast.walk(tree))
    if n_tests < 6:
        raise Rejected(f"only {n_tests} test functions generated")
    return {test_path: source}


def feature_tests_pass(state: dict, patch: str, tests: dict[str, str], test_path: str) -> bool:
    outcomes = runner.run_suite(state["image"], patch=patch, feature_files=tests, targets=[test_path])
    mine_ids = {k: v for k, v in outcomes.items() if k.startswith(test_path)}
    return bool(mine_ids) and all(v == "passed" for v in mine_ids.values()) and len(mine_ids) >= MIN_FEATURE_TESTS


def strengthen(cand: dict, contract: str, view: RepoView, state: dict, tests: dict[str, str], test_path: str,
               patch: str) -> tuple[dict[str, str], list[dict]]:
    """Mutation-guided test strengthening (best effort).

    Break the reference solution one line at a time; every change no test notices points at behaviour the
    tests do not pin (for example an enumerated unit that is never exercised). The test writer is shown the
    survivors once and may add tests for those that follow from the contract. The new file is kept only if
    it still passes with the reference solution.
    """
    log: list[dict] = []
    for n in range(1, MAX_STRENGTHEN_ROUNDS + 1):
        result = mutate.run({"id": cand["id"], "solution_patch": patch, "feature_files": tests}, state, None, image=state["image"])
        survivors = [m for m in result["mutants"] if m["status"] == "survived"]
        entry = {"round": n, "mutants": result["total"], "killed": result["killed"], "survivors": len(survivors)}
        log.append(entry)
        if not survivors:
            break
        listing = "\n".join(f"- {m['file']} line {m['line']} ({m['operator']}): {m['source']}" for m in survivors[:12])
        feedback = (
            "Your tests pass against the reference implementation, but mutation testing changed it in these small ways and no test "
            "noticed:\n" + listing + "\n\nAdd tests for every one of these that reflects behaviour stated in the contract (for example "
            "an enumerated unit, option, default, branch or error case that no test exercises). Skip a change only if it alters no "
            "observable behaviour. Keep all existing tests that are correct. Your current file:\n" + tests[test_path]
        )
        try:
            stronger = write_tests(cand, contract, view, test_path, feedback=feedback)
        except Rejected as exc:
            entry["note"] = f"strengthening skipped: {exc}"
            break
        if stronger == tests:
            entry["note"] = "the test writer changed nothing (survivors judged equivalent or not stated in the contract)"
            break
        if feature_tests_pass(state, patch, stronger, test_path):
            entry["accepted"] = True
            tests = stronger
        else:
            entry["accepted"] = False
            entry["note"] = "strengthened tests did not pass with the reference solution; kept the original tests"
            break
    return tests, log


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
    for attempt in range(2):
        try:
            data = llm.extract_json(_call(f"patch-review-{cand_id}-{n}{'b' * attempt}", user, max_tokens=8000, effort="medium"))
            break
        except (ValueError, json.JSONDecodeError):
            user += "\n\nReply with the JSON object only.\n"
    else:
        raise Rejected("the patch reviewer did not return readable JSON twice; the patch is not accepted unreviewed")
    data.setdefault("issues", [])
    data["verdict"] = "ok" if not data["issues"] else "revise"
    return data


def write_instruction(cand: dict, contract: str, tag: str, feedback: str = "") -> str:
    """The description is written from the contract alone; the tests are never shown to the writer."""
    user = mine.prompt("instruction", TAG=tag, CONTRACT=contract, FEEDBACK=feedback,
                       TARGET_CHARS=str(INSTRUCTION_TARGET_CHARS), MAX_CHARS=str(INSTRUCTION_MAX_CHARS))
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

    tests, strengthening = strengthen(cand, contract["contract"], view, state, tests, test_path, patch)

    instruction = write_instruction(cand, contract["contract"], tag)
    reviews = []
    dropped_assertions: list[dict] = []
    for n in range(MAX_REVIEW_ROUNDS + 1):
        leak = None
        try:
            package.check_spec({
                "id": cand["id"], "title": cand["title"], "summary": cand["summary"], "instruction_md": instruction,
                "solution_patch": patch, "feature_files": tests,
            })
        except ValueError as exc:
            leak = str(exc)
        if not leak and len(instruction) > INSTRUCTION_MAX_CHARS:
            leak = (f"the description is {len(instruction)} characters; it must stay under {INSTRUCTION_MAX_CHARS} (aim for "
                    f"{INSTRUCTION_TARGET_CHARS}). Remove lists of scenarios and detail a maintainer would not write.")
        verdict = review(instruction, tests, cand["id"], n) if not leak else {"verdict": "revise", "gaps": [], "leak": leak}
        reviews.append(verdict)
        if verdict["verdict"] == "ok":
            break
        if n == MAX_REVIEW_ROUNDS:
            raise Rejected("instruction still leaves test assertions unpinned after revisions")
        gaps = verdict["gaps"]
        drop = [g for g in gaps if str(g.get("resolution", "describe")).lower() == "drop"]
        describe = [g for g in gaps if g not in drop]
        if drop:
            # An incidental detail is not worth padding the description with: loosen or remove the assertion instead,
            # and keep the change only if the tests still pass with the reference solution.
            wanted = "\n".join(f"- {g.get('test')}: {g.get('asserts')} ({g.get('suggestion', 'remove or loosen')})" for g in drop)
            try:
                looser = write_tests(
                    cand, contract["contract"], view, test_path,
                    feedback="The task description will NOT mention the following details, so the tests must not pin them. Remove or loosen "
                             "exactly these assertions and keep everything else unchanged:\n" + wanted + "\nYour current file:\n" + tests[test_path],
                )
                ok = looser != tests and feature_tests_pass(state, patch, looser, test_path)
            except Rejected:
                ok = False
            if ok:
                tests = looser
                dropped_assertions += [{"test": g.get("test"), "asserts": g.get("asserts")} for g in drop]
            else:
                describe += drop  # could not loosen the tests safely: the description must carry the detail after all
        if not describe and not leak and drop:
            continue  # only the tests changed; review again
        problems = leak or "\n".join(
            f"- {g.get('test')}: asserts {g.get('asserts')}; description lacks/contradicts: {g.get('missing_or_conflicting')}. "
            f"Suggested addition: {g.get('suggestion', '')}"
            for g in describe
        )
        instruction = write_instruction(
            cand, contract["contract"], tag,
            feedback="A reviewer found problems with your previous description:\n" + problems
            + "\nAdd one short, precise sentence or bullet per problem (do not list test scenarios) and keep the description under "
            + f"{INSTRUCTION_TARGET_CHARS} characters. Keep everything else. Previous description:\n" + instruction,
        )

    (evidence / "review.json").write_text(json.dumps(reviews, indent=1), encoding="utf-8")
    (evidence / "synthesis.json").write_text(
        json.dumps({"candidate": cand["id"], "rounds": rounds, "strengthening": strengthening,
                    "assertions_dropped_as_unpinned": dropped_assertions, "instruction_chars": len(instruction)}, indent=1),
        encoding="utf-8")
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
