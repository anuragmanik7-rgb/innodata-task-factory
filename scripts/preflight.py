#!/usr/bin/env python3
"""Preflight for the repeatability check: prints a PASS / WARN / FAIL list before anything slow starts.

    python scripts/preflight.py                         checks for the native mode (a venv on this host)
    python scripts/preflight.py --mode docker           checks for the container mode (scripts/docker-run.*)
    python scripts/preflight.py --click ../click-src    the click clone (default: CLICK_SRC or ../click-src)
    python scripts/preflight.py --installed             only: is Harbor 0.25.x / tfactory installed in THIS Python

Exit code 0 when no check FAILs (WARN lines are allowed), 1 otherwise. The verify scripts run it first, so that a
missing piece is reported in seconds instead of after a 40-minute run. Standard library only; it reads no secrets
(never .env) and makes no network call. It runs `git` and `docker` read-only commands (`docker version`, `docker info`,
`docker compose version`); it does not start a container.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"        # pallets/click 8.5.1, the starting commit
ORIGIN_MAIN = "08b803cf32ceb2ae6a772c62d5da42757a897d44"   # origin/main as the recorded run saw it
CLICK_URL = re.compile(r"^(?:git@github\.com:|https://github\.com/)pallets/click(?:\.git)?/?$")
MIN_PY = (3, 11)
HARBOR_SERIES = "0.25."
DISK_FAIL_GB, DISK_WARN_GB = 3, 15
MEM_WARN_GB = 6

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"


def run(cmd: list[str], cwd: str | None = None, timeout: int = 60) -> tuple[int, str]:
    """Runs a command; returns (exit code, stdout+stderr stripped). A missing program is exit code 127."""
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return 127, f"{cmd[0]}: not found on PATH"
    except subprocess.TimeoutExpired:
        return 124, f"{' '.join(cmd)}: no answer within {timeout}s"
    return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()


class Preflight:
    def __init__(self, repo: Path, click: Path, mode: str, work: Path | None = None, runner=run,
                 platform: str = sys.platform, version_info=sys.version_info, environ=None):
        self.repo, self.click, self.mode, self.work = repo, click, mode, work
        self.run, self.platform, self.version_info = runner, platform, version_info
        self.environ = os.environ if environ is None else environ
        self.results: list[tuple[str, str, str]] = []

    def add(self, status: str, name: str, detail: str) -> None:
        self.results.append((status, name, detail))

    # ------------------------------------------------------------------ host Python
    def check_python(self) -> None:
        v = tuple(self.version_info[:3])
        have = ".".join(map(str, v))
        if v >= MIN_PY:
            self.add(PASS, "Python >= 3.11", f"{have} ({sys.executable})")
        elif self.mode == "docker":
            self.add(WARN, "Python >= 3.11", f"{have}: enough for the container mode (the pipeline runs in the image), "
                     "not for the native mode")
        else:
            self.add(FAIL, "Python >= 3.11", f"{have} at {sys.executable}; the pipeline needs 3.11+. Install it and "
                     "point the script at it (bash: PYTHON=python3.12; PowerShell: -Python <path>)")

    def check_venv(self) -> None:
        if self.mode != "native":
            return
        try:
            import ensurepip  # noqa: F401  (Debian/Ubuntu ship venv without it unless python3-venv is installed)
            import venv  # noqa: F401
            self.add(PASS, "venv + ensurepip", "available")
        except ImportError as e:
            self.add(FAIL, "venv + ensurepip", f"{e}; on Debian/Ubuntu: sudo apt install python3-venv "
                     f"(or python{self.version_info[0]}.{self.version_info[1]}-venv)")

    def check_utf8(self) -> None:
        if sys.flags.utf8_mode or (self.environ.get("PYTHONUTF8") == "1"):
            self.add(PASS, "UTF-8 mode", "PYTHONUTF8=1")
        else:
            self.add(WARN, "UTF-8 mode", "PYTHONUTF8 is not set here; the verify scripts set PYTHONUTF8=1 and "
                     "PYTHONIOENCODING=utf-8 themselves (set them if you run tfactory by hand)")

    # ------------------------------------------------------------------ this repository
    def check_git(self) -> bool:
        code, out = self.run(["git", "--version"])
        if code != 0:
            self.add(FAIL, "git", out or "git not found on PATH")
            return False
        self.add(PASS, "git", out)
        return True

    def check_repo(self) -> None:
        code, out = self.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"])
        if code != 0 or not re.fullmatch(r"[0-9a-f]{40}", out.splitlines()[-1] if out else ""):
            self.add(FAIL, "repository is a git checkout", f"{self.repo}: no git HEAD. The check clones the committed "
                     "HEAD and compares with it: use `git clone`, not a ZIP download")
            return
        self.add(PASS, "repository is a git checkout", f"{self.repo} at {out.splitlines()[-1][:12]}")
        # .gitattributes forces LF for *.sh; a CRLF copy (unpacked or re-saved on Windows) fails in bash with `$'\r'`.
        bad = [p.name for p in sorted((self.repo / "scripts").glob("*.sh")) if b"\r\n" in p.read_bytes()]
        if bad:
            self.add(FAIL, "LF line endings in scripts/*.sh", f"CRLF in {', '.join(bad)}; re-clone with git "
                     "(the repository's .gitattributes keeps them LF) or run `git add --renormalize .`")
        else:
            self.add(PASS, "LF line endings in scripts/*.sh", "ok")

    def check_paths(self) -> None:
        paths = [("repository", self.repo), ("click clone", self.click)] + ([("work folder", self.work)] if self.work else [])
        for label, p in paths:
            s = str(p)
            if self.platform == "win32":
                if not re.match(r"^[A-Za-z]:\\", s):
                    self.add(FAIL, f"{label} path", f"{s}: needs a local drive-letter path (C:\\...); UNC and mapped "
                             "network paths cannot be handed to Docker Desktop")
                    continue
                if ":" in s[2:]:
                    self.add(FAIL, f"{label} path", f"{s}: contains ':' (breaks docker -v)")
                    continue
            elif ":" in s and self.mode == "docker":
                self.add(FAIL, f"{label} path", f"{s}: contains ':', which breaks `docker run -v SRC:DST`")
                continue
            if self.mode == "docker" and self.platform == "darwin" and not s.startswith(
                    ("/Users/", "/Volumes/", "/private/", "/tmp/", "/var/folders/")):
                self.add(WARN, f"{label} path", f"{s}: Docker Desktop for Mac shares only /Users, /Volumes, /private, "
                         "/tmp and /var/folders by default; add this folder under Settings > Resources > File sharing")
                continue
            if " " in s:
                self.add(WARN, f"{label} path", f"{s}: contains spaces; the scripts quote paths, but runs with spaces "
                         "in paths were never tested. If something fails, use a path without spaces")
                continue
            self.add(PASS, f"{label} path", s)

    def check_disk(self) -> None:
        target = self.work if self.work and self.work.exists() else self.repo
        try:
            free = shutil.disk_usage(target).free / 1e9
        except OSError as e:
            self.add(WARN, "free disk", f"{target}: {e}")
            return
        msg = f"{free:.1f} GB free at {target} (Docker's own disk is not measured here)"
        if free < DISK_FAIL_GB:
            self.add(FAIL, "free disk", msg + f"; need at least {DISK_FAIL_GB} GB for the clone, venv and logs")
        elif free < DISK_WARN_GB:
            self.add(WARN, "free disk", msg + f"; {DISK_WARN_GB} GB or more is comfortable (task images and venv)")
        else:
            self.add(PASS, "free disk", msg)

    # ------------------------------------------------------------------ the click clone
    def check_click(self) -> None:
        name = "click clone"
        if not self.click.is_dir():
            self.add(FAIL, name, f"{self.click} does not exist. git clone https://github.com/pallets/click "
                     f"{self.click} (or set CLICK_SRC / -ClickSrc)")
            return
        g = ["git", "-C", str(self.click)]
        code, _ = self.run(g + ["cat-file", "-e", f"{COMMIT}^{{commit}}"])
        if code != 0:
            self.add(FAIL, name, f"{self.click} does not contain commit {COMMIT[:12]} (click 8.5.1); "
                     "is it a clone of pallets/click? try `git fetch --tags origin`")
            return
        self.add(PASS, name, f"{self.click} contains {COMMIT[:12]} (click 8.5.1)")
        code, url = self.run(g + ["remote", "get-url", "origin"])
        if code != 0 or not CLICK_URL.match(url.strip()):
            self.add(FAIL, "click origin remote", f"origin is {url.strip() or 'missing'}; it must be "
                     "https://github.com/pallets/click (the task files and recorded requests name it). "
                     f"git -C {self.click} remote set-url origin https://github.com/pallets/click")
        else:
            self.add(PASS, "click origin remote", url.strip())
        code, ref = self.run(g + ["rev-parse", "--verify", "-q", "origin/main"])
        fix = f"git -C {self.click} update-ref refs/remotes/origin/main {ORIGIN_MAIN}"
        if code != 0:
            self.add(FAIL, "click origin/main pinned", f"origin/main is missing; strict replay needs it at "
                     f"{ORIGIN_MAIN[:8]}: {fix}")
        elif ref.strip() != ORIGIN_MAIN:
            self.add(FAIL, "click origin/main pinned", f"origin/main is {ref.strip()[:12]}, the recorded run saw "
                     f"{ORIGIN_MAIN[:12]}; otherwise the mined candidate list changes and strict replay stops with "
                     f"ReplayMiss. Fix: {fix}")
        else:
            self.add(PASS, "click origin/main pinned", ORIGIN_MAIN[:12])
        # --no-optional-locks: read-only, so it never collides with a pipeline that is using the clone
        code, out = self.run(["git", "--no-optional-locks", "-C", str(self.click), "-c", "core.autocrlf=input", "-c", "core.fileMode=false", "status", "--porcelain",
                                  "--untracked-files=no"])
        if code == 0 and out:
            self.add(FAIL, "click working tree clean", f"uncommitted changes in {self.click}; `prepare` refuses a "
                     f"modified repo: git -C {self.click} checkout -- . ")
        elif code == 0:
            self.add(PASS, "click working tree clean", "ok")

    # ------------------------------------------------------------------ Docker
    def check_docker(self) -> None:
        code, out = self.run(["docker", "version", "--format", "{{.Server.Os}}/{{.Server.Arch}} {{.Server.Version}}"])
        if code == 127:
            self.add(FAIL, "Docker CLI", "docker not found on PATH; install Docker Engine (Linux) or Docker Desktop")
            return
        if code != 0 or "/" not in out:
            low = out.lower()
            if "permission denied" in low:
                hint = ("your user may not use the Docker socket: sudo usermod -aG docker $USER, log out and in "
                        "again (or run the script with sudo)")
            elif "cannot connect" in low or "pipe" in low or "is the docker daemon running" in low:
                hint = "the Docker daemon is not running: start Docker Desktop, or `sudo systemctl start docker`"
            else:
                hint = "the Docker daemon did not answer"
            self.add(FAIL, "Docker daemon reachable", f"{hint}. docker said: {out.splitlines()[-1] if out else '-'}")
            return
        server = out.splitlines()[-1].strip()
        os_arch = server.split()[0]
        self.add(PASS, "Docker daemon reachable", f"server {server}")
        if not os_arch.startswith("linux/"):
            self.add(FAIL, "Linux containers", f"server is {os_arch}; switch Docker Desktop to Linux containers")
        elif os_arch.split("/")[1] not in ("amd64", "x86_64"):
            self.add(WARN, "x86_64 server", f"{os_arch}: all recorded runs used linux/amd64. The task images pin an "
                     "image digest; on arm64 they may run under emulation (slow) and pytest output may differ, "
                     "which strict replay would report as ReplayMiss")
        else:
            self.add(PASS, "x86_64 server", os_arch)
        code, out = self.run(["docker", "compose", "version", "--short"])
        if code != 0:
            self.add(FAIL, "docker compose plugin", "missing; Harbor starts its trial containers with `docker "
                     "compose`. Install the docker-compose-plugin package (Linux) or update Docker Desktop")
        else:
            self.add(PASS, "docker compose plugin", out.splitlines()[-1] if out else "present")
        code, out = self.run(["docker", "info", "--format", "{{.MemTotal}}"])
        try:
            mem = int(out.splitlines()[-1]) / 2 ** 30
        except (ValueError, IndexError):
            mem = None
        if code != 0 or mem is None:
            self.add(WARN, "Docker memory", "could not read MemTotal from docker info")
        elif mem < MEM_WARN_GB:
            self.add(WARN, "Docker memory", f"{mem:.1f} GiB for Docker; the recorded runs used a 7.9 GB host. Give "
                     "Docker more memory if you can and close other heavy programs")
        else:
            self.add(PASS, "Docker memory", f"{mem:.1f} GiB")

    def check_socket(self) -> None:
        """Container mode: scripts/docker-run.* mount the daemon socket into the pipeline container."""
        if self.mode != "docker" or self.platform == "win32":
            return   # Docker Desktop on Windows resolves /var/run/docker.sock inside its VM
        override = self.environ.get("TFACTORY_DOCKER_SOCK")
        sock = override or "/var/run/docker.sock"
        if self.platform == "darwin" and not override:
            self.add(PASS, "Docker socket to mount", f"{sock} (Docker Desktop resolves it inside its VM; Colima and "
                     "others: set TFACTORY_DOCKER_SOCK if containers cannot reach the daemon)")
            return
        if os.path.exists(sock):
            self.add(PASS, "Docker socket to mount", sock)
            return
        host = self.environ.get("DOCKER_HOST", "")
        if not host:
            _, host = self.run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"])
        hint = f" The current endpoint is {host.strip()}." if host.strip() else ""
        self.add(FAIL, "Docker socket to mount", f"{sock} does not exist.{hint} Rootless Docker or Podman: set "
                 "TFACTORY_DOCKER_SOCK to the socket path (e.g. /run/user/$(id -u)/docker.sock). Docker Desktop for "
                 "Linux: its VM provides /var/run/docker.sock; set TFACTORY_DOCKER_SOCK=/var/run/docker.sock")

    # ------------------------------------------------------------------ installed environment
    def check_installed(self) -> None:
        try:
            from importlib import metadata
            hv = metadata.version("harbor")
        except Exception:  # PackageNotFoundError
            self.add(FAIL, "Harbor 0.25.x installed", f"harbor is not installed in {sys.executable}; "
                     "run `pip install -e .` in the repository")
            hv = None
        if hv is not None:
            if hv.startswith(HARBOR_SERIES):
                self.add(PASS, "Harbor 0.25.x installed", hv)
            else:
                self.add(FAIL, "Harbor 0.25.x installed", f"{hv}; the tasks are in Harbor 0.25 format "
                         "(pip install harbor==0.25.0)")
        try:
            from importlib import metadata
            self.add(PASS, "tfactory installed", metadata.version("tfactory"))
        except Exception:
            self.add(FAIL, "tfactory installed", f"not installed in {sys.executable}; run `pip install -e .`")

    # ------------------------------------------------------------------
    def run_all(self, installed_only: bool = False) -> list[tuple[str, str, str]]:
        if installed_only:
            self.check_python()
            self.check_installed()
            return self.results
        self.check_python()
        self.check_venv()
        self.check_utf8()
        if self.check_git():
            self.check_repo()
            self.check_click()
        self.check_paths()
        self.check_disk()
        self.check_docker()
        self.check_socket()
        if self.mode == "native":
            self.add(PASS, "Harbor", "installed into the clone's venv by the verify script, then checked there")
        self.add(PASS, "git identity", "not needed: the pipeline passes its own -c user.name/-c user.email")
        return self.results

    @property
    def ok(self) -> bool:
        return all(status != FAIL for status, _, _ in self.results)


def render(results: list[tuple[str, str, str]]) -> str:
    width = max((len(n) for _, n, _ in results), default=0)
    lines = [f"[preflight] {s}  {n:<{width}}  {d}" for s, n, d in results]
    fails = sum(1 for s, _, _ in results if s == FAIL)
    warns = sum(1 for s, _, _ in results if s == WARN)
    lines.append(f"[preflight] {'FAIL' if fails else 'PASS'}: {fails} failed, {warns} warnings, "
                 f"{len(results) - fails - warns} passed")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mode", choices=("native", "docker"), default="native")
    ap.add_argument("--repo", default=str(root))
    ap.add_argument("--click", default=os.environ.get("CLICK_SRC") or str(root.parent / "click-src"))
    ap.add_argument("--work", default="", help="folder the verify script clones into (for the path and disk checks)")
    ap.add_argument("--installed", action="store_true", help="only check Harbor and tfactory in this Python")
    a = ap.parse_args(argv)
    p = Preflight(Path(os.path.abspath(a.repo)), Path(os.path.abspath(a.click)), a.mode,
                  Path(os.path.abspath(a.work)) if a.work else None)
    p.run_all(installed_only=a.installed)
    print(render(p.results), flush=True)
    return 0 if p.ok else 1


if __name__ == "__main__":
    sys.exit(main())
