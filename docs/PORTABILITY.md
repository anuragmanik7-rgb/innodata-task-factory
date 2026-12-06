# Running the verification on Linux, macOS and Windows

This page says how to run the repeatability check yourself, what each command proves and what it does not, and on
which hosts it was actually run. Short version: **every run on our own hardware was on one Windows 11 machine with Docker Desktop
(WSL2, x86_64, 7.9 GB RAM); one run on GitHub's Linux runner (ubuntu-latest) also passed.** The macOS instructions below
follow from how the scripts work; they have not been run on a macOS host.

## What was tested, and what was not

| Host | Command | Status |
|---|---|---|
| Windows 11, Docker Desktop (WSL2), PowerShell 5.1 | `scripts\verify-fresh-clone.ps1 -Docker` | PASS for the r5 task set (`evidence/replay-check/`) |
| same host | `scripts\verify-fresh-clone.ps1` (native venv) | PASS for the r4 set; not repeated for r5 |
| same host, Git Bash | `scripts/verify-fresh-clone.sh --docker` | PASS for the r4 set; not repeated for r5 |
| Linux (GitHub-hosted ubuntu-latest) | `scripts/verify-fresh-clone.sh`, native venv mode, started by `.github/workflows/verify-fresh-clone.yml` | **PASS, once**: run 47677496449 on commit `08224f8`, 23 minutes: five tasks built, 194 of 194 requests replayed exactly, 0 fallbacks, byte-identical task folders (`evidence/replay-check/verify-native-linux.json`). Other distributions and the `--docker` mode on Linux were not tried |
| macOS (Intel or Apple Silicon) | `scripts/verify-fresh-clone.sh` | **never run** |
| arm64 Docker server (Apple Silicon, ARM Linux) | any | **never run** |

`scripts/preflight.py` (added in round 6) is covered by offline unit tests (`tests/test_preflight.py`, a fake command
runner, no Docker) and was run on the Windows host for its own checks and for the failure path of both verify scripts
(missing click clone, Docker not on PATH: both scripts stop with exit code 2 before cloning). A complete verify run
with the preflight in front of it was not made in round 6: the only Docker slot of the test machine was in use.

## The one command, per operating system

All three need: Docker running with **Linux containers**, Git, Python **3.11+**, about 15 GB of free disk and
40 to 65 minutes (most of it Docker test runs). No API key: the check replays the recorded model answers strictly.

First, on every OS, put the click clone next to the repository and pin it the way the recorded run saw it:

```bash
git clone <repository URL> innodata-task-factory              # use git clone, not a ZIP download
git clone https://github.com/pallets/click click-src            # next to it: ../click-src seen from the repository
git -C click-src checkout cf19179e8e2fd54c601378cec9e0d21bb12b6fb1                       # click 8.5.1
git -C click-src update-ref refs/remotes/origin/main 08b803cf32ceb2ae6a772c62d5da42757a897d44
cd innodata-task-factory
```

The `update-ref` line matters: the mining stage reads `origin/main` of the click clone. A newer `origin/main` changes
the candidate list, the model requests no longer match the recording, and strict replay stops with `ReplayMiss`.

Then run the preflight. It takes seconds and prints one PASS / WARN / FAIL line per check, with the fix for each FAIL:

```bash
python3 scripts/preflight.py                  # checks for the native mode
python3 scripts/preflight.py --mode docker    # checks for the container mode
```

The verify scripts run the same preflight first and stop with exit code 2 if a check FAILs
(`TFACTORY_SKIP_PREFLIGHT=1` skips it).

### Linux

```bash
# Docker Engine with the compose plugin; your user in the docker group (or run with sudo)
sudo apt install docker.io docker-compose-v2 python3-venv git   # Ubuntu names (Docker's own apt repo: docker-ce,
                                                                # docker-compose-plugin); Python must be 3.11+
bash scripts/verify-fresh-clone.sh                  # native: a venv in a fresh clone (recommended on Linux)
bash scripts/verify-fresh-clone.sh --docker         # or: the pipeline in its own container
```

* Ubuntu 22.04 ships Python 3.10: install 3.11+ (for example the deadsnakes PPA) and pass it: `PYTHON=python3.12 bash scripts/verify-fresh-clone.sh`.
* `--docker` mounts the daemon socket into the pipeline container (docker-outside-of-docker) and mounts the clone at the
  same absolute path, because Harbor hands host paths to the daemon. The default socket is `/var/run/docker.sock`; with
  rootless Docker or Podman set `TFACTORY_DOCKER_SOCK=/run/user/$(id -u)/docker.sock` (or your socket path).
* In `--docker` mode the container runs as root, so the files it writes into the clone belong to root; delete the work
  folder with `sudo rm -rf` afterwards.

### macOS

