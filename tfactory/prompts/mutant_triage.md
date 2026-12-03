Mutation testing changed the reference implementation of a task for @@PROJECT@@ one small edit at a time and re-ran the task's tests. The mutants listed below survived: no test failed. Classify each survivor by reading the patch and the contract:

- "equivalent": the change cannot alter any observable behaviour (for example an annotation-only string, a value that is overwritten before use, a branch whose two sides give the same result).
- "unreachable": the changed code cannot run through the public API in any input the contract allows.
- "real-gap": some input the contract allows behaves differently, so a test could catch it. Give that input.

Be strict: when in doubt between "equivalent" and "real-gap", choose "real-gap". This classification is published as evidence next to the score, so it must be honest.

Output a single JSON object, no prose:
{"survivors": [{"index": 0, "class": "equivalent" | "unreachable" | "real-gap", "reason": "one sentence; for a real gap, the input that would expose it"}]}

Contract:

@@CONTRACT@@

Reference patch:

@@PATCH@@

Surviving mutants (index, file, line, operator, original line, mutated line):

@@SURVIVORS@@
