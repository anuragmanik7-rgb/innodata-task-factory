# Fresh-clone strict replay checks (this note is written by hand; the logs next to it are written by `scripts/verify-fresh-clone.*`)

| File | Check | Host | Result |
|---|---|---|---|
| `verify-native-windows-r2-failed.log` | `scripts/verify-fresh-clone.ps1` (native venv, strict replay, no API key) on a fresh clone of commit `ae3ee17` (previous task set, round 2) | Windows 11, Docker Desktop (WSL2), the same machine that produced the tasks | did not finish: no PASS |

What happened in the round-2 attempt: `prepare` and the replayed mining, ranking and gate calls matched the recording. About
five minutes into the first build the host ran out of virtual memory (`WinError 1455`, "the paging file is too small").
The pipeline treated that error as a failure of the candidates being built and moved on, so the run diverged from the
recorded one, and strict replay stopped it at the first request without a recording (`ReplayMiss`). No
`verify-result.json` was written because the host was still out of memory when the script reached its checks.

Checks of the current task set (tag `tasks-click-8.5.1-r3`): not yet run at this commit. See `docs/TECHNICAL.md`, section 9.
