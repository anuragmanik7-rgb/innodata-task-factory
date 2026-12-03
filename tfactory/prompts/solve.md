Implement the feature in the contract below as a change to @@PROJECT@@, in the style of the existing code. The reference tests are given; your change must make all of them pass without breaking any existing test.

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
- Edit only the files listed under "files you may edit", or create new files under @@EDITABLE_DIRS@@. Never edit anything under tests/.
- Match the conventions of the surrounding code: type annotations, docstring format, and how new public API is marked as added (the next release is @@NEXT_VERSION@@; for example a `versionadded` note if the code base uses them).
- Export new public names from @@PACKAGE_INIT@@ (and `__all__` if one exists there) when the contract says they are public.
- Add a documentation paragraph on the matching docs page and an entry for the next release (@@NEXT_VERSION@@, unreleased) at the top of @@CHANGELOG@@, in the format the file already uses. Its first release heading is currently "@@CHANGELOG_HEAD@@": use that line as the single OLD anchor and put the new section followed by that heading in NEW.
- Do not implement anything the contract lists as a non-goal. Do not change unrelated behaviour.
- Existing tests may constrain how code is written (for example a test that limits which modules are imported when the package is imported); respect such constraints.
- Write the change the way a maintainer would for a real pull request. Never special-case, work around or game existing tests (no overridden equality, hidden keys, environment checks or similar tricks). If an existing test cannot pass with a faithful implementation of the contract, report it with a TEST-DISPUTE line instead.
- The implementation must be correct for every case in the contract, not only the ones the tests cover.

@@FEEDBACK@@

Contract:

@@CONTRACT@@

Reference tests (read-only):

@@TESTS@@

Files you may edit (full text at the base commit):

@@FILES@@
