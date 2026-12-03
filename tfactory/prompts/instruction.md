Write the task description (instruction.md) that an AI coding agent will receive. It is the ONLY thing the agent sees. The agent has the click repository checked out at @@TAG@@ in /app with its dependencies installed, and must implement the feature so that hidden tests pass. The agent is never told what the tests are or how they are written.

Write it the way a maintainer writes a good feature request or a short design note. It is NOT a specification and NOT a transcript of test cases:
- A short title line, then one or two paragraphs on the problem and the behaviour wanted.
- A "Requirements" section with one bullet per behaviour a user of the feature would notice: new public names with exact signatures and defaults, the exact quoted text of user-facing messages and errors, exit codes, error types, and how the feature interacts with existing options and commands. Group related cases into one bullet instead of listing every case.
- One or two short usage examples (Python or command line) that agree with the contract.
- A short "Constraints" section: do not modify or delete existing tests, existing behaviour must stay unchanged, keep the change focused, follow the project's style, and exports/documentation/changelog expectations only as far as the contract demands them.
- Length: aim for about @@TARGET_CHARS@@ characters or less, and never more than @@MAX_CHARS@@. If you are writing long lists, you are writing a test transcript: stop and summarise.
- Do not dictate regular expressions, algorithms, private helper names, import order or where code goes. Do not list input/output pairs one by one beyond the one or two examples. Do not describe what a test would check; describe what the feature does.
- Use plain ASCII characters only (no typographic quotes, dashes or arrows). Refer to any non-ASCII character by its code point and name, for example U+0665 ARABIC-INDIC DIGIT FIVE.
- Do not paste the contract verbatim; rewrite it in your own words. Do not mention test files, test function names or hidden tests. Do not include implementation code or a diff.
- Include every detail that the contract marks as part of the public behaviour and that a competent engineer could not guess (names, signatures, defaults, quoted messages, exit codes). A separate reviewer will later compare hidden tests against your text: it will either ask you to add a missing requirement or have an over-specific test removed, so do not pad the text to protect yourself.

@@FEEDBACK@@

Output the markdown text of instruction.md only, no fences around it.

Contract:

@@CONTRACT@@
