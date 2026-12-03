# Walkthrough video: shot list and narration

The guide asks for a walkthrough video of the pipeline end to end (deliverable B6). It states no length or format, so
the running time below is our own target: about ten minutes. Everything shown is real output from the final run; nothing is
mocked. A full task build takes six to eight minutes, so the live build in shot 6 is shown time-lapsed, with the real
elapsed time on screen.

Before recording: close other chats and windows (the app-window capture shows whatever is open), make sure no API key
is visible anywhere, and run `docker ps` to confirm Docker is up.

| # | Shot (about) | On screen | Say |
|---|---|---|---|
| 1 | 0:30 | `README.md` top, then `docs/REQUIREMENTS.md` | "This is a pipeline, not a set of hand-written tasks. It reads pallets/click at release 8.5.1 and produces five Harbor feature tasks, each checked by the organizers' own commands." |
| 2 | 0:45 | Terminal: `tfactory --help`; `tfactory prepare --repo ..\click-src --commit cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (or its saved output) | "Step one pins the commit to the full 40-character hash, requires a clean tree and runs the existing suite three times in Docker. The 2,434 existing tests that pass in all three runs form the baseline; anything flaky is dropped." |
| 3 | 1:00 | `evidence/stages/mining.json` (14 candidates accepted, 1 dropped as not novel) | "One model call proposes features from an outline of the code. Each candidate's new names are searched in the base tree, in upstream main and in later commits. One candidate was dropped because its names already exist upstream." |
| 4 | 0:45 | `evidence/stages/ranked-queue.json`, then the diversity table in `report/index.html` | "A second call ranks them. A diversity gate then takes only candidates from different feature areas with low file overlap and low interface-word similarity. The five results use five areas; the highest file overlap is 0.5 and the highest vocabulary similarity is 0.3." |
| 5 | 1:30 | `evidence/<task>/contract.md`, `evidence/<task>/synthesis.json` (rounds) | "The contract is the single source of truth. Tests are written from it without seeing any implementation. A reference patch is produced as exact edit blocks, applied in a scratch git repo, and the real `git diff` becomes the solution. It is run in the container, repaired for up to five rounds, and a maintainer-style review rejects workarounds. Then the solution is broken one line at a time; any change the tests miss is shown to the test writer, who adds tests for it." |
| 6 | 1:30 | Terminal: `tfactory build --repo ..\click-src --id bytesize-param-type` (time-lapse, elapsed time shown); then `evidence/<task>/review.json` | "Then the task description is written from the contract alone, as a short feature request of about four to five thousand characters, and checked: ASCII only, no test or function names. A reviewer lists every assertion the description does not pin down. For each one either a sentence is added to the description or the over-specific assertion is dropped from the tests; if gaps remain after two rounds the task is rejected." |
| 7 | 1:30 | Terminal: the organizers' commands on one task: `harbor run -p tasks/click-cf19179/<task> -a nop -k 1 -o out/nop --no-delete -y` then the same with `-a oracle` | "No-op agent: reward 0.0. Reference solution: reward 1.0. These are the judges' exact commands. `harbor lint` is clean too." |
| 8 | 1:00 | `evidence/<task>/offline.json`, `evidence/<task>/mutation.json` | "The feature tests are re-run with Docker networking disabled. Mutation testing then breaks the reference solution one line at a time: 88 to 100 percent of the mutants are caught, and the six survivors are explained in the technical document." |
| 9 | 1:00 | `report/index.html`: validation matrix, variation table, model usage | "Five tasks, all with nop 0.0 and oracle 1.0. 240 calls to Claude Sonnet 5.5 for the whole development, 18.27 dollars of the 50 dollar cap." |
| 10 | 0:45 | `evidence/<failed-candidate>/failure.txt`, "Failure cases" in the report | "Two candidates failed and were replaced automatically, each with its reason: one reference solution did not converge in five rounds, and one description still left test assertions unpinned." |
| 11 | 0:45 | Fresh clone, `TFACTORY_LLM_MODE=replay`, no API key set, `tfactory build --id echo-table` (time-lapse), then `evidence/replay-check/README.txt` | "A judge can reproduce the tasks from the stored model responses without a key. Docker and Harbor are still needed. We did this for all five tasks from a fresh clone: identical task folders, nop 0.0, oracle 1.0, 0 dollars spent. Where a repair prompt quotes pytest output that differs between machines, replay uses the response recorded for the same step, and says so." |
| 12 | 0:30 | `docs/TECHNICAL.md` section 8; `docs/MANUAL_FIXES.md` | "Limits, stated plainly: one model family generates and reviews, surviving mutants can be equivalent mutants, and the novelty check only sees the history we fetched. No task file was edited by hand." |

## Numbers to read from the files, not from memory

All figures live in `evidence/run-summary.json` and `docs/TECHNICAL.md` section 9. Read them off the screen while recording
instead of from this page, so the video and the evidence cannot disagree.

## Privacy and clean-up checklist for the recording

- The raw screen recording captures the whole Claude app window and may show earlier chats. Blur or cut those parts before publishing.
- An early tool output in the session showed the API key. Blur it, and rotate the key after the hackathon.
- Set a spend limit on the key's workspace in the Anthropic Console; the 50 dollar cap in the pipeline is client-side only.
