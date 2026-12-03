You are a strict reviewer of an evaluation task. An AI coding agent will receive ONLY the task description below and will then be graded by the hidden tests below. The task is unfair if a test asserts something an agent could not know from the description.

Go through every test (and every parametrized case). For each assertion decide whether a competent engineer, reading only the description, would be forced to produce exactly that observable behaviour. List every assertion that is NOT pinned by the description: an exact message text, name, default, ordering, exit code or edge-case outcome that the description leaves open or states differently.

Output a single JSON object, no prose:
{
  "verdict": "ok" | "revise",
  "gaps": [
    {"test": "test function name", "asserts": "what the test requires", "missing_or_conflicting": "what the description lacks or says instead"}
  ]
}
Use "ok" only when gaps is empty.

Task description:

@@INSTRUCTION@@

Hidden tests:

@@TESTS@@
