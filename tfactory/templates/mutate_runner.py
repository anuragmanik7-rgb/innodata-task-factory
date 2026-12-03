"""Mutation testing of a reference solution (runs inside the verifier container, stdlib only).

For every Python source line the solution adds, apply one small mutation at a time and run the feature tests. A mutant
that no test notices "survived": it shows behaviour the tests do not pin down.

Operators (one mutant per site):
  compare        swap a comparison for its negation (== / !=, < / >=, in / not in, is / is not, ...)
  boundary       move a comparison boundary (< / <=, > / >=)
  and/or         swap `and` and `or`
  drop not       remove a `not`
  bool           flip a True/False constant
  int +1, int -1 change an integer constant by one
  string         replace a string constant ("" <-> "MUTATED"); docstrings, annotations and format specs are skipped
  return None    make a `return <value>` return None
  negate if      negate the condition of an `if`
  +/-            swap + and -
  delete stmt    replace a simple statement (expression call, assignment, raise, ...) with `pass`
  drop keyword   remove one keyword argument from a call
  drop arg       remove the last positional argument of a call that has two or more

Sampling: if there are more eligible mutants than <max_mutants>, a deterministic stratified sample is taken: operators
are visited round-robin and each operator's sites are taken in an evenly spread order, so every operator is represented.
The output records, per operator, how many sites were eligible, sampled, killed and survived.

usage: python mutate_runner.py <max_mutants> <out.json> <test_path> [<test_path> ...]
"""

import ast
import copy
import json
import re
import subprocess
import sys

SWAP_CMP = {
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE,
    ast.GtE: ast.Lt, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In,
}
BOUNDARY = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
SIMPLE_STMTS = (ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Raise, ast.Delete, ast.Continue, ast.Break)


def added_lines(path):
    diff = subprocess.run(["git", "diff", "-U0", "HEAD", "--", path], capture_output=True, text=True, cwd="/app").stdout
    lines = set()
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff, re.M):
        start, count = int(m.group(1)), int(m.group(2) or 1)
        lines.update(range(start, start + count))
    return lines


def _skip_ids(tree):
    """ids of nodes whose mutation cannot change behaviour: annotations, docstrings, format specs."""
    skip = set()

    def mark(node):
        for sub in ast.walk(node):
            skip.add(id(sub))

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            mark(node.returns)
        if isinstance(node, ast.arg) and node.annotation is not None:
            mark(node.annotation)
        if isinstance(node, ast.AnnAssign):
            mark(node.annotation)
        if isinstance(node, ast.FormattedValue) and node.format_spec is not None:
            mark(node.format_spec)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            mark(node)  # docstrings and bare string statements
    return skip


def sites(tree, lines):
    """Every mutation site on an added line, in a deterministic order: (operator, node, detail)."""
    skip = _skip_ids(tree)
    found = []
    for node in ast.walk(tree):
        # statement deletion needs the parent list
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if isinstance(block, list):
                for i, stmt in enumerate(block):
                    if isinstance(stmt, SIMPLE_STMTS) and stmt.lineno in lines and id(stmt) not in skip \
                            and not (isinstance(stmt, ast.AnnAssign) and stmt.value is None):
                        found.append(("delete stmt", node, (field, i)))
        ln = getattr(node, "lineno", None)
        if ln is None or ln not in lines or id(node) in skip:
            continue
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                if type(op) in SWAP_CMP:
                    found.append(("compare", node, i))
                if type(op) in BOUNDARY:
                    found.append(("boundary", node, i))
        elif isinstance(node, ast.BoolOp):
            found.append(("and/or", node, 0))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            found.append(("drop not", node, 0))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            found.append(("bool", node, 0))
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            found.append(("int +1", node, 0))
            found.append(("int -1", node, 0))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append(("string", node, 0))
        elif isinstance(node, ast.Return) and node.value is not None and not (
            isinstance(node.value, ast.Constant) and node.value.value is None
        ):
            found.append(("return None", node, 0))
        elif isinstance(node, ast.If):
            found.append(("negate if", node, 0))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            found.append(("+/-", node, 0))
        elif isinstance(node, ast.Call):
            for i, kw in enumerate(node.keywords):
                if kw.arg is not None:
                    found.append(("drop keyword", node, i))
            if len(node.args) >= 2 and not any(isinstance(a, ast.Starred) for a in node.args):
                found.append(("drop arg", node, 0))
    return found


