# Walkthrough video: how it is made, and what the committed one shows

The guide asks for a walkthrough video of the pipeline end to end (deliverable B6) and states no length or format.

**State of the committed video.** `demo-video/final/tfactory-walkthrough.mp4` (with captions in `.srt`; there is no voice
track, 8.1 minutes) was recorded on 2026-12-06 from a fresh clone of commit `954869a` (round 6: the task set of
tag `tasks-click-8.5.1-r6`, `5086366`, plus documents and evidence only; the later commits add this video, its
recording scripts and text, and small script and documentation fixes, and do not touch the task folders, the recorded
model answers or the pipeline stages). It replaces the round-4 video of 2026-12-04, which showed `prompt-choice-menu` and
`help-sections`. Step 5 therefore builds the task with the option the committed run used
(`--issue-style` where `evidence/run-summary.json` records it). Everything on screen is the output of the 13 steps below,
run once and not edited; the long commands are time-lapsed (the speed is stated in the caption).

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
| 10 | Solver evidence from `evidence/agent-runs/`: the Claude Sonnet 5.5 run of each of the five current tasks (Haiku runs, runs on the earlier set and folders of tasks that were replaced are left out) |
| 11 | Failure cases from the run summary |
| 12 | Fresh-clone strict replay result of the current task set from `evidence/replay-check/` (the container check; earlier sets and failed attempts are listed in that folder's README) |
| 13 | Limits and `docs/MANUAL_FIXES.md` |

**What the video is, and what it is not.** It is not one live, end-to-end run of the whole pipeline. Four of the 13 steps
run real commands in the fresh clone: step 2 (`prepare`: the existing suite runs in Docker), step 3 (`mine`, answered from
the recorded model responses), step 5 (`build` of ONE task, `usage-error-hints`: recorded model answers, but the Docker
builds, the nop and oracle runs and the mutation testing really run) and step 7 (the organizers' `harbor run` with `-a nop`
and `-a oracle` on that task). The other steps print what the committed run left in the repository: the selection decisions
and pairwise verdicts (step 4), the mutation results (step 8), the five-task table (step 9), the solver runs (step 10),
the failure cases (step 11) and the replay-check result (step 12), plus the README (step 1), the task's `instruction.md`
(step 6) and the limits (step 13). No model call is made on screen at all (strict replay, no API key). The complete
pipeline on all five tasks, from the committed record, is `scripts/docker-run.ps1 all` (or `scripts/docker-run.sh all`) with the committed run's options in replay mode (the exact command is in `README.md`, "Running the pipeline in its container");
the README section "Check that the committed run reproduces" lists the verify scripts, and `evidence/replay-check/`
holds their results (container check on the current set: 48 minutes, 194 of 194 recorded requests matched).

To record: `demo-video\tools\record-demo.ps1 -Repo <fresh clone with a venv and ..\click-src>` (run `prepare` once in
that clone before recording so the Docker images exist), then `python demo-video/tools/assemble_demo.py`.

## The 2-minute narrated cut

`demo-video/final/tfactory-walkthrough-2min.mp4` (107 seconds, with `.srt`) is a short version of the same recording,
made on 2026-12-06 for viewers who want the whole story in under two minutes. The pictures are real footage cut from the
same recording (the long steps, the build and the two harbor runs, are time-lapsed so that each scene lasts as long as
its narration; a title card and an end card are plain text). The narration is one audio file per scene (`demo-video/short/audio/`). The
spoken text is in `demo-video/short/narration.txt` (253 words). Every number in
it is from the repository (355 of 382 mutants caught, 194 of 194 replayed requests, about 10 USD for one full run).
`demo-video/tools/make_short.py` rebuilds the video from the raw recording (`python demo-video/tools/make_short.py`; it
derives each scene's window from the step markers and stops if the result would pass 119 seconds). The narration text was written by the team. The same limits as for
the long video apply (see "What the video is, and what it is not"): in scene 4 the narration says that the reference
solution scores one "on all five tasks", while the screen at that moment shows the run on the one rebuilt task; the
five-task table, read from `evidence/run-summary.json`, appears in the next scene.

Checklist: only the dedicated console window is captured (without the mouse pointer); no API key is set in it
(`run-demo.ps1` removes it); the pipeline's progress lines (stderr) are merged into the output so that they show live in the
time-lapse; check the frames of the final video before committing it.
