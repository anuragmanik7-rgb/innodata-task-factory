"""Static checks on generated tests and task descriptions (no model involved).

* tautologies(): assertions that can never fail.
* implementation_pins(): tests that pin details a user of the feature cannot observe (parameter position, signature
  introspection, import hygiene, private names, patched internals, reading source files). Such tests force the task
  description to dictate the implementation, so they are sent back to the test writer for a behavioural rewrite.
* instruction_issues(): placement, signature-position, formula, import-policy and regular-expression language, test
  talk and long input/output enumerations in a task description. A description should read like a feature request.

All three are generic: they know the package name only as a parameter.
"""

from __future__ import annotations

import ast
import re

# ------------------------------------------------------------------ tautologies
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
            seen: dict = {}
            for value in test.values:
                if isinstance(value, ast.Compare) and len(value.ops) == 1 and type(value.ops[0]) in _COMPLEMENT:
                    key = (ast.dump(value.left), ast.dump(value.comparators[0]))
                    if _COMPLEMENT[type(value.ops[0])] in seen.get(key, set()):
                        bad.append(node.lineno)
                    seen.setdefault(key, set()).add(type(value.ops[0]))
    return sorted(set(bad))


# ------------------------------------------------------------------ implementation pins in tests
_INTROSPECTION_FUNCS = {"signature", "getfullargspec", "getargspec", "getsource", "getsourcelines", "getsourcefile",
                        "getmembers", "getclosurevars"}
_INTROSPECTION_ATTRS = {"__code__", "co_varnames", "co_argcount", "__defaults__", "__kwdefaults__", "__closure__",
                        "__globals__", "__wrapped__", "__signature__", "__text_signature__"}


def _root_name(node: ast.AST) -> str | None:
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        node = node.value if not isinstance(node, ast.Call) else node.func
    return node.id if isinstance(node, ast.Name) else None


