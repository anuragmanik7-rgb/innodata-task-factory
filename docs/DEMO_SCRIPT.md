# Walkthrough video: how it is made, and what the committed one shows

The guide asks for a walkthrough video of the pipeline end to end (deliverable B6) and states no length or format.

**State of the committed video.** `demo-video/final/tfactory-walkthrough.mp4` (with captions in `.srt`; there is no voice
track, about 8.5 minutes) was recorded on 2026-12-04 from a fresh clone of commit `702aab5`, which holds the current
pipeline and the current task set (tag `tasks-click-8.5.1-r4`). The later commits on this branch add the video, its
recording scripts and this text, and also change a little code and wording: an overall spend cap that counts the cost of
the agent runs as well (`tfactory/llm.py`, `tfactory/stages/agentrun.py`, `tests/test_budget.py`,
`evidence/solver_ledger.jsonl`), and the text about that cap in `README.md`, `docs/TECHNICAL.md`, `docs/REQUIREMENTS.md`
and `report/index.html`. They do not touch the task folders, the recorded model answers or the mining, synthesis and
validation stages. Everything on screen is the output of the 13 steps below, run once and not edited; the
long commands are time-lapsed (the speed is stated in the caption). The earlier video, recorded on 2026-12-03 from the
first version of the pipeline, was replaced.

The video is a recording of one scripted terminal session (`demo-video/tools/run-demo.ps1`), run in a fresh clone of this
repository in strict replay mode (no API key in the window). Every command is real and its output is real. Long
commands (prepare, one task build, the nop and oracle runs) are time-lapsed by `demo-video/tools/assemble_demo.py`;
nothing is cut except the "waiting for the recorder" screen before step 1.

The steps:

| Step | On screen |
|---|---|
| 1 | `README.md` top: what the pipeline is |
| 2 | `tfactory prepare` (time-lapse): commit pinned, existing suite run three times in Docker, progress lines per stage |
| 3 | `tfactory mine` replayed; `evidence/stages/mining.json`: areas, proposed, accepted, dropped as existing, malformed, and the first accepted candidates |
| 4 | The selection gate: `evidence/stages/selection.json` decisions with reasons; pairwise mechanic verdicts |
| 5 | `tfactory build` of one task (time-lapse): contract, behavioural tests, reference patch, strengthening, review, packaging, nop/oracle, mutation. The task is the committed task with the fewest repair rounds among those that the replayed `mine` call proposes (`build` reads `runs/current/candidates.json`) |
| 6 | That task's `instruction.md`: a feature request |
| 7 | The organizers' `harbor run` commands with `-a nop` and `-a oracle` (time-lapse) |
| 8 | `mutation.json`: eligible, sampled, killed, the survivors with their triage class |
| 9 | The five tasks from `evidence/run-summary.json` |
| 10 | Solver evidence from `evidence/agent-runs/` (runs on the current task files; the `r3-` folders, runs on the earlier set, are left out) |
| 11 | Failure cases from the run summary |
| 12 | Fresh-clone strict replay results of the current task set from `evidence/replay-check/` (native, container, Git Bash; earlier sets and failed attempts are listed in that folder's README) |
| 13 | Limits and `docs/MANUAL_FIXES.md` |

To record: `demo-video\tools\record-demo.ps1 -Repo <fresh clone with a venv and ..\click-src>` (run `prepare` once in
that clone before recording so the Docker images exist), then `python demo-video/tools/assemble_demo.py`.

Checklist: only the dedicated console window is captured (without the mouse pointer); no API key is set in it
(`run-demo.ps1` removes it); the pipeline's progress lines (stderr) are merged into the output so that they show live in the
time-lapse; check the frames of the final video before committing it.
