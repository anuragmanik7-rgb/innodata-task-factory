Rank these candidate tasks for an evaluation set of five. Prefer candidates that are:
1. realistic and valuable as a pull request to @@PROJECT@@ (something users would actually ask for),
2. precisely specifiable from observable behaviour (no hidden design choices an agent could not infer from a written description),
3. reliably testable offline and deterministically,
4. substantial enough to need real engineering for their stated difficulty (several behaviours, edge cases, interaction with existing code) but not sprawling.

A separate deterministic gate later enforces variety (different areas, change kinds, extension points, source files and difficulties, and no shared core mechanic), so rank on quality within the whole list; do not try to balance the set yourself.

Output a JSON array of ids from best to worst, no prose, covering every id exactly once. Example: ["a", "b"]

Candidates:

@@CANDIDATES@@
