# Manual fixes to generated task packages

None. Every file inside `tasks/` is written by the pipeline (`tfactory run`) and has not been edited by hand. A candidate
that fails any check is discarded and replaced automatically; the discarded candidates and the reason are in
`evidence/run-summary.json` and in the "Failure cases" section of `report/index.html`.

Changes to the pipeline's own source code (as opposed to task packages) are in the git history of this repository.

`golden/click-duration/` is a separate, hand-built probe task that was used only to learn the Harbor 0.25 task format and to
check the validation harness before the generator existed. It is not one of the five submitted tasks.

## Evidence files

Every file under `evidence/` (including `evidence/stages/mining.json`, `evidence/stages/ranked-queue.json`,
`evidence/prepare/` and each `evidence/<candidate>/failure.txt`) is written by the pipeline during the run itself
(`stages/orchestrate.py`, `stages/prepare.py`). Nothing was copied in by hand for the current task set.
