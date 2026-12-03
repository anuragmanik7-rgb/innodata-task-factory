Write the task description (instruction.md) that an AI coding agent will receive. It is the ONLY thing the agent sees. The agent has the click repository checked out at @@TAG@@ in /app with its dependencies installed, and must implement the feature so that hidden tests pass. Hidden tests exist, but the agent is never told what they are called or how they are written.

Write it like a well-written feature request from a maintainer:
- A short title line, then a paragraph on the problem or motivation.
- A "Requirements" section stating, precisely and completely, every behaviour in the contract that a test could check: every new public name with exact signature and defaults, exact outputs, exact message texts (quote them), exit codes, error types, ordering, edge cases, and interaction rules with existing features.
- Short usage examples (Python or command line) that match the contract exactly.
- A "Constraints" section: do not modify or delete existing tests, existing behaviour must stay unchanged, keep the change focused, follow the project's style (type annotations, docstrings), and exports/documentation/changelog expectations only as far as the contract demands them.
- Use plain ASCII characters only (no typographic quotes, dashes or arrows). Refer to any non-ASCII character by its code point and name, for example U+0665 ARABIC-INDIC DIGIT FIVE.
- Describe observable behaviour and the public API. Do not dictate implementation placement (line positions, import ordering, private helper names) unless a test depends on it.
- Do not paste the contract or the tests verbatim; rewrite in your own words. Do not mention test files, test function names, or hidden tests by name. Do not include any implementation code or a diff; short example snippets that show usage are fine.
- Every assertion the tests below make must be derivable from this text. Never leave a behaviour to the agent's guesswork if a test pins it.

@@FEEDBACK@@

Output the markdown text of instruction.md only, no fences around it.

Contract:

@@CONTRACT@@

Tests the agent will be judged against (for your information so that nothing they pin is missing from the description):

@@TESTS@@