```bash
# Docker Desktop (or Colima); Python 3.11+ from python.org or Homebrew. /usr/bin/python3 is too old.
PYTHON=python3.12 bash scripts/verify-fresh-clone.sh
PYTHON=python3.12 bash scripts/verify-fresh-clone.sh --docker
```

* The scripts are written for bash 3.2 (the macOS default), but they were never run on macOS.
* `--docker`: the clone is made under `$TMPDIR` (`/var/folders/...`), which Docker Desktop shares by default. With a
  repository outside `/Users`, `/Volumes`, `/private`, `/tmp` or `/var/folders`, add it under Settings > Resources >
  File sharing. Colima: set `TFACTORY_DOCKER_SOCK` if the containers cannot reach the daemon.
* Apple Silicon: the task images pin an image digest; on an arm64 Docker server they may run under emulation (slow),
  and if any pytest output differs from the recording, strict replay reports `ReplayMiss`. The preflight warns about this.

### Windows (no Git Bash needed)

```powershell
# Docker Desktop in Linux-containers mode; Python 3.11+ from python.org (not the Microsoft Store alias)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify-fresh-clone.ps1           # native venv
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\verify-fresh-clone.ps1 -Docker   # in the container
python scripts\preflight.py --mode docker                                                   # the preflight alone
```

* `-ExecutionPolicy Bypass` is needed because Windows blocks unsigned scripts by default (and in a downloaded copy).
* `-Python C:\path\to\python.exe` picks the interpreter; `-ClickSrc D:\click` points to the click clone.
* Use local drive-letter paths (no UNC or network drives). Paths with spaces are quoted by the scripts but were never tested.
* Give Docker Desktop's WSL2 VM enough memory (`%UserProfile%\.wslconfig`, `memory=6GB` or more) and close heavy
  programs: one earlier run on this 7.9 GB host failed with `WinError 1455` (paging file too small).
* Git Bash also works (`bash scripts/verify-fresh-clone.sh`); pass `PYTHON=python` there, because `python3` may be the
  Store alias.

## What each command proves, and what it does not

| Command | Proves | Does not prove |
|---|---|---|
| `scripts/preflight.py` | the prerequisites are in place: Python, git checkout, the pinned click clone, a reachable Docker daemon with Linux containers and the compose plugin, the socket, path shape, free disk | that the pipeline runs; Docker's own free disk; host RAM (only Docker's memory is read) |
| `verify-fresh-clone.*` (native or `--docker`) | from a fresh clone of the committed HEAD, the whole pipeline (prepare, mine, select, synthesize, package, validate, mutation test, report) runs unattended on this host, issues the same model requests in the same order as the recorded run, builds the five task folders byte-identical, with nop 0.0 and oracle 1.0, 0 live calls and 0 replay fallbacks | that a **live** run (new model answers) would build five good tasks: model output varies and a live run costs money; that the tasks are good tasks (see `docs/TECHNICAL.md`); that the result holds on a host where it has not been run |
| `harbor run -p tasks/click-cf19179/<id> -a nop` / `-a oracle` (README, "Validating a task yourself"); `scripts/validate-committed.sh` runs it for all five | each committed task, as shipped, scores 0.0 without the reference patch and 1.0 with it | that a real coding agent can solve it (see `evidence/agent-runs/`) |
| `python -m pytest` (after `pip install -e .[dev]`) | the pipeline's own unit tests pass; no Docker, no API key | anything about Docker or the generated tasks |

## What could still break on a host we did not use

* **Unpinned layers.** The Python base image is pinned by digest and the Python dependencies by version, but the apt
  packages in the images are not. A later Debian package could change test output; strict replay would then stop with
  `ReplayMiss` and name the step (it fails loudly, it does not pass silently).
* **arm64.** Never run; see the macOS notes.
* **Docker setups other than Docker Desktop and Docker Engine** (rootless Docker, Podman, Colima): only the socket
  override exists for them; none was tried.
* **Speed and memory.** On a smaller or slower host, test timeouts could be reached.

## What the Linux run shows, and what is still open

The workflow `.github/workflows/verify-fresh-clone.yml` ran once on GitHub's x86_64 `ubuntu-latest` runner (run 47677496449
on commit `08224f8`, no secrets, native venv mode). The job concluded success in 23.0 minutes with the script's PASS (194 of 194
recorded requests replayed, 0 fallbacks; `evidence/replay-check/verify-native-linux.json` and `.log`). That is one run on one runner. Still not tried: other Linux distributions, the `--docker` mode on Linux, macOS,
arm64. On those, support remains a claim about the scripts, not a measured result. Another run: manual dispatch of the
workflow on GitHub, or `bash scripts/verify-fresh-clone.sh` on any x86_64 Linux machine with Docker.
