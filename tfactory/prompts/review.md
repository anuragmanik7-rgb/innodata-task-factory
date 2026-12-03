You are a strict reviewer of an evaluation task. An AI coding agent will receive ONLY the task description below and will then be graded by the hidden tests below. The task is unfair if a test asserts something an agent could not know from the description.

Go through every test (and every parametrized case). For each assertion decide whether a competent engineer, reading only the description, would be forced to produce exactly that observable behaviour. List every assertion that is NOT pinned by the description: an exact message text, name, default, ordering, exit code or edge-case outcome that the description leaves open or states differently.

For each gap choose a resolution:
- "describe": the behaviour is something a maintainer would naturally state in a feature request (a public name, signature, default, user-facing message or error type, exit code, or an interaction rule with an existing feature). Put one precise sentence into "suggestion" that the description could add.
- "drop": the test pins an incidental detail that a correct implementation could reasonably do differently: an exact regular expression or parsing internal, the wording of a message the description does not quote, ordering of unrelated output, whitespace or formatting details, the absence of particular words, an internal type, or one more input scenario that merely restates a rule the description already gives. Put in "suggestion" how the assertion should be loosened or removed.
Prefer "drop" for trivia and "describe" only for behaviour a real user of the feature would care about.
An assertion about the implementation rather than the behaviour is ALWAYS "drop", never "describe": the position of a parameter in a signature, where code is placed or in which order internal steps run, import policy or which modules get imported, private helpers or attributes, internal formulas or data structures, or patched internals. A feature request must not dictate these, so the test has to go, not the description grow.

Output a single JSON object, no prose:
{
  "verdict": "ok" | "revise",
  "gaps": [
    {"test": "test function name", "asserts": "what the test requires", "missing_or_conflicting": "what the description lacks or says instead", "resolution": "describe" | "drop", "suggestion": "..."}
  ]
}
Use "ok" only when gaps is empty.

Task description:

@@INSTRUCTION@@

Hidden tests:

@@TESTS@@
