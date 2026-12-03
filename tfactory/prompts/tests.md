Write the pytest test file that verifies the feature described in the contract below. You see only the contract and the existing tests' style, not any implementation, so every assertion must follow from the contract text. Do not assert anything the contract leaves open.

Requirements:
- One new file at the path @@TEST_PATH@@ . Standard imports only (`import click`, `import pytest`, `from click.testing import CliRunner`, etc.). Refer to new names through attribute access inside the test functions (for example `click.ByteSize()` inside a test body), never in a top-level `from click import NewName`, so that the module still collects when the feature is missing and each test fails on its own.
- 14-30 test functions (parametrize where natural, using plain literal values so ids are simple). Cover every behaviour and every edge case in the contract, including the exact messages it quotes, exit codes, and the interaction rules.
- Include a few tests that exercise existing behaviour the contract says must stay unchanged, so a lazy implementation cannot pass.
- Deterministic and offline: no network, no sleeping, no real terminal, no dependence on the current working directory, environment or home directory beyond what you set via `monkeypatch`, `tmp_path` or CliRunner(env=...). pytest runs with warnings as errors, so nothing may trigger a warning.
- Every test about the new feature must fail on the unmodified code base (the feature does not exist there) and pass on a correct implementation. Only the few guard tests for unchanged behaviour pass both before and after.
- Never assert on a private attribute or on the implementation's internal structure.
- Pin only what the contract states as user-visible behaviour. Do not assert the exact wording of a message unless the contract quotes it, do not assert that some word is absent, do not pin regular-expression details, whitespace or formatting the contract does not specify, and do not restate a rule with a long list of extra input cases.
- Exercise every item the contract enumerates (each unit, option, mode, default, error case and interaction) with at least one test, so that deleting or changing any branch of a correct implementation makes some test fail.
- Every assertion must be able to fail: never write tautologies such as `assert x is None or x is not None`, `assert True` or `assert x == x`.

@@FEEDBACK@@

Output format (exactly):
=== FILE: @@TEST_PATH@@ ===
<python source, no markdown fences>
=== END ===

Here is an existing test module in the repository, for style only:

@@STYLE_EXAMPLE@@

Contract:

@@CONTRACT@@
