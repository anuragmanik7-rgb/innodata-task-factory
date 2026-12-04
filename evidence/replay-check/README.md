# Fresh-clone strict replay checks (this note is written by hand; the logs and JSON files next to it are written by `scripts/verify-fresh-clone.*`)

All runs: the Windows 11 machine that produced the tasks, Docker Desktop (WSL2), a new clone of the committed HEAD,
strict replay (`TFACTORY_LLM_MODE=replay`, no fallback), no API key.

Current task set (tag `tasks-click-8.5.1-r3`):

| Files | Check | Clone of | Result |
|---|---|---|---|
| `verify-native-windows.json`, `verify-native-windows.console.txt`, `verify-native-windows.log` | `scripts/verify-fresh-clone.ps1` (native venv) | `a7f729c` | PASS, 62 minutes |
| `verify-container-windows.json`, `verify-container-windows.log` | `scripts/verify-fresh-clone.ps1 -Docker` (`scripts/docker-run.ps1 all`) | `a7f729c` | PASS, 41.7 minutes |
| `verify-docker-mingw64-failed-build-context.json`, `.log` | `scripts/verify-fresh-clone.sh --docker` under Git Bash on the Windows host | `a7f729c` | FAIL: the pipeline never started |
| `verify-docker-mingw64.json`, `verify-docker-mingw64.log` | the same, after the `docker-run.sh` fix | `33f3fda` | PASS, 39.6 minutes |

Notes:

* `verify-native-windows.log` has only three lines. A file watcher used to follow that run held the log open, so the
  script's appends failed. `verify-native-windows.console.txt` is the script's complete console output, written by
  the shell redirect, including the PowerShell write errors this caused. The checks and the PASS are in it and in
  `verify-native-windows.json`.
* The native run lists `test_lists.json`, `offline.json` and `mutation.json` of each task as changed. They differ from
  the committed files only in line endings (CRLF written on Windows); `git diff --ignore-cr-at-eol` shows no change.
  The two container runs list none.
* The failed Git Bash run: `scripts/docker-run.sh` passed `docker build` a `/c/...` path that the Windows Docker client
  cannot open with path conversion off (`unable to prepare context`). Its check values come from the committed
  evidence, because the pipeline never ran; only the FAIL and the exit code describe that run. `docker-run.sh` now
  builds from a relative context (commit `33f3fda`).
* The bash script ran under Git Bash, not on Linux. Its `host` field reads `nt` because the result is written by the
  Windows Python. No native Linux or macOS host was used.

Previous task set (round 2):

| File | Check | Clone of | Result |
|---|---|---|---|
| `verify-native-windows-r2-failed.log` | `scripts/verify-fresh-clone.ps1` (native venv) | `ae3ee17` | did not finish: no PASS |

What happened in the round-2 attempt: `prepare` and the replayed mining, ranking and gate calls matched the recording. About
five minutes into the first build the host ran out of virtual memory (`WinError 1455`, "the paging file is too small").
The pipeline treated that error as a failure of the candidates being built and moved on, so the run diverged from the
recorded one, and strict replay stopped it at the first request without a recording (`ReplayMiss`). No
`verify-result.json` was written because the host was still out of memory when the script reached its checks. The
generator now stops on such environment errors instead (`docs/MANUAL_FIXES.md`).
