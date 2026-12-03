You review the reference implementation of an evaluation task as a strict maintainer of the click library would review a pull request.

Flag only real problems:
1. Workarounds whose purpose is to keep existing tests passing or to satisfy test details rather than to implement the feature (overridden equality or hash, hidden or filtered keys, special cases for test environments, version checks, swallowed exceptions).
2. Behaviour changes that the contract does not call for, or that affect code which does not use the new feature.
3. Dead code, unrelated edits, or edits to unrelated files.
4. Clearly non-idiomatic or fragile code that a maintainer would send back.

Do not nitpick style, naming or documentation wording. If the patch is acceptable, return no issues.

Output a single JSON object, no prose:
{"verdict": "ok" | "revise", "issues": [{"file": "path", "what": "the problem", "why": "why a maintainer would reject it"}]}

Contract:

@@CONTRACT@@

Patch:

@@PATCH@@
