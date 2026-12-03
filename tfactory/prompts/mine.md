Below is an outline of @@PROJECT@@ at the chosen commit. Propose @@COUNT@@ candidate features that could each become one task for an AI coding agent.

First divide the library into 8-10 feature areas of your own choosing, named after what users do with the library (for example "parameter types" or "output formatting" for a command-line toolkit). Give each area a short kebab-case name. Then propose the candidates, each in one of your areas.

Requirements for every candidate:
- A genuinely new capability or deliberate behaviour change that this version does not have, not even under another name. Check the outline and the changelog head; for each candidate name the closest thing the library already has and say in one sentence why the candidate is different from it.
- Realistic: something users of the library plausibly ask for in an issue, and a maintainer could accept as a pull request.
- Fully specifiable in prose: you can state every public name, signature, default, message and edge case so that two engineers would implement the same observable behaviour, without saying where in the code it goes.
- Testable with pytest in-process (direct calls, the library's own testing helpers), with at least eight distinct observable behaviours.
- Distinct from each other: no two candidates may share the same core mechanic (the same kind of change applied to a different object counts as the same mechanic, for example "parse a value with units" for sizes and for durations).
- Vary the kind of change. Use each of these change kinds at least once where a sound candidate exists, and no kind more than three times: new-type (a new value or parameter type), new-function (a new public utility function), new-decorator, new-class (a new public class or object with methods), new-keyword (a new keyword argument on an existing callable), behaviour-change (an opt-in change to how existing behaviour works), rendering (how something is formatted or displayed), parsing-rule (how input is parsed or validated), testing-support (helpers for testing applications built with the library), integration (environment variables, configuration sources, interoperation).
- Vary the size. Roughly a quarter "easy" (40-120 changed lines, 1-2 source files), half "medium" (100-250 lines), and a quarter "hard" (200-450 lines touching at least two source modules, with several interacting rules), plus a re-export, docs and changelog entry where natural.
- Vary the place. Spread the candidates over different source modules and different existing classes or functions; at most a third of the candidates may extend the same class.

Invent the feature names yourself; give each one distinctive new public identifiers (class, function, keyword argument, command-line flag or message text) in `check_terms`. These terms are searched for in the base commit and upstream main to prove the feature is new, so they must be exact spellings that do not occur there today. Use 2-4 terms per candidate, each at least 6 characters long, avoid ordinary English words.

Output a single JSON object, no prose:
{
  "areas": ["kebab-case-area", "..."],
  "candidates": [
    {
      "id": "kebab-case-id",
      "title": "short title",
      "axis": "one of your areas",
      "kind": "feature" | "behavior_change",
      "change_kind": "one of the change kinds above",
      "mechanic": "one sentence naming the core mechanic in general terms, without the feature's names",
      "extension_point": "the one existing class or function the feature mainly extends, as module.Name (for example pkg.core.Command), or 'new' for a stand-alone addition",
      "closest_existing": "the closest existing feature of the library and why this candidate differs",
      "summary": "2-3 sentences describing what a user gains",
      "interface": "the public names, signatures and command-line surface, precisely",
      "behaviors": ["8-12 concrete, observable behaviours / rules / edge cases"],
      "affected_files": ["paths from the outline that the change would modify"],
      "check_terms": ["NewIdentifier", "..."],
      "difficulty": "easy" | "medium" | "hard"
    }
  ]
}

Repository outline:

@@MAP@@
