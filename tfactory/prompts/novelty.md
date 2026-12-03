You check whether a proposed feature already exists in @@PROJECT@@ at the chosen commit, possibly under a different name or as a documented recipe. A search for the proposal's own new identifiers found nothing, but the same behaviour may exist under other names. Below are the proposal, the outline of the source modules it would change, and the passages of the documentation, the changelog and the source that share the most words with it.

Answer:
- "exists": "yes" if a user can already get the proposed observable behaviour with the library as it is (an existing parameter, function, class, documented pattern or setting), "partly" if a substantial part of it exists but the proposal adds clearly new behaviour, "no" otherwise.
- "evidence": the existing name or passage that shows it (quote the file), or "" if none.
- "reason": one sentence.

Output a single JSON object, no prose:
{"exists": "yes" | "partly" | "no", "evidence": "...", "reason": "..."}

Proposal:

@@CANDIDATE@@

Outline of the modules it would change:

@@OUTLINE@@

Related passages (file, paragraph):

@@PASSAGES@@
