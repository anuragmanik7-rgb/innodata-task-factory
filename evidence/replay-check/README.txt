Fresh-clone replay of all five tasks (commit 3215267), no API key, TFACTORY_LLM_MODE=replay, docker + harbor 0.25.0 only.
Commands (README "Re-running without an API key"): tfactory prepare, tfactory mine, then tfactory build --id <task> for each of the five.
Result: for every task the 12 task files (instruction, solution, tests, Dockerfiles, task.toml) are byte-identical to the committed ones
(line endings ignored), and test_lists.json, offline.json and mutation.json are identical; nop = 0.0 and oracle = 1.0 again. 0 USD spent.
Full log: replay-all-five.log. Where a repair prompt quoted pytest output that differs between machines (timings, set order), replay used the
response recorded for the same step; those cases are printed as "[replay]" lines in the log (option-requires-if r2 and r3, help-option-groups r2 to r5).
