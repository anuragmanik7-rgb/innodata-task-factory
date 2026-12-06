# Solver evidence (analysis written by hand; everything else in this folder is written by `tfactory agent-run`)

A real coding agent was run on the committed tasks (tags `tasks-click-8.5.1-r4`, for `config-file-source`
`tasks-click-8.5.1-r5`, and for `usage-error-hints` `tasks-click-8.5.1-r6`) with the organizers' own command, a
real agent in place of `nop` / `oracle`:

    tfactory agent-run --task tasks/click-cf19179/<task> --max-budget-usd 3
    # = harbor run -p <task> -a claude-code -m anthropic/claude-sonnet-5-5 -k 1 -o out/agent-runs/... -y --ak max_budget_usd=3.0

Agent: Claude Code (installed by Harbor 0.25.0 in the task container), model Claude Sonnet 5.5, one attempt per task,
with a cap per attempt (3 USD for the r4-set runs, 0.6 USD for the r5 and r6 runs; each table row says which). The
agent sees only `instruction.md` and the repository; the hidden tests run in the separate
verifier container. Costs are Claude Code's own `total_cost_usd` as recorded by Harbor in `result.json`.

Current task set (r6: four task folders unchanged since r4 or r5, one new), Claude Code with Sonnet 5.5, folder
`claude-code-claude-sonnet-5-5` in each task folder:

| Task | Run on | Reward | Feature tests failed | Cost (USD) | Wall clock | Files the agent changed |
|---|---|---|---|---|---|---|
| mutually-exclusive-group | r4 task files (unchanged since) | 1.0 | 0 of 35 | 0.25 | 487 s | `src/click/core.py`, `decorators.py`, `__init__.py` |
| path-extensions | r4 task files (unchanged since) | 1.0 | 0 of 43 | 0.15 | 473 s | `src/click/types.py` |
| runner-assert-helpers | r3 run; task files identical in r4, r5, r6 | 1.0 | 0 of 36 | 0.14 | 461 s | `src/click/testing.py` |
| config-file-source | r5 task files (unchanged in r6), `--max-budget-usd 0.6 --agent-setup-timeout-multiplier 3` | 1.0 | 0 of 31 | 0.12 | 502 s | 102 patch lines |
| usage-error-hints (new in r6, issue-style description) | r6 task files, `--max-budget-usd 0.6 --agent-setup-timeout-multiplier 3` | 1.0 | 0 of 41 | 0.37 | 532 s | 192 patch lines |

Tasks that are no longer in the set (their folders here are kept as history):

| Task | Run on | Reward | Feature tests failed | Cost (USD) | Wall clock | Files the agent changed |
|---|---|---|---|---|---|---|
| help-sections (r3 to r5; replaced in r6) | r3 run; task files identical in r4 and r5 | 1.0 | 0 of 21 | 0.14 | 449 s | `src/click/core.py` |
| prompt-choice-menu (r4 only; replaced in r5) | r4 task files | 1.0 | 0 of 33 | 0.12 | 471 s | `src/click/termui.py`, `__init__.py`, docs, changelog |

No regression test failed in any run (the reward would be 0.0 otherwise). `help-sections` and `runner-assert-helpers`
were not run again after r3: their task folders are byte-identical between tags `-r3` and `-r4`. The three r4 runs
cost 0.52 USD.

**The r6 task, plainly.** `usage-error-hints` is the task with the model-assigned label "hard" and the short
issue-style description (3,053 characters; it does not give the wording of the four validation errors and leaves
several edge cases open). Claude Code with Sonnet 5.5 solved it in its single attempt: 41 of 41 feature tests, no
regression. That shows the short description was sufficient for this agent and that the task is fair; it does not
show the task is hard. The only difference from the other tasks is cost: 0.37 USD, the highest of all runs (0.12 to
0.25 for the others), from 550,714 input tokens (495,948 of them cache reads) and 18,404 output tokens. One attempt,
one model. No weaker model was scored on this task: a Haiku 5.5 run was started and stopped by the operator before
verification (owner decision in round 6 to use Sonnet 5.5 only); it has no reward and no folder here, and its cost
(0.033 USD) is in `evidence/solver_ledger.jsonl`.

`mutually-exclusive-group` was run with `--agent-setup-timeout-multiplier 3` (passed to `harbor run`: Harbor's agent
setup, which installs Claude Code in the container, gets 3 x 360 s). This is a harness setting; the task is unchanged.
On the r3 set, three attempts without it stopped in that setup step (`AgentSetupTimeoutError`, no model call); they are
kept as `r3-setup-timeout-1` to `-3`.

## Weaker agent: Claude Code with Claude Haiku 5.5 (round 5 only, difficulty measurement; not repeated in round 6)

Same command with `--model anthropic/claude-haiku-5-5 --max-budget-usd 0.25 --agent-setup-timeout-multiplier 3`, one
attempt per task, on the five r5 tasks (folder `claude-code-claude-haiku-5-5`). `help-sections` has since been
replaced; the other four are still in the set:

| Task | Reward | Feature tests failed | Cost (USD) | Wall clock | Patch lines |
|---|---|---|---|---|---|
| mutually-exclusive-group | 1.0 | 0 of 35 | 0.043 | 562 s | 222 |
| help-sections (replaced in r6) | 1.0 | 0 of 21 | 0.029 | 651 s | 124 |
| path-extensions | 1.0 | 0 of 43 | 0.025 | 518 s | 145 |
| runner-assert-helpers | 1.0 | 0 of 36 | 0.020 | 562 s | 144 |
| config-file-source (r5) | 1.0 | 0 of 31 | 0.028 | 502 s | 144 |

0.145 USD for the five runs. What this shows, plainly: the smaller model also solved all five on the first attempt with
no failed feature or regression test, so these tasks do not separate Sonnet 5.5 from Haiku 5.5, and the model-assigned
difficulty labels (one hard, two medium, two easy) are not borne out by solver results. The replacement task is more
novel (novelty check "no" instead of "partly") but not harder. The tasks are valid (nop 0.0,
oracle 1.0, hidden tests the agent never sees, mutation-tested) but on the easy side for current coding agents; one
attempt per task is a small sample.

## Earlier runs kept as history

* `r3-claude-code-claude-sonnet-5-5` in `path-extensions` and `prompt-choice-menu`: runs on the r3 tests (reward 1.0
  each, 0.15 and 0.12 USD). The r4 tests of these tasks are looser, so these are not results for r4.
* `mutually-exclusive-group/r3-setup-timeout-1` to `-3`: the three setup timeouts on the r3 set (cost 0).
* On the r2 set (git history, commit `ae3ee17`) the same agent scored 0.971 on `mutually-exclusive-group`. It failed
  `test_command_twice_no_duplicate`, which expected a second `@command` on the same function to get no declarations;
  the description does not say that. The fairness review had asked for that assertion to be dropped, but a generator
  defect shipped the tests as they were before the review (`docs/MANUAL_FIXES.md`). In r4 the assertion is gone and the
  agent passed all 35 feature tests. The same defect explains the two `group-aliases` tests the agent failed on r2.

## Limits

One attempt per task, one agent and one model family (the same family that generated the tasks), so these rewards say
little about difficulty for other agents, and they do not separate the model-assigned difficulty labels (every
scored run is 1.0). They are evidence that the descriptions were sufficient for this agent, including the one short
issue-style description. No run in this folder shows a task to be hard.
