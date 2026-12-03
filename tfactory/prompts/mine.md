Below is an outline of the repository at the chosen commit (click @@TAG@@). Propose @@COUNT@@ candidate features that could each become one task.

Requirements for every candidate:
- A genuinely new capability or deliberate behaviour change that does not exist in this version (check the outline and the CHANGES.md head; do not propose things click already has).
- Implementable in roughly 40-250 changed lines across 1-4 source files, plus a re-export, docs and changelog entry where natural.
- Fully specifiable in prose: you can state every public name, signature, default, message and edge case so that two engineers would implement the same observable behaviour.
- Testable with pytest in-process (click.testing.CliRunner, direct calls), with at least eight distinct observable behaviours.
- Spread the candidates over different areas ("axis"), and make them behaviourally unrelated to each other. Use these axes: parameter-type, option-rules, group-behavior, help-rendering, prompting, shell-completion, defaults-config, context-lifecycle, output-utils, testing-utils. Use every axis at least once if you can think of a sound candidate for it.
- Distinct from each other: no two candidates may share the same core mechanic, even if worded differently.

Invent the feature names yourself; give each one distinctive new public identifiers (class, function, keyword argument, command-line flag or message text) in `check_terms`. These terms are searched for in the base commit and upstream main to prove the feature is new, so they must be exact spellings that do not occur there today. Use 2-4 terms per candidate, each at least 6 characters long, avoid ordinary English words.

Output a single JSON array, no prose. Each element:
{
  "id": "kebab-case-id",
  "title": "short title",
  "axis": "one of the axes above",
  "kind": "feature" | "behavior_change",
  "summary": "2-3 sentences describing what a user gains",
  "interface": "the public names, signatures and command-line surface, precisely",
  "behaviors": ["8-12 concrete, observable behaviours / rules / edge cases"],
  "affected_files": ["paths from the outline that the change would modify"],
  "check_terms": ["NewIdentifier", "..."],
  "difficulty": "easy" | "medium" | "hard"
}

Repository outline:

@@MAP@@
