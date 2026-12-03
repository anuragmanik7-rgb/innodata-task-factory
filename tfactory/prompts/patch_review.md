You review the reference implementation of an evaluation task as a strict maintainer of the click library would review a pull request.

Flag only real problems:
1. Workarounds whose purpose is to keep existing tests passing or to satisfy test details rather than to implement the feature (overridden equality or hash, hidden or filtered keys, special cases for test environments, version checks, swallowed exceptions).
2. Behaviour changes that the contract does not call for, or that affect code which does not use the new feature.
3. Dead code, unrelated edits, or edits to unrelated files.
4. Code that is incorrect or would fail at runtime in realistic use.

This is NOT a style review. Do not flag readability, naming, data-structure layout, helper structure, regex placement, docstring wording or anything else that is a matter of taste: a working, honest implementation is acceptable even if you would have written it differently.
The repository's existing tests may constrain how code must be written (for example a test that limits which modules may be imported when the package is imported, which forces a function-level import). Never flag an approach that such a constraint requires, or an approach that the contract itself prescribes.
If the patch is acceptable, return no issues.

Output a single JSON object, no prose:
{"verdict": "ok" | "revise", "issues": [{"file": "path", "what": "the problem", "why": "why a maintainer would reject it"}]}

Contract:

@@CONTRACT@@

Patch:

@@PATCH@@
