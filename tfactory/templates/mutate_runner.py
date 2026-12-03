"""Mutation testing of a reference solution (runs inside the verifier container, stdlib only).

For every Python source line the solution adds, apply one small mutation at a time (swap a
comparison, flip and/or, drop `not`, flip a boolean, change an integer, return None, negate an
`if`), run the feature tests, and record whether any test noticed. A mutant that no test
notices "survived": it shows behaviour the tests do not pin down.

usage: python mutate_runner.py <max_mutants> <out.json> <test_path> [<test_path> ...]
"""

import ast
import copy
import json
import re
import subprocess
import sys

max_mutants, out_path, *test_paths = sys.argv[1:]
max_mutants = int(max_mutants)

SWAP_CMP = {
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE,
    ast.GtE: ast.Lt, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In,
}


def added_lines(path):
    diff = subprocess.run(["git", "diff", "-U0", "HEAD", "--", path], capture_output=True, text=True, cwd="/app").stdout
    lines = set()
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff, re.M):
        start, count = int(m.group(1)), int(m.group(2) or 1)
        lines.update(range(start, start + count))
    return lines


def sites(tree, lines):
    found = []
    for node in ast.walk(tree):
        ln = getattr(node, "lineno", None)
        if ln is None or ln not in lines:
            continue
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                if type(op) in SWAP_CMP:
                    found.append(("compare", node, i))
        elif isinstance(node, ast.BoolOp):
            found.append(("and/or", node, 0))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            found.append(("drop not", node, 0))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            found.append(("bool", node, 0))
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            found.append(("int", node, 0))
        elif isinstance(node, ast.Return) and node.value is not None and not (
            isinstance(node.value, ast.Constant) and node.value.value is None
        ):
            found.append(("return None", node, 0))
        elif isinstance(node, ast.If):
            found.append(("negate if", node, 0))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            found.append(("+/-", node, 0))
    return found


def mutate(tree, index):
    """Return a mutated copy of tree: the index-th mutation site (same order as sites())."""
    clone = copy.deepcopy(tree)
    kind, node, sub = sites(clone, LINES)[index]
    if kind == "compare":
        node.ops[sub] = SWAP_CMP[type(node.ops[sub])]()
    elif kind == "and/or":
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif kind == "drop not":
        node.operand = ast.UnaryOp(op=ast.Not(), operand=node.operand)
    elif kind == "bool":
        node.value = not node.value
    elif kind == "int":
        node.value = node.value + 1
    elif kind == "return None":
        node.value = ast.Constant(value=None)
    elif kind == "negate if":
        node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
    elif kind == "+/-":
        node.op = ast.Sub() if isinstance(node.op, ast.Add) else ast.Add()
    ast.fix_missing_locations(clone)
    return clone, kind, node.lineno


def run_tests():
    try:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider", *test_paths],
            capture_output=True, text=True, cwd="/app", timeout=90,
        )
    except subprocess.TimeoutExpired:
        return "timeout"
    return "survived" if proc.returncode == 0 else "killed"


files = subprocess.run(
    ["git", "diff", "--name-only", "HEAD"], capture_output=True, text=True, cwd="/app"
).stdout.split()
files = [f for f in files if f.startswith("src/") and f.endswith(".py")]

plan = []
for path in files:
    LINES = added_lines(path)
    with open("/app/" + path, encoding="utf-8") as fh:
        original = fh.read()
    tree = ast.parse(original)
    for i in range(len(sites(tree, LINES))):
        plan.append((path, LINES, original, tree, i))

eligible = len(plan)
if len(plan) > max_mutants:
    step = len(plan) / max_mutants
    plan = [plan[int(k * step)] for k in range(max_mutants)]

results = []
for path, LINES, original, tree, index in plan:
    mutated, kind, line = mutate(tree, index)
    with open("/app/" + path, "w", encoding="utf-8") as fh:
        fh.write(ast.unparse(mutated) + "\n")
    try:
        status = run_tests()
    finally:
        with open("/app/" + path, "w", encoding="utf-8") as fh:
            fh.write(original)
    results.append({"file": path, "line": line, "operator": kind, "status": status,
                    "source": original.splitlines()[line - 1].strip()[:140]})

killed = sum(r["status"] in ("killed", "timeout") for r in results)
total = len(results)
with open(out_path, "w") as fh:
    json.dump({"mutants": results, "total": total, "killed": killed,
               "score": round(killed / total, 3) if total else None,
               "eligible": eligible, "capped": eligible > max_mutants}, fh, indent=1)
print(f"mutation: {killed}/{total} killed")
