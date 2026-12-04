# Solver evidence (analysis written by hand; everything else in this folder is written by `tfactory agent-run`)

A real coding agent was run on the committed tasks (tag `tasks-click-8.5.1-r3`) with the organizers' own command, a
real agent in place of `nop` / `oracle`:

    tfactory agent-run --task tasks/click-cf19179/<task> --max-budget-usd 3
    # = harbor run -p <task> -a claude-code -m anthropic/claude-sonnet-5-5 -k 1 -o out/agent-runs/... -y --ak max_budget_usd=3.0

Agent: Claude Code (installed by Harbor 0.25.0 in the task container), model Claude Sonnet 5.5, one attempt per task,
3 USD cap per attempt. The agent sees only `instruction.md` and the repository; the hidden tests run in the separate
verifier container. Costs are Claude Code's own `total_cost_usd` as recorded by Harbor in `result.json`.

| Task | Reward | Feature tests failed | Cost (USD) | Wall clock | Files the agent changed |
|---|---|---|---|---|---|
| help-sections | 1.0 | 0 of 21 | 0.14 | 449 s | `src/click/core.py` |
| path-extensions | 1.0 | 0 of 50 | 0.15 | 472 s | `src/click/types.py` |
| runner-assert-helpers | 1.0 | 0 of 36 | 0.14 | 461 s | `src/click/testing.py` |
| prompt-choice-menu | 1.0 | 0 of 33 | 0.12 | 508 s | `src/click/termui.py`, `__init__.py`, docs, changelog |
| mutually-exclusive-group | no result | - | 0.00 | - | - |

Total 0.55 USD. No regression test failed in any finished run (the reward would be 0.0 otherwise).

**mutually-exclusive-group has no solver result for this task set.** All three attempts (`setup-timeout-1` to `-3`)
stopped before the agent started: Harbor's agent setup (installing Claude Code in the container from
`downloads.claude.ai`) exceeded its 360-second limit (`AgentSetupTimeoutError` in `harbor-output.txt`). No model call
was made (cost 0). The same install had worked for the four runs before it, minutes earlier, so this is the
environment, not the task. The task's description, tests and reference solution are the same as in the previous set
(tag `tasks-click-8.5.1-r2`), where the same agent scored 0.971 (34 of 35 feature tests; that run is in git history at
commit `ae3ee17`, `evidence/agent-runs/mutually-exclusive-group/`). The one failed test there,
`test_command_twice_no_duplicate`, expects a second `@command` on the same function to get no declarations at all,
while the description only says entries must not be duplicated. That ambiguity is still in the task: the new
deterministic check catches unnamed exception types, not under-specified values like this one.

## What changed since the previous solver runs

The previous set had `group-aliases`, where the agent failed two tests that expected an `AssertionError` from a bare
`assert` the description never mentioned. The generator now drops such expectations (`docs/MANUAL_FIXES.md`); the
regenerated `group-aliases` was then rejected by the fairness review and replaced by `help-sections`.

## Limits

One attempt per task, one agent and one model (the same model family that generated the tasks), so these rewards say
little about difficulty for other agents, and they do not separate the model-assigned difficulty labels (all four
finished runs scored 1.0). They are evidence that the descriptions of four tasks were sufficient for this agent.
