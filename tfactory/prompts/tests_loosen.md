Below is a pytest module that checks a new feature of @@PROJECT@@. A reviewer compared it with the task description that an AI coding agent will receive and found assertions that the description does not pin down. The description will not be extended, so these assertions have to be loosened or removed.

Edit the file as little as possible:
- Change only the assertions listed below, each in the way the reviewer suggests (for example: check the exception type instead of the message text; check that a value appears in the output instead of comparing the whole output; delete one parametrized case).
- If a listed test has nothing left to check after that, delete the whole test function.
- Do not add tests, cases, helpers or imports. Do not rename anything. Do not touch any test that is not listed. Do not reformat the file.
- Every remaining test must still pass against a correct implementation and fail without the feature.

Assertions to loosen or remove:

@@GAPS@@

Output format (exactly):
=== FILE: @@TEST_PATH@@ ===
<the complete edited python source, no markdown fences>
=== END ===

Current file:

@@TESTS@@