def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _private(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def implementation_pins(source: str, package: str) -> list[tuple[int, str]]:
    """(line, reason) for every place where a test pins an implementation detail instead of observable behaviour."""
    tree = ast.parse(source)
    issues: list[tuple[int, str]] = []
    pkg_aliases = {package}
    for node in ast.walk(tree):  # names the package (or its modules) is imported as
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name == package or a.name.startswith(package + "."):
                    pkg_aliases.add((a.asname or a.name).split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module and (node.module == package or node.module.startswith(package + ".")):
            for a in node.names:
                if _private(a.name):
                    issues.append((node.lineno, f"imports the private name {a.name!r}"))
            if any(_private(p) for p in node.module.split(".")):
                issues.append((node.lineno, f"imports from the private module {node.module!r}"))
            for a in node.names:
                if a.name[:1].islower():  # a submodule or function imported by name stays rooted in the package
                    pkg_aliases.add(a.asname or a.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if any(_private(p) for p in a.name.split(".")):
                    issues.append((node.lineno, f"imports the private module {a.name!r}"))
                if a.name in ("subprocess", "importlib"):
                    issues.append((node.lineno, f"imports {a.name}: tests must exercise the feature in-process, not import "
                                                "mechanics or child processes"))
        elif isinstance(node, ast.ImportFrom) and node.module in ("subprocess", "importlib", "inspect"):
            issues.append((node.lineno, f"imports from {node.module}: tests must check observable behaviour"))
        elif isinstance(node, ast.Attribute):
            dotted = _dotted(node)
            if dotted.startswith("inspect.") and node.attr in _INTROSPECTION_FUNCS:
                issues.append((node.lineno, f"uses inspect.{node.attr}: pins the signature or source instead of behaviour "
                                            "(call the API with the keyword instead)"))
            elif node.attr in _INTROSPECTION_ATTRS:
                issues.append((node.lineno, f"reads {node.attr}: pins internals of a function"))
            elif node.attr == "parameters" and isinstance(node.value, ast.Call) and _dotted(node.value.func).endswith("signature"):
                issues.append((node.lineno, "inspects signature parameters (their order or position is not user-visible)"))
            elif dotted == "sys.modules" or dotted.startswith("sys.modules."):
                issues.append((node.lineno, "inspects sys.modules: import hygiene is not feature behaviour"))
            elif dotted in ("importlib.reload", "importlib.import_module"):
                issues.append((node.lineno, f"uses {dotted}: tests must not depend on import mechanics"))
            elif _private(node.attr):
                issues.append((node.lineno, f"accesses the private attribute {node.attr!r}"))
            elif node.attr == "__file__" and _root_name(node) in pkg_aliases:
                issues.append((node.lineno, "locates the package's source files: tests must not read source code"))
        elif isinstance(node, ast.Call):
            fname = _dotted(node.func)
            if fname in ("getattr", "hasattr", "setattr") and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) \
                    and isinstance(node.args[1].value, str) and _private(node.args[1].value):
                issues.append((node.lineno, f"{fname} on the private name {node.args[1].value!r}"))
            if fname == "__import__":
                issues.append((node.lineno, "uses __import__"))
            patch_like = fname.endswith(("monkeypatch.setattr", "monkeypatch.delattr")) or fname.split(".")[-1] in ("patch",) \
                or fname.endswith(("patch.object", "patch.dict"))
            if patch_like and node.args:
                target = node.args[0]
                if isinstance(target, ast.Constant) and isinstance(target.value, str) and \
                        (target.value == package or target.value.startswith(package + ".")):
                    issues.append((node.lineno, f"patches {target.value!r}: replacing library internals pins where and how the "
                                                "feature is implemented"))
                elif not isinstance(target, ast.Constant) and _root_name(target) in pkg_aliases:
                    issues.append((node.lineno, f"patches {_dotted(target) or 'a library object'}: replacing library internals pins "
                                                "where and how the feature is implemented"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            v = node.value
            if re.match(r"^(src/|\.\./src/)", v) or re.fullmatch(r"(CHANGES|CHANGELOG|HISTORY)(\.\w+)?", v) or v.startswith("docs/"):
                issues.append((node.lineno, f"refers to the file {v!r}: tests must not read source, docs or changelog files"))
    seen, out = set(), []
    for item in sorted(issues):
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


# ------------------------------------------------------------------ tests against the final description
def unpinned_exception_types(source: str, instruction: str) -> list[dict]:
    """Tests that expect an exception type the task description never names.

    An agent can only raise the type the description tells it about; an `AssertionError` in particular usually comes from
    a bare `assert` in the reference solution, which is not public behaviour (it disappears under `python -O`). Returns
    one gap per test in the fairness-review format: `AssertionError` -> resolution "drop" (loosen or remove the test),
    any other type -> "describe" (the description must name it)."""
    named = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", instruction))
    gaps: list[dict] = []
    for fn in ast.walk(ast.parse(source)):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or not fn.name.startswith("test"):
            continue
        missing: list[str] = []
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and _dotted(node.func).split(".")[-1] == "raises" and node.args:
                exc = node.args[0]
                for e in exc.elts if isinstance(exc, ast.Tuple) else [exc]:
                    name = e.attr if isinstance(e, ast.Attribute) else (e.id if isinstance(e, ast.Name) else None)
                    if name and name not in named and name not in missing:
                        missing.append(name)
        for name in missing:
            gaps.append({
                "test": fn.name, "asserts": f"raises {name}",
                "missing_or_conflicting": f"the description never names {name} (deterministic check)",
                "resolution": "drop" if name == "AssertionError" else "describe",
                "suggestion": ("remove the test or the AssertionError expectation: a bare assert is not public behaviour"
                               if name == "AssertionError" else f"state when {name} is raised"),
                "source": "lint.unpinned_exception_types",
            })
    return gaps


# ------------------------------------------------------------------ task descriptions
_INSTRUCTION_RULES: list[tuple[str, str]] = [
    (r"\b(placed|inserted|positioned|declared)\s+(directly\s+|immediately\s+|right\s+|just\s+)?(after|before)\b",
     "says where code or a parameter goes (placement)"),
    (r"\b(put|place|insert|add|declare)\s+it\s+(directly\s+|immediately\s+|right\s+|just\s+)?(after|before)\b",
     "says where code or a parameter goes (placement)"),
    (r"\b(directly|immediately|right|just)\s+(after|before)\s+`", "says where code or a parameter goes (placement)"),
    (r"\b(after|before)\s+`?\*\*\w+`?", "pins a parameter's position relative to **kwargs"),
    (r"\bat the (very\s+)?(start|beginning|end) of `?(?![\w/.-]+\.(md|rst|txt)\b)[A-Za-z_]\w*\.\w[\w.]*",
     "says where in a method the code goes"),
    (r"\b(parameter|argument|keyword|signature)\s+(order|position|ordering)\b", "pins parameter order or position"),
    (r"\b(module[- ]level|top[- ]level|standard[- ]library|stdlib)\s+imports?\b", "states an import policy"),
    (r"\bdo not (add|use|introduce)\b[^.\n]{0,40}\bimports?\b", "states an import policy"),
    (r"\bimport (order|placement|time)\b", "states an import policy"),
    (r"\b(private|internal)\s+(helper|function|method|attribute|class)\b", "names private or internal structure"),
    (r"\bhelper\s+(function|method|class)\s+(named|called)\b", "names a helper"),
    (r"\bregular expressions?\b|\bregex(es|p)?\b|\bre\.(ASCII|compile|match|fullmatch|search|IGNORECASE|VERBOSE)\b",
     "prescribes a regular expression"),
    (r"\b(int|float|round|divmod)\(|\bmath\.\w+|\bfractions?\.\w+|\bdecimal\.Decimal\b", "prescribes how a value is computed"),
    (r"\b[A-Za-z_][\w.]*\s*[-+*/]\s*\d+\s*[-+*/]\s*[A-Za-z_(]", "states an internal formula"),
    (r"\bhidden tests?\b|\b(the|these|our|your|new) tests? (check|verify|assert|expect)s?\b|\btest (case|function)s?\b",
     "talks about tests instead of behaviour"),
]
_PAIR = re.compile(r"`[^`\n]+`\s*(->|=>|gives|becomes|yields|returns|is parsed as|produces|maps to)\s*`[^`\n]+`")
MAX_IO_PAIRS = 6
MAX_BULLETS = 14


def _prose(text: str) -> str:
    """The description without fenced code blocks (usage examples may show any code)."""
    return re.sub(r"^```.*?^```[ \t]*$", "", text, flags=re.M | re.S)


def instruction_issues(text: str) -> list[str]:
    prose = _prose(text)
    issues = []
    for pattern, what in _INSTRUCTION_RULES:
        for m in re.finditer(pattern, prose, re.I):
            line = prose[: m.start()].count("\n")
            snippet = prose.splitlines()[line].strip()[:160] if prose.splitlines() else ""
            issues.append(f"{what}: \"{snippet}\"")
            break
    pairs = len(_PAIR.findall(prose))
    if pairs > MAX_IO_PAIRS:
        issues.append(f"enumerates {pairs} input/output pairs; state the rule once and keep at most one or two examples")
    bullets = len(re.findall(r"^\s{0,3}[-*]\s+", prose, re.M))
    if bullets > MAX_BULLETS:
        issues.append(f"has {bullets} bullet points; group related rules (a feature request, not a list of test cases)")
    return issues


def remove_test_functions(source: str, names: set[str]) -> tuple[str, list[str]]:
    """Delete the named top-level test functions (with their decorators) from a test file, deterministically.

    Used only by the opt-in issue style: a test the fairness reviewer flags again after it was already loosened once is
    removed instead of being sent back to the test writer. Returns the new source and the names actually removed."""
    tree = ast.parse(source)
    lines = source.split("\n")
    spans = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            start = min([node.lineno] + [d.lineno for d in node.decorator_list])
            spans.append((start, node.end_lineno, node.name))
    for start, end, _ in sorted(spans, reverse=True):
        del lines[start - 1:end]
    text = re.sub(r"\n{4,}", "\n\n\n", "\n".join(lines))
    return text, [name for _, _, name in sorted(spans)]
