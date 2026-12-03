# Manual fixes and manual actions

## Task packages

None. Every file inside `tasks/` and `specs/generated/` is written by the pipeline (`tfactory run`) and has not been edited
by hand. A candidate that fails any check is discarded and replaced automatically; the discarded candidates and the
reason are in `evidence/run-summary.json`, `evidence/<candidate>/failure.txt` and the "Failure cases" section of
`report/index.html`.

## Evidence

Every file under `evidence/<task>/`, `evidence/stages/`, `evidence/prepare/`, `evidence/run-summary.json` and
`evidence/llm_ledger.jsonl` is written by the pipeline during the committed run. `evidence/agent-runs/<task>/` is written
by `tfactory agent-run`, and `evidence/replay-check/verify-*.{log,json}` by `scripts/verify-fresh-clone.*`. Two files are
written by hand and say so in their first line: `evidence/agent-runs/README.md` (analysis of the solver runs) and
`evidence/replay-check/README.md` (what each check run was and on which host).

## Manual actions by the operator (not fixes to generated files)

* Two attempts at the final run were stopped by hand because a pipeline defect discarded a good candidate, and the
  pipeline was fixed before the run that produced the committed tasks: the JSON reader took a `[]` quoted in the patch
  reviewer's prose as its answer (fixed in commit `5437f9a`), and a stray `===` line before a block terminator made a
  generated test file invalid Python (fixed in commit `2bf930e`). The ledger keeps the calls of both stopped attempts
  and of one earlier one-task trial run; they count toward the spend reported in `docs/TECHNICAL.md`.
* The committed run, the solver runs and the fresh-clone checks were started by hand with the commands given in
  `README.md` and `docs/TECHNICAL.md`.

Changes to the pipeline's own source code are in the git history of this repository.

`golden/click-duration/` is a separate, hand-built probe task that was used only to learn the Harbor 0.25 task format and to
check the validation harness before the generator existed (its validation logs are in `evidence/golden-click-duration/`).
It is not one of the five submitted tasks.
