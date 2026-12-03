"""Read-only view of the starter repository at the chosen commit.

Everything the AI stages know about the codebase comes from here: file contents, an
API outline ("repo map") and the upstream-novelty check. Nothing here modifies the clone.
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

from . import sandbox

SRC_GLOB_PREFIX = "src/"
MAX_MAP_CHARS = 60_000


class RepoView:
    def __init__(self, repo: Path, commit: str):
        self.repo = Path(repo)
        self.commit = commit
        self._files: list[str] | None = None

    # ------------------------------------------------------------------ files
    def files(self) -> list[str]:
        if self._files is None:
            out = sandbox.git(self.repo, "ls-tree", "-r", "--name-only", self.commit)
            self._files = out.splitlines()
        return self._files

    def exists(self, path: str) -> bool:
        return path in self.files()

    def read(self, path: str) -> str | None:
        proc = subprocess.run(
            ["git", "-C", str(self.repo), "show", f"{self.commit}:{path}"],
            capture_output=True,
        )
        if proc.returncode != 0:
            return None
        return proc.stdout.decode("utf-8", "replace").replace("\r\n", "\n")

    def read_many(self, paths: list[str], limit_chars: int = 140_000) -> dict[str, str]:
        out: dict[str, str] = {}
        used = 0
        for p in paths:
            text = self.read(p)
            if text is None:
                continue
            if used + len(text) > limit_chars:
                text = text[: max(0, limit_chars - used)] + "\n# ... truncated ...\n"
            out[p] = text
            used += len(text)
        return out

    # ------------------------------------------------------------------ map
    def outline(self, path: str) -> str:
        """Public classes / functions of a Python module with signatures (ast based)."""
        text = self.read(path)
        if text is None:
            return ""
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return ""
        lines: list[str] = []

        def sig(fn) -> str:
            try:
                args = ast.unparse(fn.args)
            except Exception:  # pragma: no cover - defensive
                args = "..."
            ret = f" -> {ast.unparse(fn.returns)}" if fn.returns is not None else ""
            return f"def {fn.name}({args}){ret}"

        for node in tree.body:
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                bases = ", ".join(ast.unparse(b) for b in node.bases)
                doc = (ast.get_docstring(node) or "").strip().splitlines()
                lines.append(f"class {node.name}({bases})  # L{node.lineno}" + (f"  - {doc[0][:90]}" if doc else ""))
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                        not sub.name.startswith("_") or sub.name in ("__init__", "__call__")
                    ):
                        lines.append(f"    {sig(sub)}")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                lines.append(f"{sig(node)}  # L{node.lineno}")
        return "\n".join(lines)

    def line_count(self, path: str) -> int:
        text = self.read(path)
        return 0 if text is None else text.count("\n") + 1

    def repo_map(self) -> str:
        files = self.files()
        src = sorted(f for f in files if f.startswith("src/") and f.endswith(".py"))
        parts = ["## Source modules (public API outline)"]
        for f in src:
            if f.endswith("__init__.py") or f.endswith("py.typed"):
                continue
            parts.append(f"\n### {f} ({self.line_count(f)} lines)\n{self.outline(f)}")
        init = next((f for f in src if f.endswith("click/__init__.py")), None)
        if init:
            parts.append(f"\n### {init} (public re-exports)\n{self.read(init)}")
        tests = sorted(f for f in files if f.startswith("tests/") and f.endswith(".py"))
        parts.append("\n## Test modules\n" + "\n".join(f"{t} ({self.line_count(t)} lines)" for t in tests))
        docs = sorted(f for f in files if f.startswith("docs/") and f.endswith((".md", ".rst")))
        parts.append("\n## Documentation files\n" + "\n".join(docs))
        changes = self.read("CHANGES.md")
        if changes:
            parts.append("\n## CHANGES.md (head)\n" + "\n".join(changes.splitlines()[:25]))
        text = "\n".join(parts)
        return text[:MAX_MAP_CHARS]

    # ------------------------------------------------------------------ upstream novelty
    def _upstream_ref(self) -> str | None:
        for ref in ("origin/main", "origin/master", "upstream/main"):
            proc = subprocess.run(
                ["git", "-C", str(self.repo), "rev-parse", "--verify", "-q", ref], capture_output=True
            )
            if proc.returncode == 0:
                return ref
        return None

    def upstream_ref(self) -> str | None:
        return self._upstream_ref()

    def _grep(self, term: str, ref: str) -> list[str]:
        args = ["grep", "-I", "-l", "-F"]
        if re.fullmatch(r"\w+", term):
            args.append("-w")
        args += ["-e", term, ref, "--"]
        proc = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True)
        if proc.returncode not in (0, 1):
            raise RuntimeError(f"git grep failed: {proc.stderr.strip()[:200]}")
        return [line.split(":", 1)[1] for line in proc.stdout.splitlines() if ":" in line]

    def upstream_hits(self, term: str) -> dict:
        """Where does `term` already occur: at the base commit, on upstream main, or in commits after base."""
        ref = self._upstream_ref()
        hits = {"term": term, "base": self._grep(term, self.commit), "main": [], "later_commits": [], "upstream_ref": ref}
        if ref:
            hits["main"] = self._grep(term, ref)
            proc = subprocess.run(
                ["git", "-C", str(self.repo), "log", "--oneline", "-n", "5", "-S", term, f"{self.commit}..{ref}"],
                capture_output=True,
                text=True,
            )
            hits["later_commits"] = proc.stdout.strip().splitlines()
        return hits

    def novelty(self, terms: list[str]) -> dict:
        results = [self.upstream_hits(t) for t in terms]
        clashes = [r for r in results if r["base"] or r["main"] or r["later_commits"]]
        return {"terms": terms, "novel": not clashes, "clashes": clashes, "upstream_ref": results[0]["upstream_ref"] if results else None}
