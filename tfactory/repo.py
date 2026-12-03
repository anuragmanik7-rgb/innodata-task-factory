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
        cache = self.__dict__.setdefault("_read_cache", {})
        if path not in cache:
            proc = subprocess.run(
                ["git", "-C", str(self.repo), "show", f"{self.commit}:{path}"],
                capture_output=True,
            )
            cache[path] = None if proc.returncode != 0 else proc.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
        return cache[path]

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

    # ------------------------------------------------------------------ project facts
    # Everything the prompts need to know about the project (package, changelog, version, test style) is read from the
    # repository at the commit, so no prompt has to name the library or its version.
    _CHANGELOGS = ("CHANGES.md", "CHANGES.rst", "CHANGELOG.md", "CHANGELOG.rst", "HISTORY.md", "HISTORY.rst", "NEWS.md")

    def package_init(self) -> str | None:
        """The top-level package's __init__.py (src layout first), e.g. src/pkg/__init__.py."""
        inits = [f for f in self.files() if f.endswith("/__init__.py") and f.count("/") == (2 if f.startswith("src/") else 1)]
        inits.sort(key=lambda f: (not f.startswith("src/"), f))
        return inits[0] if inits else None

    def package_name(self) -> str:
        init = self.package_init()
        return init.split("/")[-2] if init else "package"

    def changelog(self) -> str | None:
        return next((f for f in self._CHANGELOGS if self.exists(f)), None)

    def version(self, tag: str | None = None) -> str | None:
        """Released version at the commit: the tag if it looks like a version, else pyproject, else the changelog head."""
        for text in (tag or "", ):
            m = re.fullmatch(r"v?(\d+(?:\.\d+)+)", text.strip())
            if m:
                return m.group(1)
        pyproject = self.read("pyproject.toml") or ""
        m = re.search(r'^version\s*=\s*"(\d+(?:\.\d+)+)', pyproject, re.M)
        if m:
            return m.group(1)
        head = self.changelog_head()
        m = re.search(r"(\d+(?:\.\d+)+)", head or "")
        return m.group(1) if m else None

    def next_version(self, tag: str | None = None) -> str:
        """The version a new feature would ship in: the next minor release (1.4.2 -> 1.5.0)."""
        current = self.version(tag)
        if not current:
            return "next"
        parts = [int(p) for p in current.split(".")] + [0, 0]
        return f"{parts[0]}.{parts[1] + 1}.0"

    def changelog_head(self) -> str | None:
        """First release heading of the changelog, e.g. '## Version 1.4.2' (the anchor a new entry goes above)."""
        name = self.changelog()
        text = self.read(name) if name else None
        if not text:
            return None
        for line in text.splitlines():
            if re.match(r"^(#+\s|Version\s)", line) and re.search(r"\d+\.\d+", line):
                return line.rstrip()
        return None

    def style_example(self, affected: list[str], max_lines: int = 80) -> tuple[str, str]:
        """A test module of the repository to imitate: the one named after the first affected source module, else the largest."""
        tests = [f for f in self.files() if re.search(r"(^|/)tests?/(.+/)?test_\w+\.py$", f)]
        if not tests:
            return "", ""
        stems = [Path(f).stem for f in affected if f.endswith(".py") and not f.endswith("__init__.py")]
        chosen = None
        for stem in stems:
            chosen = next((t for t in sorted(tests) if Path(t).stem == f"test_{stem}"), None) or next(
                (t for t in sorted(tests) if stem in t), None)
            if chosen:
                break
        chosen = chosen or max(sorted(tests), key=self.line_count)
        text = self.read(chosen) or ""
        return chosen, "\n".join(text.splitlines()[:max_lines])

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
        init = self.package_init()
        if init:
            parts.append(f"\n### {init} (public re-exports)\n{self.read(init)}")
        tests = sorted(f for f in files if f.startswith("tests/") and f.endswith(".py"))
        parts.append("\n## Test modules\n" + "\n".join(f"{t} ({self.line_count(t)} lines)" for t in tests))
        docs = sorted(f for f in files if f.startswith("docs/") and f.endswith((".md", ".rst")))
        parts.append("\n## Documentation files\n" + "\n".join(docs))
        changelog = self.changelog()
        changes = self.read(changelog) if changelog else None
        if changes:
            parts.append(f"\n## {changelog} (head)\n" + "\n".join(changes.splitlines()[:25]))
        text = "\n".join(parts)
        return text[:MAX_MAP_CHARS]

    # ------------------------------------------------------------------ behaviour-level novelty evidence
    _STOP = frozenset(
        "about above after again against before being below between both called could default doing during each every "
        "exactly existing feature following other should their there these those through under until value values where "
        "which while would given string strings returns return raise raises option options command commands param params "
        "parameter parameters argument arguments behaviour behavior equal first second error message output".split()
    )

    def related_text(self, text: str, max_chars: int = 14_000) -> list[dict]:
        """Paragraphs of the docs, the changelog and the source docstrings that share the most words with `text`.

        A cheap, deterministic retrieval step: it lets a reviewer check whether a proposed behaviour already exists
        under another name, which a search for the proposal's own (invented) identifiers cannot find."""
        words = {w for w in re.findall(r"[a-z_]{5,}", text.lower()) if w not in self._STOP}
        if not words:
            return []
        changelog = self.changelog()
        sources = [f for f in self.files() if f.startswith("docs/") and f.endswith((".md", ".rst"))]
        sources += [changelog] if changelog else []
        sources += [f for f in self.files() if f.startswith(("src/",)) and f.endswith(".py")]
        scored = []
        for path in sorted(sources):
            body = self.read(path) or ""
            # changelog entries are bullets; everything else is split into paragraphs
            chunks = re.split(r"\n(?=\s{0,3}[-*] )|\n\s*\n", body) if path == changelog else re.split(r"\n\s*\n", body)
            for i, chunk in enumerate(chunks):
                if len(chunk) < 40:
                    continue
                found = words & set(re.findall(r"[a-z_]{5,}", chunk.lower()))
                if len(found) >= 3:
                    scored.append((-len(found), path, i, chunk.strip()[:1500]))
        scored.sort()
        out, used = [], 0
        for neg, path, i, chunk in scored:
            if used + len(chunk) > max_chars:
                break
            out.append({"file": path, "paragraph": i, "shared_words": -neg, "text": chunk})
            used += len(chunk)
        return out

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


def project_facts(view: RepoView, state: dict) -> dict[str, str]:
    tag = state.get("tag")
    init = view.package_init() or ""
    changelog = view.changelog() or "the changelog"
    editable = ["docs/"] + (["src/"] if init.startswith("src/") else [init.rsplit("/", 2)[0] + "/"] if init else [])
    repo = state.get("repo_web", "").removeprefix("https://github.com/") or state.get("repo_name", "the repository")
    return {
        "PROJECT": f"{repo} (Python package `{view.package_name()}`, version {view.version(tag) or state['commit'][:7]})",
        "PACKAGE": view.package_name(),
        "PACKAGE_INIT": init,
        "CHANGELOG": changelog,
        "CHANGELOG_HEAD": view.changelog_head() or "",
        "NEXT_VERSION": view.next_version(tag),
        "EDITABLE_DIRS": " or ".join(editable),
        "TAG": tag or state["commit"][:7],
    }
