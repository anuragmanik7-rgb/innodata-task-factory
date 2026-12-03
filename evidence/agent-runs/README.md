# Solver evidence (analysis written by hand; everything else in this folder is written by `tfactory agent-run`)

A real coding agent was run on each of the five committed tasks with the organizers' own command, a real agent in place
of `nop` / `oracle`:

    tfactory agent-run --task tasks/click-cf19179/<task> --max-budget-usd 3
    # = harbor run -p <task> -a claude-code -m anthropic/claude-sonnet-5-5 -k 1 -o out/agent-runs/... -y --ak max_budget_usd=3.0

Agent: Claude Code (installed by Harbor 0.25.0 in the task container), model Claude Sonnet 5.5, one attempt per task,
3 USD cap per attempt. The agent sees only `instruction.md` and the repository; the hidden tests run in the separate
verifier container. Costs are Claude Code's own `total_cost_usd` as recorded by Harbor in `result.json`.

| Task | Reward | Feature tests failed | Cost (USD) | Wall clock |
|---|---|---|---|---|
| path-extensions | 1.0 | 0 of 50 | 0.21 | 450 s |
| group-aliases | 0.946 | 2 of 37 | 0.38 | 417 s |
| mutually-exclusive-group | 0.971 | 1 of 35 | 0.19 | 399 s |
| runner-assert-helpers | 1.0 | 0 of 36 | 0.11 | 354 s |
| prompt-choice-menu | 1.0 | 0 of 33 | 0.13 | 421 s |

Total 1.03 USD. No regression test failed in any run (reward would be 0.0 otherwise).

## What the failures say about the tasks

Both partial scores come from assertions the description does not pin down. By our own rule that is a defect of the
generator's fairness review, not of the agent. We did not change the tasks (they are generated; see
`docs/MANUAL_FIXES.md`) and did not regenerate them for this; the defects are listed here and in `docs/TECHNICAL.md`.

* **group-aliases** (`test_command_callable_with_aliases_rejected`, `test_group_callable_with_aliases_rejected`). The
  tests require `group.command(func, aliases=[...])` (the decorator applied directly, without parentheses) to raise an
  `AssertionError` whose message mentions `aliases`. The description only says the keyword "works with the parenthesised
  decorator form". The agent accepted the bare form instead. Even an agent that kept click's existing assertion would
  fail, because click's message does not mention `aliases`. An unpinned message detail: a fairness-review miss.
* **mutually-exclusive-group** (`test_command_twice_no_duplicate`). The description says "Applying `@command` twice to the
  same function must not duplicate entries." The test requires the second command to get no entries at all (the first
  `@command` consumes the declarations, as click already does for `@option`). The agent kept one entry on each command,
  which also satisfies the sentence as written. Ambiguous wording: a fairness-review miss.

The three full scores show that the descriptions of `path-extensions`, `runner-assert-helpers` and `prompt-choice-menu`
were sufficient for this agent. The agent's patches touched the same source files as the reference solutions; in three
runs it did not update the docs or changelog, which the tests do not check.

## Limits

One attempt per task, one agent and one model (the same model family that generated the tasks), so these rewards say
little about difficulty for other agents. They are evidence that the tasks are solvable from the description, and
they located two description defects that the pipeline's own checks missed.
