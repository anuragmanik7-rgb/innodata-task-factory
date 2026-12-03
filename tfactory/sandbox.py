"""Thin wrappers around the docker and git command lines (no shell, list args only)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

_WIN_DOCKER = r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"


def docker_bin() -> str:
    found = shutil.which("docker")
    if found:
        return found
    if os.path.exists(_WIN_DOCKER):
        return _WIN_DOCKER
    raise RuntimeError("docker not found on PATH; install and start Docker")


def check_docker() -> str:
    out = subprocess.run(
        [docker_bin(), "version", "--format", "{{.Server.Version}}"],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0 or not out.stdout.strip():
        raise RuntimeError("Docker engine is not running: " + out.stderr.strip()[:200])
    return out.stdout.strip()


def build_image(tag: str, context: Path, log: Path | None = None) -> None:
    proc = subprocess.run(
        [docker_bin(), "build", "-q", "-t", tag, str(context)],
        capture_output=True,
        text=True,
    )
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"docker build failed for {tag}:\n{proc.stderr[-1500:]}")


def run_script(
    image: str,
    script: str,
    mounts: dict[str, tuple[Path, bool]] | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 1800,
    network: bool = True,
) -> subprocess.CompletedProcess:
    """Run a bash script in a throwaway container.

    mounts: container_path -> (host_path, read_only)
    """
    args = [docker_bin(), "run", "--rm", "-i"]
    if not network:
        args += ["--network", "none"]
    for target, (source, read_only) in (mounts or {}).items():
        spec = f"type=bind,source={source},target={target}"
        args += ["--mount", spec + (",readonly" if read_only else "")]
    for key, value in (env or {}).items():
        args += ["-e", f"{key}={value}"]
    args += [image, "bash", "-s"]
    # Bytes in, bytes out: text mode would turn "\n" into "\r\n" on Windows and break bash.
    proc = subprocess.run(
        args,
        input=script.replace("\r\n", "\n").encode("utf-8"),
        capture_output=True,
        timeout=timeout,
    )
    return subprocess.CompletedProcess(
        proc.args,
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def git(repo: Path, *args: str, strip: bool = True) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()[:300]}")
    return proc.stdout.strip() if strip else proc.stdout
