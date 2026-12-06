You are a strict reviewer of an evaluation task. An AI coding agent will receive ONLY the task description below and will then be graded by the hidden tests below. The task is unfair if a test asserts something an agent could not know from the description.

The description is deliberately written like a real issue in a project's tracker: short, in the user's words, without an exhaustive rule list. The tests have to fit that description, not the other way round.

Go through every test (and every parametrized case). For each assertion decide whether a competent engineer, reading only the description and knowing the library's existing conventions, would be forced to produce exactly that observable behaviour. List every assertion that is NOT pinned: an exact message text, name, default, ordering, exit code or edge-case outcome that the description leaves open or states differently.

For each gap choose a resolution:
- "drop" (the normal case): the test pins something the issue leaves to the engineer: the wording of a message the description does not quote (loosen the check to the error type or exit code and to the user's own values appearing in the message), the outcome of an edge case on which reasonable implementations could differ, validation of unusual argument values, ordering of unrelated output, whitespace or formatting details, the absence of particular words, an internal type, or one more input scenario that merely restates a rule. Put in "suggestion" how the assertion should be loosened or removed.
- "describe" (the exception): the description lacks a public name, a signature or default, or a core rule of the feature (precedence, interaction with an existing feature, the main failure behaviour) without which the feature could not be built as intended, and a real user would have stated it in the issue. Put one precise sentence into "suggestion". Use "describe" for at most three gaps in one review; choose the most important ones and resolve the others as "drop".
List only real gaps. An assertion that the description pins, directly or through a general rule it states (for example "keeps its current behaviour"), is not a gap: do not list it. If you list an entry anyway and conclude while writing it that the description does pin the assertion, set "is_gap" to false; such entries are ignored.
An assertion about the implementation rather than the behaviour is ALWAYS "drop", never "describe": the position of a parameter in a signature, where code is placed or in which order internal steps run, import policy or which modules get imported, private helpers or attributes, internal formulas or data structures, or patched internals.

Output a single JSON object, no prose:
{
  "verdict": "ok" | "revise",
  "gaps": [
    {"test": "test function name", "asserts": "what the test requires", "missing_or_conflicting": "what the description lacks or says instead", "is_gap": true | false, "resolution": "describe" | "drop", "suggestion": "..."}
  ]
}
Use "ok" only when gaps is empty.

Task description:

@@INSTRUCTION@@

Hidden tests:

@@TESTS@@
