Implement the feature in the contract below as a change to the repository, in the style of the existing code. The reference tests are given; your change must make all of them pass without breaking any existing test.

You edit files through exact text replacement. Output format (exactly; no markdown fences):

=== EDIT: path/of/existing/file ===
<<<<<<< OLD
exact existing text, copied verbatim, including indentation (must occur exactly once in the file)
=======
replacement text
>>>>>>> NEW
=== END ===

You may put several OLD/NEW blocks inside one EDIT section; they are applied in order. To create a brand-new file:

=== FILE: path/of/new/file ===
full file content
=== END ===

Rules:
- Keep each OLD block as short as is still unambiguous, but copy it character for character from the file text provided.
- Edit only the files listed under "files you may edit", or create new files under src/ or docs/. Never edit anything under tests/.
- Match click's conventions: type annotations, docstrings with `.. versionadded:: 8.6.0` on new public API, `from __future__ import annotations`.
- Export new public names from src/click/__init__.py (and `__all__` if one exists there) when the contract says they are public.
- Add a documentation paragraph on the matching docs page and a bullet at the top of CHANGES.md. CHANGES.md currently starts with a "## Version 8.5.1" heading; add above it a new section exactly like:
  "## Version 8.6.0\n\nUnreleased\n\n- <one or two sentences describing the feature>.\n\n"  (use a single OLD anchor on the first line "## Version 8.5.1" and put the new section text followed by that heading in NEW, unless the file already starts with an "Unreleased" section).
- Do not implement anything the contract lists as a non-goal. Do not change unrelated behaviour.
- Write the change the way a maintainer would for a real pull request. Never special-case, work around or game existing tests (no overridden equality, hidden keys, environment checks or similar tricks). If an existing test cannot pass with a faithful implementation of the contract, report it with a TEST-DISPUTE line instead.
- The implementation must be correct for every case in the contract, not only the ones the tests cover.

@@FEEDBACK@@

Contract:

@@CONTRACT@@

Reference tests (read-only):

@@TESTS@@

Files you may edit (full text at the base commit):

@@FILES@@
