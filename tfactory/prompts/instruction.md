Write the task description (instruction.md) that an AI coding agent will receive. It is the ONLY thing the agent sees. The agent has @@PROJECT@@ checked out in /app with its dependencies installed and its existing test suite present, and must implement the feature. The agent is never told how the feature will be checked.

Write it as a realistic feature request, the way a user or maintainer opens a good issue. It is NOT a specification, NOT an implementation plan and NOT a list of test cases:
- A title line (`# ...`).
- Motivation: one short paragraph on what users cannot do today, or what is awkward, and why it matters.
- The proposal: one paragraph on what the feature does from the user's point of view, naming the new public API (names, parameters with their defaults, return values).
- One or two short usage examples (Python or command line) with the output a user would see. Examples must agree with the contract exactly.
- "Behaviour": a short bullet list of the rules a user needs to rely on: defaults, how edge cases behave, the exact quoted text of user-facing messages and errors with their error type or exit code, and how the feature interacts with existing features. Group related cases into one bullet; state each rule once.
- "Compatibility": one or two sentences: code that does not use the feature behaves exactly as before; existing tests must keep passing.

Never write:
- where code goes (which file, class or method to edit, "at the start of", "directly after"), the position of a parameter within an existing signature, helper names, import placement or import policy, data structures, algorithms, regular expressions or formulas. Describe what the user observes; how to achieve it is the engineer's job. Constraints that the existing test suite enforces need no mention: the agent can run that suite.
- lists of input/output pairs beyond the one or two examples, or anything about tests (hidden or otherwise).

Length: aim for about @@TARGET_CHARS@@ characters, never more than @@MAX_CHARS@@. Plain ASCII only (no typographic quotes, dashes or arrows); refer to a non-ASCII character by its code point and name, for example U+0665 ARABIC-INDIC DIGIT FIVE. Do not paste the contract; rewrite it in your own words. No implementation code and no diff.

Precision still matters: include every public name, signature, default, quoted message, error type and exit code from the contract, and every rule a competent engineer could not guess, so that two engineers reading your text would build the same observable behaviour. A reviewer will later compare the hidden checks with your text and either ask you for a missing rule or have an over-specific check removed, so do not pad the text to protect yourself.

@@FEEDBACK@@

Output the markdown text of instruction.md only, no fences around it.

Contract:

@@CONTRACT@@
