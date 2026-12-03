# Manual fixes to generated task packages

None. Every file inside `tasks/` is written by the pipeline (`tfactory run`) and has not been edited by hand. A candidate
that fails any check is discarded and replaced automatically; the discarded candidates and the reason are in
`evidence/run-summary.json` and in the "Failure cases" section of `report/index.html`.

Changes to the pipeline's own source code (as opposed to task packages) are in the git history of this repository.

`golden/click-duration/` is a separate, hand-built probe task that was used only to learn the Harbor 0.25 task format and to
check the validation harness before the generator existed. It is not one of the five submitted tasks.

## Evidence files copied rather than written by the run

`evidence/stages/mining.json`, `evidence/stages/ranked-queue.json` and the three `evidence/<candidate>/failure.txt` files are the
pipeline's own outputs, copied byte for byte from the untracked `runs/current/` folder. The pipeline only started writing them
into `evidence/` after the final run, so they were copied once; a new `tfactory run` writes them itself (`stages/orchestrate.py`).
Nothing inside `tasks/` was copied or changed.
