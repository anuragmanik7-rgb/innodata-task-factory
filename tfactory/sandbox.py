"""Thin wrappers around the docker and git command lines (no shell, list args only)."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tarfile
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


def _tar_of(source: Path, arcname: str) -> bytes:
    """A tar stream of a host directory, placed at /<arcname> inside a container."""

    def normalise(info: tarfile.TarInfo) -> tarfile.TarInfo:
        info.uid = info.gid = 0
        info.uname = info.gname = "root"
        info.mode = 0o755 if info.isdir() else 0o644
        return info

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        tar.add(str(source), arcname=arcname.strip("/"), filter=normalise)
    return buf.getvalue()


def run_script(
    image: str,
    script: str,
    mounts: dict[str, tuple[Path, bool]] | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 1800,
    network: bool = True,
) -> subprocess.CompletedProcess:
    """Run a bash script in a throwaway container.

    mounts: container_path -> (host_path, read_only). Files are moved with `docker cp` instead of
    bind mounts, so this works the same when the pipeline itself runs inside a container that talks to
    the host's Docker daemon (a bind-mount source would then name a path the daemon cannot see).
    Every mounted directory is copied in before the script starts; writable ones are copied back out.
    """
    docker = docker_bin()
    create = [docker, "create", "-i"]
    if not network:
        create += ["--network", "none"]
    for key, value in (env or {}).items():
        create += ["-e", f"{key}={value}"]
    create += [image, "bash", "-s"]
    made = subprocess.run(create, capture_output=True, text=True)
    if made.returncode != 0:
        raise RuntimeError(f"docker create failed: {made.stderr.strip()[:400]}")
    cid = made.stdout.strip()
    try:
        for target, (source, _read_only) in (mounts or {}).items():
            put = subprocess.run([docker, "cp", "-", f"{cid}:/"], input=_tar_of(source, target), capture_output=True)
            if put.returncode != 0:
                raise RuntimeError(f"docker cp into {target} failed: {put.stderr.decode('utf-8', 'replace')[:400]}")
        # Bytes in, bytes out: text mode would turn "\n" into "\r\n" on Windows and break bash.
        proc = subprocess.run(
            [docker, "start", "-a", "-i", cid],
            input=script.replace("\r\n", "\n").encode("utf-8"),
            capture_output=True,
            timeout=timeout,
        )
        for target, (source, read_only) in (mounts or {}).items():
            if not read_only:
                subprocess.run([docker, "cp", f"{cid}:{target}/.", str(source)], capture_output=True)
    finally:
        subprocess.run([docker, "rm", "-f", cid], capture_output=True)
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
