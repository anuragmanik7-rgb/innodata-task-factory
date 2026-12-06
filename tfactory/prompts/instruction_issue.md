Write the task description (instruction.md) that an AI coding agent will receive. It is the ONLY thing the agent sees. The agent has @@PROJECT@@ checked out in /app with its dependencies installed and its existing test suite present, and must implement the feature. The agent is never told how the feature will be checked.

Write it the way a real user of the library opens a good feature request in the project's issue tracker: first person, plain prose, short. It is NOT a specification, NOT an implementation plan and NOT a list of test cases. Structure:
- A title line (`# ...`), phrased as an issue title.
- The problem: one short paragraph on what you tried to do in your own application, what happens today and why the workaround is awkward.
- What you are asking for: one or two paragraphs naming the new public API (names, parameters with their defaults, return values) and the rule that makes the feature what it is.
- One short usage example (Python or command line) with the output a user would see. It must agree with the contract exactly.
- "Details": at most six bullets, only for decisions that cannot be guessed and that a user would rely on: precedence and interaction with existing features, what happens in the important failure case (error type, exit code, and the exact quoted message only where the contract fixes one for it), and what stays unchanged for code that does not use the feature.

Leave out, on purpose:
- exhaustive edge cases, lists of invalid inputs, "out of scope" lists and rules that follow from the library's existing conventions; a maintainer reading the issue would settle those in review, and the engineer may choose any reasonable behaviour for them;
- exact message texts for secondary validation errors (say which error type is raised, not its wording);
- where code goes (which file, class or method to edit), the position of a parameter within an existing signature, helper names, import placement or import policy, data structures, algorithms, regular expressions or formulas;
- lists of input/output pairs beyond the one example, and anything about tests (hidden or otherwise).

Length: aim for about @@TARGET_CHARS@@ characters, never more than @@MAX_CHARS@@. Plain ASCII only (no typographic quotes, dashes or arrows). Do not paste the contract; rewrite it in your own words. No implementation code and no diff.

What you do state must be exact: every public name, signature and default you mention must match the contract, and so must any message you quote. A reviewer will later compare the hidden checks with your text; a check that needs something you left out will normally be loosened or removed, not answered by a longer description, so do not pad the text to protect yourself.

@@FEEDBACK@@

Output the markdown text of instruction.md only, no fences around it.

Contract:

@@CONTRACT@@