def mutate(tree, lines, index):
    """Return (mutated copy of tree, operator, line, mutated code) for the index-th site (same order as sites())."""
    clone = copy.deepcopy(tree)
    kind, node, sub = sites(clone, lines)[index]
    if kind == "delete stmt":
        field, i = sub
        block = getattr(node, field)
        line = block[i].lineno
        block[i] = ast.Pass()
        ast.fix_missing_locations(clone)
        return clone, kind, line, "pass"
    if kind == "compare":
        node.ops[sub] = SWAP_CMP[type(node.ops[sub])]()
    elif kind == "boundary":
        node.ops[sub] = BOUNDARY[type(node.ops[sub])]()
    elif kind == "and/or":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif kind == "drop not":
        node.operand = ast.UnaryOp(op=ast.Not(), operand=node.operand)
    elif kind == "bool":
        node.value = not node.value
    elif kind == "int +1":
        node.value = node.value + 1
    elif kind == "int -1":
        node.value = node.value - 1
    elif kind == "string":
        node.value = "MUTATED" if node.value == "" else ""
    elif kind == "return None":
        node.value = ast.Constant(value=None)
    elif kind == "negate if":
        node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
    elif kind == "+/-":
        node.op = ast.Sub() if isinstance(node.op, ast.Add) else ast.Add()
    elif kind == "drop keyword":
        del node.keywords[sub]
    elif kind == "drop arg":
        node.args.pop()
    ast.fix_missing_locations(clone)
    try:
        text = ast.unparse(node.test if kind == "negate if" else node)
    except Exception:  # pragma: no cover - defensive
        text = "?"
    return clone, kind, node.lineno, text


def run_tests(test_paths):
    try:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider", *test_paths],
            capture_output=True, text=True, cwd="/app", timeout=90,
        )
    except subprocess.TimeoutExpired:
        return "timeout"
    return "survived" if proc.returncode == 0 else "killed"


def spread(n):
    """0..n-1 in an evenly spread order (0, n/2, n/4, 3n/4, ...), so any prefix samples the whole range."""
    order, seen, k = [], set(), 1
    while len(order) < n and k <= 4 * n:
        for j in range(k):
            i = (2 * j + 1) * n // (2 * k) if k > 1 else 0
            if i not in seen:
                seen.add(i)
                order.append(i)
        k *= 2
    return order + [i for i in range(n) if i not in seen]


def main(argv):
    max_mutants, out_path, *test_paths = argv
    max_mutants = int(max_mutants)
    files = subprocess.run(
        ["git", "diff", "--name-only", "HEAD"], capture_output=True, text=True, cwd="/app"
    ).stdout.split()
    files = [f for f in files if f.startswith("src/") and f.endswith(".py")]

    plan = []
    for path in files:
        lines = added_lines(path)
        with open("/app/" + path, encoding="utf-8") as fh:
            original = fh.read()
        tree = ast.parse(original)
        for i, (kind, _node, _sub) in enumerate(sites(tree, lines)):
            plan.append((kind, path, lines, original, tree, i))

    per_op = {}
    for item in plan:
        per_op.setdefault(item[0], []).append(item)
    eligible = len(plan)
    if eligible > max_mutants:
        queues = {op: [items[i] for i in spread(len(items))] for op, items in sorted(per_op.items())}
        chosen = []
        while len(chosen) < max_mutants:
            for op in sorted(queues):
                if queues[op] and len(chosen) < max_mutants:
                    chosen.append(queues[op].pop(0))
        keep = {id(c) for c in chosen}
        plan = [p for p in plan if id(p) in keep]  # back in source order

    results = []
    for kind, path, lines, original, tree, index in plan:
        mutated, kind2, line, text = mutate(tree, lines, index)
        with open("/app/" + path, "w", encoding="utf-8") as fh:
            fh.write(ast.unparse(mutated) + "\n")
        try:
            status = run_tests(test_paths)
        finally:
            with open("/app/" + path, "w", encoding="utf-8") as fh:
                fh.write(original)
        results.append({"file": path, "line": line, "operator": kind2, "status": status,
                        "source": original.splitlines()[line - 1].strip()[:140], "mutated": text[:140]})

    operators = {}
    for op, items in sorted(per_op.items()):
        done = [r for r in results if r["operator"] == op]
        operators[op] = {"eligible": len(items), "sampled": len(done),
                         "killed": sum(r["status"] in ("killed", "timeout") for r in done),
                         "survived": sum(r["status"] == "survived" for r in done)}

    killed = sum(r["status"] in ("killed", "timeout") for r in results)
    total = len(results)
    with open(out_path, "w") as fh:
        json.dump({"mutants": results, "total": total, "killed": killed,
                   "score": round(killed / total, 3) if total else None,
                   "eligible": eligible, "max_mutants": max_mutants, "capped": eligible > max_mutants,
                   "sampling": "all eligible sites" if eligible <= max_mutants else
                               "stratified: operators round-robin, evenly spread sites within each operator",
                   "operators": operators}, fh, indent=1)
    print(f"mutation: {killed}/{total} killed ({eligible} eligible)")


if __name__ == "__main__":
    main(sys.argv[1:])
