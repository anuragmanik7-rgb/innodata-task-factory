# Fresh-clone strict replay checks (this note is written by hand; the logs and JSON files next to it are written by `scripts/verify-fresh-clone.*`)

All runs: the Windows 11 machine that produced the tasks, Docker Desktop (WSL2), a new clone of the committed HEAD,
strict replay (`TFACTORY_LLM_MODE=replay`, no fallback), no API key. Run one after another, never in parallel.

## Current task set (tag `tasks-click-8.5.1-r6`): files without a set label

| Files | Check | Clone of | Result |
|---|---|---|---|
| `verify-container-windows.json`, `.log` | `scripts/verify-fresh-clone.ps1 -Docker` (`scripts/docker-run.ps1 all` with the six `--exclude` ids and `--issue-style usage-error-hints`) | `5086366` | PASS, 48 minutes |
| `verify-native-linux.json`, `.log` | `scripts/verify-fresh-clone.sh` (native venv) on GitHub's `ubuntu-latest` runner, started by `.github/workflows/verify-fresh-clone.yml` (run 47677496449) | `08224f8` | PASS, 23.0 minutes |

Five tasks built, nop 0.0 and oracle 1.0, 0 live calls, 0 replay fallbacks, task folders byte-identical, the same 194
model requests in the same order (194 exact cache hits), no changed test lists, offline or mutation results. The run
options were read by the script from the committed `evidence/run-summary.json`; the script first ran
`scripts/preflight.py`, which passed. On the Windows host only the container mode was run for r6; the native mode
and the Git Bash mode were not. These result files and this section were added in the commit after the tagged one,
which changes documents and evidence only.

**Linux (`verify-native-linux.json`, `.log`).** The two files are the run's result artifact (`verify-fresh-clone-linux`),
copied unchanged. Native mode, no API key, no secrets: host `Linux 7.0.0-1020-azure x86_64; linux/amd64 Docker 29.4.2`,
Python 3.12.16, click 8.5.1 pinned with `origin/main` at `08b803cf`. Result PASS in 23.0 minutes on a clone of
`08224f8` (the commit that holds the same five task folders as `5086366`, plus documents, videos and evidence): five
tasks built, nop 0.0 and oracle 1.0 for every task, 0 live calls, 194 recorded model requests, 194 replayed, 194 exact
cache hits, 0 replay fallbacks, `tasks/` byte-identical to the committed folders (`changed_task_files` and
`changed_evidence_results` are empty), the same request sequence as the recorded run. This is one run on one runner; the
`--docker` mode on Linux, other distributions, macOS and arm64 were not tried.

## Previous task set (tag `tasks-click-8.5.1-r5`): files labelled `-r5` (they had no label until round 6)

| Files | Check | Clone of | Result |
|---|---|---|---|
| `verify-container-windows-r5.json`, `-r5.log` | `scripts/verify-fresh-clone.ps1 -Docker` (`scripts/docker-run.ps1 all --exclude prompt-choice-menu`) | `efe01d4` | PASS, 40.2 minutes |

Five tasks built, nop 0.0 and oracle 1.0, 0 live calls, 0 replay fallbacks, task folders byte-identical, the same 189
model requests in the same order (189 exact cache hits), no changed test lists, offline or mutation results. The
`--exclude` option was read by the script from the committed `evidence/run-summary.json`. Both files are written
without a byte-order mark (fixed in the script in round 5), so `json.load` reads the result. Only the container mode
was run for r5; the native and Git Bash modes were not repeated.

## Previous task set (tag `tasks-click-8.5.1-r4`): files labelled `-r4` (they had no label until round 5)

The two `verify-*-windows-r4` files start with a UTF-8 byte-order mark, as the script wrote them then; they are kept as written.

| Files | Check | Clone of | Result |
|---|---|---|---|
| `verify-native-windows-r4.json`, `.log` | `scripts/verify-fresh-clone.ps1` (native venv) | `94c4ac8` | PASS, 62.8 minutes |
| `verify-container-windows-r4.json`, `.log` | `scripts/verify-fresh-clone.ps1 -Docker` (`scripts/docker-run.ps1 all`) | `94c4ac8` | PASS, 41.9 minutes |
| `verify-docker-mingw64-r4.json`, `.log` | `scripts/verify-fresh-clone.sh --docker` (`scripts/docker-run.sh all`) under Git Bash on the Windows host | `94c4ac8` | PASS, 42.0 minutes |

`94c4ac8` holds the r4 tasks, recorded answers and generator of the tagged commit `5eda65e`, plus the r4 solver and
validation evidence. In all three: five tasks built, nop 0.0 and oracle 1.0, 0 live calls, 0 replay fallbacks, task
folders byte-identical, the same 180 model requests in the same order as the recorded run (180 exact cache hits).

* The native run lists `test_lists.json`, `offline.json` and `mutation.json` of each task as changed. They differ from
  the committed files only in line endings (CRLF written on Windows); `git diff --ignore-cr-at-eol` shows no change.
  The two container runs list none.
* The bash script ran under Git Bash, not on Linux. Its `host` field reads `nt` because the result is written by the
  Windows Python. No native Linux or macOS host was used.
* This time no file watcher was attached to the logs; the native log is complete.

## Previous task set (tag `tasks-click-8.5.1-r3`): files labelled `-r3`

| Files | Check | Clone of | Result |
|---|---|---|---|
| `verify-native-windows-r3.json`, `-r3.console.txt`, `-r3.log` | native venv | `a7f729c` | PASS, 62 minutes |
| `verify-container-windows-r3.json`, `-r3.log` | `-Docker` | `a7f729c` | PASS, 41.7 minutes |
| `verify-docker-mingw64-r3-failed-build-context.json`, `.log` | `verify-fresh-clone.sh --docker` under Git Bash | `a7f729c` | FAIL: the pipeline never started |
| `verify-docker-mingw64-r3.json`, `-r3.log` | the same, after the `docker-run.sh` fix | `33f3fda` | PASS, 39.6 minutes |

* `verify-native-windows-r3.log` has only three lines: a file watcher used to follow that run held the log open, so the
  script's appends failed. `verify-native-windows-r3.console.txt` is the complete console output (with the resulting
  PowerShell write errors).
* The failed Git Bash run: `scripts/docker-run.sh` passed `docker build` a `/c/...` path that the Windows Docker client
  cannot open with path conversion off (`unable to prepare context`). Its check values come from the committed
  evidence, because the pipeline never ran; only the FAIL and the exit code describe that run. `docker-run.sh` builds
  from a relative context since commit `33f3fda`.
* The r3 tasks contain test assertions that the fairness review had dropped (`docs/MANUAL_FIXES.md`, round 4); these
  checks show that r3 was reproducible, not that its tests were right.

## Round-2 task set

| File | Check | Clone of | Result |
|---|---|---|---|
| `verify-native-windows-r2-failed.log` | native venv | `ae3ee17` | did not finish: no PASS |

`prepare` and the replayed mining, ranking and gate calls matched the recording. About five minutes into the first build
the host ran out of virtual memory (`WinError 1455`). The pipeline then treated that error as a failure of the candidates
being built and moved on, so the run diverged and strict replay stopped it (`ReplayMiss`). No `verify-result.json` was
written. The generator now stops on such environment errors (`docs/MANUAL_FIXES.md`, round 3).
