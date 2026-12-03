Rank these candidate tasks for an evaluation set of five. Prefer candidates that are:
1. realistic and valuable as a pull request to click,
2. precisely specifiable (no hidden design choices an agent could not infer from a written description),
3. reliably testable offline and deterministically,
4. substantial enough to need real engineering (several behaviours, edge cases, interaction with existing code) but not sprawling.

The final set will contain one task per axis where possible, so rank within the whole list; do not try to balance axes yourself.

Output a JSON array of ids from best to worst, no prose, covering every id exactly once. Example: ["a", "b"]

Candidates:

@@CANDIDATES@@
