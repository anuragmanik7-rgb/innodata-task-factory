"""Stage 4: turn one candidate into a complete task spec.

contract -> tests (from the contract only; behavioural lint) -> reference patch (repair loop against the tests and
the existing suite) -> mutation-guided test strengthening -> instruction.md (from the contract only; instruction lint)
-> fairness review (each unpinned assertion is either described or dropped from the tests; implementation details are
always dropped).

Every model call goes through tfactory.llm (Claude Sonnet 5.5, ledgered, capped, cached). Every prompt is built only from
the repository at the commit, earlier model replies and normalised test output, so the same inputs give the same
requests (exact replay).
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from .. import config, lint, llm, progress, runner, sandbox
from ..repo import RepoView, project_facts
from . import mine, mutate, package

MAX_SOLVER_ROUNDS = 5
MAX_REVIEW_ROUNDS = 3
MAX_TEST_ATTEMPTS = 3
INSTRUCTION_TARGET_CHARS = 4000  # a feature request, not a transcript of the tests
INSTRUCTION_MAX_CHARS = 6500
# Opt-in "issue" style (`tfactory run --issue-style ID`, `tfactory build --issue-style`): the description is written like
# an issue a user of the library would open (shorter, first person, no exhaustive rule list), and the fairness review
# prefers loosening a test over growing the description. Never active by default: the default requests are unchanged.
ISSUE_TARGET_CHARS = 2200
ISSUE_MAX_CHARS = 3600
ISSUE_MAX_REVIEW_ROUNDS = 5
INSTRUCTION_STYLES = ("spec", "issue")
MIN_FEATURE_TESTS = 8  # collected test items (parametrized cases count one each)
MIN_TEST_FUNCTIONS = 6  # distinct test functions in the generated file
# The candidate fields the later stages see (an explicit list, so extra bookkeeping never changes a prompt).
CANDIDATE_FIELDS = ("id", "title", "axis", "kind", "change_kind", "mechanic", "summary", "interface", "behaviors",
                    "affected_files", "check_terms", "difficulty")


class Rejected(RuntimeError):
    """The candidate could not be turned into a valid task; the orchestrator moves to the next one."""


class PackagingMismatch(RuntimeError):
    """The tests about to be packaged are not the tests the last fairness review saw: a pipeline defect, so the run stops
    instead of replacing the candidate."""


def tests_digest(tests: dict[str, str]) -> str:
    """sha256 of exactly the test text that review() sends to the reviewer."""
    return hashlib.sha256("\n\n".join(tests.values()).encode("utf-8")).hexdigest()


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
            # a stray separator line before the terminator ("===" on its own line) is not part of the file
            lines = _strip_fence(body).rstrip("\n").split("\n")
            while lines and re.fullmatch(r"[ \t]*=+[ \t]*", lines[-1]):
                lines.pop()
            files[path] = "\n".join(lines).rstrip("\n") + "\n"
    return edits, files


def _editable(path: str, facts: dict[str, str]) -> bool:
    if path == facts["CHANGELOG"]:
        return True
    return path.startswith(tuple(d.strip() for d in facts["EDITABLE_DIRS"].split(" or ")))


def build_patch(view: RepoView, edits: dict, new_files: dict[str, str], facts: dict[str, str]) -> str:
    """Apply edit blocks to the base files in a scratch git repo and return a real `git diff`."""
    for path in list(edits) + list(new_files):
        if not _editable(path, facts):
            raise ValueError(f"not allowed to change {path} (only {facts['EDITABLE_DIRS']} and {facts['CHANGELOG']})")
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
def files_block(view: RepoView, paths: list[str], changelog: str | None, max_chars: int = 320_000) -> str:
    parts, used = [], 0
    for p in paths:
        text = view.read(p)
        if text is None:
            continue
        note = ""
        if p == changelog:
            text = "\n".join(text.splitlines()[:30]) + "\n"
            note = " (first 30 lines only; edits are applied to the whole file)"
        if used + len(text) > max_chars:
            raise Rejected(f"context too large with {p}")
        used += len(text)
        parts.append(f"--- {p}{note} ---\n{text}")
    return "\n".join(parts)


_ASCII_MAP = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                            "\u2192": "->", "\u2026": "...", "\u00a0": " "})


def _ascii(text: str) -> str:
    return text.translate(_ASCII_MAP)


def _h(text: str) -> str:
    return hashlib.sha1(text.encode('utf-8')).hexdigest()[:8]


def _call(purpose: str, user: str, *, max_tokens: int, effort: str = "medium") -> str:
    try:
        return llm.complete(purpose, mine.system_prompt(), user, max_tokens=max_tokens, effort=effort).text
    except (llm.LLMTruncated, llm.LLMRefusal) as exc:
        raise Rejected(f"{purpose}: {exc}") from exc


# pytest output is quoted back to the model in the repair loop. Anything in it that changes from run to run on identical
# code (timings, object addresses, temporary paths) is normalised, so identical code gives an identical request.
_VOLATILE = [
    (re.compile(r" in \d+(?:\.\d+)?s\b"), " in N.NNs"),
    (re.compile(r"\b0x[0-9a-fA-F]{6,16}\b"), "0xADDR"),
    (re.compile(r"/tmp/pytest-of-[^/\s]+/pytest-\d+/"), "/tmp/pytest/"),
    (re.compile(r"/tmp/tmp[\w-]{6,}"), "/tmp/TMPDIR"),
    (re.compile(r"\b(pid|PID)[ =:]\d+"), r"\1=N"),
]


def normalise_output(text: str) -> str:
    for pattern, repl in _VOLATILE:
        text = pattern.sub(repl, text)
    return text


def _failure_excerpt(log_path: Path, limit: int = 7000) -> str:
    if not log_path.exists():
        return "(no pytest log)"
    text = log_path.read_text(encoding="utf-8", errors="replace")
    start = text.find("= FAILURES =")
    if start == -1:
        start = text.find("= ERRORS =")
    body = text[start:] if start != -1 else text[-limit:]
    return normalise_output(body[:limit])


# ---------------------------------------------------------------- stages
def write_contract(cand: dict, view: RepoView, facts: dict) -> dict:
    wanted = list(dict.fromkeys(cand["affected_files"] + [f for f in (facts["PACKAGE_INIT"], facts["CHANGELOG"]) if f]))
    brief = {k: cand[k] for k in CANDIDATE_FIELDS if k in cand}
    user = mine.prompt("spec", CANDIDATE=json.dumps(brief, indent=1), FILES=files_block(view, wanted, facts["CHANGELOG"]),
                       **{k: facts[k] for k in ("PROJECT", "PACKAGE_INIT", "CHANGELOG")})
    for attempt in range(2):
        try:
            data = llm.extract_json(_call(f"spec-{cand['id']}-{attempt}", user, max_tokens=14000))
            if isinstance(data, dict) and data.get("contract"):
                files = [f for f in data.get("files_to_change", []) if view.exists(f)]
                if facts["CHANGELOG"] and view.exists(facts["CHANGELOG"]) and facts["CHANGELOG"] not in files:
                    files.append(facts["CHANGELOG"])
                data["files_to_change"] = files
                return data
        except (ValueError, json.JSONDecodeError):
            pass
        user += "\n\nYour previous reply was not valid JSON with a `contract` field. Reply with the JSON object only.\n"
    raise Rejected("could not obtain a contract")


tautologies = lint.tautologies  # kept importable from here


def write_tests(cand: dict, contract: str, view: RepoView, facts: dict, test_path: str, feedback: str = "") -> dict[str, str]:
    """Tests from the contract alone. Two static checks send a file back for a rewrite: assertions that can never fail,
    and tests that pin implementation details (signature position, private names, patched internals, import hygiene)."""
    style_path, style = view.style_example(cand["affected_files"])
    source = ""
    for attempt in range(MAX_TEST_ATTEMPTS):
        user = mine.prompt("tests", TEST_PATH=test_path, STYLE_EXAMPLE=style, STYLE_PATH=style_path or "none",
                           CONTRACT=contract, FEEDBACK=feedback, PROJECT=facts["PROJECT"], PACKAGE=facts["PACKAGE"])
        text = _call(f"tests-{cand['id']}-{_h(feedback)}", user, max_tokens=24000)
        _, files = parse_blocks(text)
        if test_path not in files:
            raise Rejected("test writer did not produce the requested file")
        source = files[test_path]
        try:
            bad = lint.tautologies(source)
            pins = lint.implementation_pins(source, facts["PACKAGE"])
        except SyntaxError as exc:
            feedback += f"\n\nYour previous file is not valid Python ({exc}). Output the complete corrected file.\nPrevious file:\n" + source
            continue
        if not bad and not pins:
            break
        problems = []
        if bad:
            problems.append("These assertions can never fail (line numbers): " + ", ".join(map(str, bad))
                            + ". Replace each with a real check of the contract or delete it.")
        if pins:
            problems.append("These lines test the implementation instead of user-visible behaviour; rewrite them to check what "
                            "a user observes (call the API, check return values, errors and output) or delete them:\n"
                            + "\n".join(f"- line {ln}: {why}" for ln, why in pins))
        feedback += "\n\n" + "\n".join(problems) + "\nPrevious file:\n" + source
    else:
        try:
            detail = (f"never-failing lines {lint.tautologies(source)}, implementation pins "
                      f"{lint.implementation_pins(source, facts['PACKAGE'])[:5]}")
        except SyntaxError as exc:
            detail = f"not valid Python: {exc}"
        raise Rejected(f"tests still fail the static checks after {MAX_TEST_ATTEMPTS} attempts ({detail})")
    tree = ast.parse(source)
    n_tests = sum(isinstance(n, ast.FunctionDef) and n.name.startswith("test") for n in ast.walk(tree))
    if n_tests < MIN_TEST_FUNCTIONS:
        raise Rejected(f"only {n_tests} test functions generated")
    return {test_path: source}


def feature_tests_pass(state: dict, patch: str, tests: dict[str, str], test_path: str,
                       keep_logs_in: Path | None = None) -> bool:
    outcomes = runner.run_suite(state["image"], patch=patch, feature_files=tests, targets=[test_path],
                                keep_logs_in=keep_logs_in, fixed_hash_seed=True)
    mine_ids = {k: v for k, v in outcomes.items() if k.startswith(test_path)}
    return bool(mine_ids) and all(v == "passed" for v in mine_ids.values()) and len(mine_ids) >= MIN_FEATURE_TESTS


def strengthen(cand: dict, contract: str, view: RepoView, facts: dict, state: dict, tests: dict[str, str], test_path: str,
               patch: str, evidence: Path) -> tuple[dict[str, str], list[dict]]:
    """Mutation-guided test strengthening (best effort, one round with one repair attempt).

    Break the reference solution one small edit at a time; every change no test notices points at behaviour the tests
    may not pin (for example an enumerated unit that is never exercised). The test writer is shown the survivors and may
    add tests for those that follow from the contract. If the stronger file fails with the reference solution, the
    failures are shown to the writer once; the new file is kept only if it passes with the reference solution.
    """
    log: list[dict] = []
    result = mutate.run({"id": cand["id"], "solution_patch": patch, "feature_files": tests}, state, None, image=state["image"])
    survivors = [m for m in result["mutants"] if m["status"] == "survived"]
    entry = {"round": 1, "mutants": result["total"], "eligible": result.get("eligible"), "killed": result["killed"],
             "survivors": len(survivors)}
    log.append(entry)
    progress.log(f"  {result['total']} mutants ({result.get('eligible')} eligible), {result['killed']} killed, {len(survivors)} survived")
    if not survivors:
        return tests, log
    listing = "\n".join(f"- {m['file']} line {m['line']} ({m['operator']}): `{m['source']}` -> `{m.get('mutated', '')}`"
                        for m in survivors[:20])
    feedback = (
        "Your tests pass against the reference implementation, but mutation testing changed it in these small ways and no test "
        "noticed:\n" + listing + "\n\nAdd tests for every one of these that reflects behaviour stated in the contract (for example "
        "an enumerated unit, option, default, branch or error case that no test exercises). Skip a change only if it alters no "
        "observable behaviour. Keep all existing tests that are correct. Your current file:\n" + tests[test_path]
    )
    for attempt in range(2):
        try:
            stronger = write_tests(cand, contract, view, facts, test_path, feedback=feedback)
        except Rejected as exc:
            entry["note"] = f"strengthening skipped: {exc}"
            return tests, log
        if stronger == tests:
            entry["note"] = "the test writer changed nothing (survivors judged equivalent or not stated in the contract)"
            return tests, log
        logdir = evidence / "strengthen" / f"attempt-{attempt + 1}"
        if feature_tests_pass(state, patch, stronger, test_path, keep_logs_in=logdir):
            entry["accepted"] = True
            entry["attempts"] = attempt + 1
            progress.log(f"  stronger tests accepted (attempt {attempt + 1})")
            return stronger, log
        entry["accepted"] = False
        feedback = (
            "Some of your strengthened tests fail against the reference implementation, so they assert something the contract "
            "does not imply, or assert it wrongly. Pytest output:\n" + _failure_excerpt(logdir / "pytest.log")
            + "\n\nFix or remove the failing tests; keep the ones that pass. Your current file:\n" + stronger[test_path]
        )
    entry["note"] = "strengthened tests still failed with the reference solution after one repair; kept the original tests"
    progress.log("  " + entry["note"])
    return tests, log


def solve(
    cand: dict, contract: dict, view: RepoView, facts: dict, image: str, tests: dict[str, str], test_path: str,
    baseline_passing: set[str], evidence: Path,
) -> tuple[str, dict[str, str], list[dict]]:
    """Repair loop. Returns (patch, tests, round log). Tests may be corrected when the solver disputes them."""
    rounds: list[dict] = []
    feedback = ""
    patch = ""
    for n in range(1, MAX_SOLVER_ROUNDS + 1):
        rd = {"round": n}
        rounds.append(rd)
        progress.log(f"  solve round {n}")
        user = mine.prompt(
            "solve", CONTRACT=contract["contract"], TESTS=tests[test_path],
            FILES=files_block(view, contract["files_to_change"], facts["CHANGELOG"]), FEEDBACK=feedback,
            **{k: facts[k] for k in ("PROJECT", "PACKAGE_INIT", "CHANGELOG", "CHANGELOG_HEAD", "NEXT_VERSION", "EDITABLE_DIRS")},
        )
        text = _call(f"solve-{cand['id']}-r{n}", user, max_tokens=32000)
        disputes = re.findall(r"^TEST-DISPUTE:\s*(.+)$", text, re.M)
        rd["disputes"] = disputes
        try:
            edits, new_files = parse_blocks(text)
            patch = build_patch(view, edits, new_files, facts)
        except ValueError as exc:
            rd["error"] = str(exc)
            feedback = f"Your previous answer could not be applied: {exc}\nFix this and send the complete change again."
            continue
        rd["patch_lines"] = patch.count("\n")

        logdir = evidence / "rounds" / f"round-{n}"
        outcomes = runner.run_suite(image, patch=patch, feature_files=tests, keep_logs_in=logdir / "feature", targets=[test_path],
                                    fixed_hash_seed=True)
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
                tests = write_tests(cand, contract["contract"], view, facts, test_path,
                                    feedback="Corrections requested by the implementer (apply only the justified ones, "
                                             "keep everything else):\n" + "\n".join(disputes)
                                             + "\nYour current file:\n" + tests[test_path])
                rd["tests_revised"] = True
            continue

        full = runner.run_suite(image, patch=patch, feature_files=tests, keep_logs_in=logdir / "full", fixed_hash_seed=True)
        regressions = sorted(t for t in baseline_passing if full.get(t) != "passed")
        rd["regressions"] = len(regressions)
        if regressions:
            feedback = (
                "Your change makes the feature tests pass but breaks existing tests:\n" + "\n".join(regressions[:25])
                + "\n\nPytest output:\n" + _failure_excerpt(logdir / "full" / "pytest.log")
                + "\n\nFix the implementation without changing existing behaviour."
            )
            continue
        verdict = review_patch(contract["contract"], patch, cand["id"], n, facts)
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


def review_patch(contract: str, patch: str, cand_id: str, n: int, facts: dict) -> dict:
    """Maintainer-style review of the reference patch: reject workarounds that only exist to satisfy tests."""
    user = mine.prompt("patch_review", CONTRACT=contract, PATCH=patch, PROJECT=facts["PROJECT"])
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


def write_instruction(cand: dict, contract: str, facts: dict, feedback: str = "", style: str = "spec") -> str:
    """The description is written from the contract alone; the tests are never shown to the writer."""
    if style == "issue":  # opt-in; its own prompt file and step label, so the default request is untouched
        user = mine.prompt("instruction_issue", PROJECT=facts["PROJECT"], CONTRACT=contract, FEEDBACK=feedback,
                           TARGET_CHARS=str(ISSUE_TARGET_CHARS), MAX_CHARS=str(ISSUE_MAX_CHARS))
        text = _call(f"instruction-issue-{cand['id']}-{_h(feedback)}", user, max_tokens=12000)
        return _strip_fence(text.strip()) + "\n"
    user = mine.prompt("instruction", PROJECT=facts["PROJECT"], CONTRACT=contract, FEEDBACK=feedback,
                       TARGET_CHARS=str(INSTRUCTION_TARGET_CHARS), MAX_CHARS=str(INSTRUCTION_MAX_CHARS))
    text = _call(f"instruction-{cand['id']}-{_h(feedback)}", user, max_tokens=12000)
    return _strip_fence(text.strip()) + "\n"


def review(instruction: str, tests: dict[str, str], cand_id: str, n: int, style: str = "spec") -> dict:
    issue = style == "issue"
    user = mine.prompt("review_issue" if issue else "review", INSTRUCTION=instruction, TESTS="\n\n".join(tests.values()))
    digest = tests_digest(tests)  # recorded with the verdict, not sent: the request (and so the cache key) is unchanged
    try:
        data = llm.extract_json(_call(f"review-issue-{cand_id}-{n}" if issue else f"review-{cand_id}-{n}", user, max_tokens=10000))
    except (ValueError, json.JSONDecodeError):
        return {"verdict": "revise", "gaps": [{"test": "?", "asserts": "?", "missing_or_conflicting": "reviewer reply was not valid JSON"}],
                "tests_sha256": digest}
    data["tests_sha256"] = digest
    data.setdefault("gaps", [])
    if issue:  # the issue-style reviewer marks entries it lists but judges pinned after all; they are not gaps
        ignored = [g for g in data["gaps"] if isinstance(g, dict) and g.get("is_gap") is False]
        if ignored:
            data["listed_but_pinned"] = ignored
            data["gaps"] = [g for g in data["gaps"] if g not in ignored]
    for gap in data["gaps"]:
        # A "describe" whose suggested sentence would itself dictate the implementation (placement, signature position,
        # import policy, formula, regex) cannot go into a feature request: the assertion is dropped instead.
        if str(gap.get("resolution", "describe")).lower() != "drop":
            issues = lint.instruction_issues(str(gap.get("suggestion", "")) + " " + str(gap.get("asserts", "")))
            issues = [i for i in issues if not i.startswith(("has ", "enumerates ", "talks about tests"))]
            if issues:
                gap["resolution"] = "drop"
                gap["converted_to_drop"] = issues[0][:200]
    data["verdict"] = "ok" if not data["gaps"] else "revise"
    return data


def _patch_stats(patch: str) -> dict:
    files: dict[str, int] = {}
    cur = None
    for line in patch.splitlines():
        if line.startswith("diff --git"):
            cur = line.split(" b/", 1)[1]
            files[cur] = 0
        elif cur and line[:1] in "+-" and not line.startswith(("+++", "---")):
            files[cur] += 1
    src = {f: n for f, n in files.items() if f.endswith(".py")}
    return {"files": sorted(files), "changed_lines": sum(files.values()), "source_files": sorted(src),
            "source_changed_lines": sum(src.values())}


def synthesize(cand: dict, state: dict, repo: Path, evidence: Path, baseline_passing: set[str],
               instruction_style: str = "spec") -> dict:
    if instruction_style not in INSTRUCTION_STYLES:
        raise ValueError(f"unknown instruction style {instruction_style!r}")
    view = RepoView(repo, state["commit"])
    facts = project_facts(view, state)
    cand = {**cand, "title": _ascii(cand["title"]), "summary": _ascii(cand["summary"])}
    evidence.mkdir(parents=True, exist_ok=True)
    test_path = f"tests/test_{cand['id'].replace('-', '_')}.py"

    with progress.stage("contract"):
        contract = write_contract(cand, view, facts)
    (evidence / "contract.md").write_text(contract["contract"], encoding="utf-8")

    with progress.stage("tests", "written from the contract only, behavioural lint"):
        tests = write_tests(cand, contract["contract"], view, facts, test_path)
    with progress.stage("reference solution", f"repair loop, up to {MAX_SOLVER_ROUNDS} rounds"):
        patch, tests, rounds = solve(cand, contract, view, facts, state["image"], tests, test_path, baseline_passing, evidence)

    with progress.stage("mutation-guided test strengthening"):
        tests, strengthening = strengthen(cand, contract["contract"], view, facts, state, tests, test_path, patch, evidence)

    with progress.stage("instruction + fairness review", f"up to {MAX_REVIEW_ROUNDS} revisions"):
        # `tests` comes back too: the loop loosens or removes assertions that the description will not state, and the
        # package must contain exactly the tests that the fairness review finally accepted.
        instruction, reviews, dropped, lint_log, tests = _instruction_loop(
            cand, contract, view, facts, state, tests, test_path, patch, instruction_style=instruction_style)
    check_reviewed(reviews, tests)

    (evidence / "review.json").write_text(json.dumps(reviews, indent=1), encoding="utf-8")
    (evidence / "synthesis.json").write_text(
        json.dumps({"candidate": cand["id"], "rounds": rounds, "strengthening": strengthening,
                    "assertions_dropped_as_unpinned": dropped, "instruction_lint": lint_log,
                    "instruction_chars": len(instruction), "patch": _patch_stats(patch),
                    # only present for the opt-in style, so the evidence of a default build is unchanged
                    **({"instruction_style": instruction_style} if instruction_style != "spec" else {})}, indent=1),
        encoding="utf-8")
    return {
        "id": cand["id"],
        "title": cand["title"],
        "summary": cand["summary"],
        "difficulty": cand.get("difficulty", "medium"),
        "keywords": [cand["axis"], cand.get("change_kind", cand["kind"])],
        "instruction_md": instruction,
        "solution_patch": patch,
        "feature_files": tests,
        "axis": cand["axis"],
        "change_kind": cand.get("change_kind"),
        "check_terms": cand["check_terms"],
    }


def check_reviewed(reviews: list[dict], tests: dict[str, str]) -> None:
    """Raise unless the last (accepting) review was about exactly these tests."""
    last = reviews[-1] if reviews else {}
    if last.get("verdict") != "ok" or last.get("tests_sha256") != tests_digest(tests):
        raise PackagingMismatch(
            "the tests to be packaged are not the tests the last fairness review accepted "
            f"(review verdict {last.get('verdict')!r}, reviewed sha256 {last.get('tests_sha256')}, "
            f"packaged sha256 {tests_digest(tests)})")


def _gap_test_name(gap: dict) -> str:
    return str(gap.get("test", "")).split("[")[0].split("::")[-1].strip()


def _test_names(source: str) -> set[str]:
    return {n.name for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name.startswith("test")}


def _issue_drop(cand, facts, state, tests, test_path, patch, drop, flagged_before: set[str], last_rounds: bool):
    """Opt-in issue style only: resolve "drop" gaps without regenerating the test file.

    A test flagged for the first time is loosened by an edit-only model call (it sees the file and the reviewer's
    list, not the contract, and may not add or rename tests). A test flagged again, or any flagged test in the last
    rounds, or a test whose loosening is unusable (new test names, lint findings, failing with the reference
    solution), is removed deterministically. So every round shrinks or loosens the file and the loop ends."""
    log: list[dict] = []
    source = tests[test_path]
    names = {_gap_test_name(g) for g in drop} & _test_names(source)
    repeat = set(names) if last_rounds else {name for name in names if name in flagged_before}
    flagged_before |= names
    first = [g for g in drop if _gap_test_name(g) in names - repeat]
    if first:
        wanted = "\n".join(f"- {g.get('test')}: {g.get('asserts')} ({g.get('suggestion', 'remove or loosen')})" for g in first)
        user = mine.prompt("tests_loosen", PROJECT=facts["PROJECT"], GAPS=wanted, TEST_PATH=test_path, TESTS=source)
        usable = False
        try:
            _, files = parse_blocks(_call(f"tests-loosen-{cand['id']}-{_h(wanted + source)}", user, max_tokens=24000))
            looser = files.get(test_path, "")
            usable = (bool(looser) and looser != source and _test_names(looser) <= _test_names(source)
                      and not lint.tautologies(looser) and not lint.implementation_pins(looser, facts["PACKAGE"])
                      and feature_tests_pass(state, patch, {test_path: looser}, test_path))
        except (Rejected, SyntaxError, ValueError):
            usable = False
        if usable:
            source = looser
            log += [{"test": g.get("test"), "asserts": g.get("asserts")} for g in first]
        else:
            repeat |= {_gap_test_name(g) for g in first}
    if repeat:
        shorter, removed = lint.remove_test_functions(source, repeat)
        if removed:
            if len(_test_names(shorter)) < MIN_TEST_FUNCTIONS or not feature_tests_pass(state, patch, {test_path: shorter}, test_path):
                raise Rejected("after removing the tests the description does not pin, too few feature tests are left")
            source = shorter
            log += [{"test": name, "asserts": "whole test removed",
                     "why": "the description does not pin it and loosening it was not possible or not enough"} for name in removed]
    return {test_path: source}, log


def _instruction_loop(cand, contract, view, facts, state, tests, test_path, patch, instruction_style: str = "spec"):
    issue = instruction_style == "issue"
    target_chars, max_chars = (ISSUE_TARGET_CHARS, ISSUE_MAX_CHARS) if issue else (INSTRUCTION_TARGET_CHARS, INSTRUCTION_MAX_CHARS)
    max_rounds = ISSUE_MAX_REVIEW_ROUNDS if issue else MAX_REVIEW_ROUNDS
    instruction = write_instruction(cand, contract["contract"], facts, style=instruction_style)
    reviews: list[dict] = []
    dropped_assertions: list[dict] = []
    lint_log: list[dict] = []
    flagged_before: set[str] = set()  # issue style only
    for n in range(max_rounds + 1):
        leak = None
        try:
            package.check_spec({
                "id": cand["id"], "title": cand["title"], "summary": cand["summary"], "instruction_md": instruction,
                "solution_patch": patch, "feature_files": tests,
            })
        except ValueError as exc:
            leak = str(exc)
        style = lint.instruction_issues(instruction)
        lint_log.append({"round": n, "issues": style, "chars": len(instruction)})
        if not leak and style:
            leak = ("the description reads like an implementation spec or a test list in these places:\n- " + "\n- ".join(style)
                    + "\nRewrite those parts as user-visible behaviour (what a user calls and observes), or remove them.")
        if not leak and len(instruction) > max_chars:
            leak = (f"the description is {len(instruction)} characters; it must stay under {max_chars} (aim for "
                    f"{target_chars}). Remove lists of scenarios and detail a maintainer would not write.")
        verdict = (review(instruction, tests, cand["id"], n, style=instruction_style) if issue else review(instruction, tests, cand["id"], n)) if not leak else {"verdict": "revise", "gaps": [], "leak": leak}
        if not leak:
            # Deterministic check after the model review: an exception type the description never names cannot be
            # expected by a test (it is added to the reviewer's gaps and resolved the same way).
            extra = [g for source in tests.values() for g in lint.unpinned_exception_types(source, instruction)]
            if extra:
                verdict = {**verdict, "gaps": list(verdict.get("gaps", [])) + extra, "verdict": "revise"}
        reviews.append(verdict)
        if verdict["verdict"] == "ok":
            return instruction, reviews, dropped_assertions, lint_log, tests
        if n == max_rounds:
            raise Rejected("instruction still leaves test assertions unpinned or reads like a spec after revisions: "
                           + (leak or json.dumps(verdict["gaps"])[:300]))
        gaps = verdict["gaps"]
        drop = [g for g in gaps if str(g.get("resolution", "describe")).lower() == "drop"]
        describe = [g for g in gaps if g not in drop]
        if issue and drop:
            tests, removed_log = _issue_drop(cand, facts, state, tests, test_path, patch, drop, flagged_before,
                                             last_rounds=n >= max_rounds - 2)
            dropped_assertions += removed_log
            drop = []
            if not describe:
                continue  # only the tests changed; review again
        if drop:
            # An incidental or implementation detail does not belong in a feature request: loosen or remove the assertion
            # instead, and keep the change only if the tests still pass with the reference solution.
            wanted = "\n".join(f"- {g.get('test')}: {g.get('asserts')} ({g.get('suggestion', 'remove or loosen')})" for g in drop)
            try:
                looser = write_tests(
                    cand, contract["contract"], view, facts, test_path,
                    feedback="The task description will NOT mention the following details, so the tests must not pin them. Remove or loosen "
                             "exactly these assertions and keep everything else unchanged:\n" + wanted + "\nYour current file:\n" + tests[test_path],
                )
                ok = looser != tests and feature_tests_pass(state, patch, looser, test_path)
            except Rejected:
                ok = False
            if ok:
                tests = looser
                dropped_assertions += [{"test": g.get("test"), "asserts": g.get("asserts"),
                                        **({"why": g["converted_to_drop"]} if g.get("converted_to_drop") else {})} for g in drop]
            else:
                describe += [g for g in drop if not g.get("converted_to_drop")]
                if any(g.get("converted_to_drop") for g in drop):
                    raise Rejected("a test pins an implementation detail and could not be loosened safely")
        if not describe and not leak and drop:
            continue  # only the tests changed; review again
        problems = leak or "\n".join(
            f"- {g.get('test')}: asserts {g.get('asserts')}; description lacks/contradicts: {g.get('missing_or_conflicting')}. "
            f"Suggested addition: {g.get('suggestion', '')}"
            for g in describe
        )
        instruction = write_instruction(
            cand, contract["contract"], facts,
            feedback="A reviewer found problems with your previous description:\n" + problems
            + "\nFix each one with one short, precise sentence or bullet stated as user-visible behaviour (do not list test "
            + f"scenarios, do not say where code goes) and keep the description under {target_chars} characters. "
            + "Keep everything else. Previous description:\n" + instruction,
            style=instruction_style,
        )
    raise Rejected("instruction loop ended without a verdict")  # pragma: no cover
