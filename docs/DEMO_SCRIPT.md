# Walkthrough video: how it is made, and what the committed one shows

The guide asks for a walkthrough video of the pipeline end to end (deliverable B6) and states no length or format.

**State of the committed video.** `demo-video/final/tfactory-walkthrough.mp4` (with captions in `.srt`; there is no voice
track) was recorded on 2026-12-03, from the **previous version** of the pipeline and its earlier task set (tag
`tasks-click-8.5.1`). It does not show the current selection gate, the mutation sampling and triage, the solver runs or
the current five tasks. The recording script below has been updated for the current pipeline, but it has **not been
re-recorded** yet; it is to be recorded from the final state of this branch (task set `tasks-click-8.5.1-r4`).

The video is a recording of one scripted terminal session (`demo-video/tools/run-demo.ps1`), run in a fresh clone of this
repository in strict replay mode (no API key in the window). Every command is real and its output is real. Long
commands (prepare, one task build, the nop and oracle runs) are time-lapsed by `demo-video/tools/assemble_demo.py`;
nothing is cut.

The updated script has these steps:

| Step | On screen |
|---|---|
| 1 | `README.md` top: what the pipeline is |
| 2 | `tfactory prepare` (time-lapse): commit pinned, existing suite run three times in Docker, progress lines per stage |
| 3 | `tfactory mine` replayed; `evidence/stages/mining.json`: proposed, accepted, dropped as existing |
| 4 | The selection gate: `evidence/stages/selection.json` decisions with reasons; pairwise mechanic verdicts |
| 5 | `tfactory build` of one task (time-lapse): contract, behavioural tests, reference patch, strengthening, review, packaging, nop/oracle, mutation. The task is the committed task with the fewest repair rounds among those that the replayed `mine` call proposes (`build` reads `runs/current/candidates.json`) |
| 6 | That task's `instruction.md`: a feature request |
| 7 | The organizers' `harbor run` commands with `-a nop` and `-a oracle` (time-lapse) |
| 8 | `mutation.json`: eligible, sampled, killed, the survivors with their triage class |
| 9 | The five tasks from `evidence/run-summary.json` |
| 10 | Solver evidence from `evidence/agent-runs/` (runs on the current task files; `r3-` folders are left out) |
| 11 | Failure cases from the run summary |
| 12 | Fresh-clone strict replay results of the current task set from `evidence/replay-check/` (native, container, Git Bash; earlier sets and failed attempts are listed in that folder's README) |
| 13 | Limits and `docs/MANUAL_FIXES.md` |

To record: `demo-video\tools\record-demo.ps1 -Repo <fresh clone with a venv and ..\click-src>` (run `prepare` once in
that clone before recording so the Docker images exist), then `python demo-video/tools/assemble_demo.py`.

Checklist: only the dedicated console window is captured; no API key is set in it (`run-demo.ps1` removes it); check
the frames of the final video before committing it.
