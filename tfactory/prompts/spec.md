Turn this candidate into a precise, complete interface contract. The contract is the single source of truth from which three independent people will work: someone writing the tests, someone writing the reference implementation, and someone writing the task description an AI coding agent will see. If the contract leaves anything open, those people will make different choices and the task becomes unfair, so settle every detail now.

The contract (markdown) must state:
1. Every new public name (module path, class, function, keyword argument, decorator, command-line flag, attribute) with its exact signature, parameter names, defaults and return type.
2. The exact observable behaviour for normal use, with concrete input/output examples.
3. Exact text of every error or usage message the tests may assert on (quote them), and the exception type and exit code.
4. Edge cases and their outcome: empty input, repeated use, ordering, case sensitivity, interaction with existing click features (envvars, defaults, `required`, `multiple`, help output, shell completion, `to_info_dict`) wherever the feature touches them.
5. What the feature deliberately does NOT do (non-goals), so nobody over-builds.
6. Which existing behaviour must stay unchanged (backwards compatibility). The repository's existing tests are kept as they are and must keep passing, so the feature must not change what any existing public function, `to_info_dict()`, help text, repr or error message returns for code that does not use the new feature; if the feature needs new data in such an output, state that the new key or text appears only when the feature is in use.

Describe required behaviour, not implementation. Do not prescribe helper structure, regular expressions, import placement, data layout or which library function computes a result; where an observable difference depends on it, state the observable requirement instead (for example "computed exactly, without floating-point error, and truncated toward zero" rather than naming a function). The repository's existing tests are kept and include import-time checks, so never require a new module-level import of a standard-library module.

Keep the feature small enough to implement in roughly 40-250 changed lines of library code. Do not change the idea of the candidate; make it precise. Do not choose names that already exist in the source files below. If the candidate as proposed is ambiguous or unsound, resolve it in the simplest consistent way.

Output a single JSON object, no prose:
{
  "contract": "markdown text of the contract",
  "files_to_change": ["paths of existing files the reference implementation will edit (include src/click/__init__.py if a new public name is exported, the matching docs page, and CHANGES.md)"],
  "new_public_names": ["every new public identifier"]
}

Candidate:

@@CANDIDATE@@

Source files the change will touch (full text at the base commit):

@@FILES@@
