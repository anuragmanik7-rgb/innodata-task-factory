# Ecosystem prior art for the task features (written by hand in round 6)

The organizer guide asks that a task's feature "must not exist upstream". The pipeline checks that against click
itself: the new names are searched in the base commit, on upstream `main` and in later commits (`docs/TECHNICAL.md`,
section 2, mine stage), and a model call compares the behaviour with click's docs, changelog and source (section 6,
gate step 2). It does **not** look at
third-party packages. This note fills that gap by hand, after the fact: for each feature area it says plainly whether a
third-party package already offers the behaviour, and what click's maintainers have said about having it in click.
It was not used to select the tasks, and it changes no task.

How it was checked: every statement below comes from a page fetched on 2026-12-06 (PyPI project pages, the packages'
documentation, click's stable documentation and the `pallets/click` issue tracker), and a second, independent
read-only pass re-opened the pages the same day and corrected four wordings. Where a page was not fetched, the
entry says "not checked". Issue threads were read through a page summarizer, so closing comments are paraphrased, not
quoted. Package versions are the latest shown on PyPI that day.

## Summary

| Task (r6 set unless noted) | In upstream click? | In a third-party package? | Upstream position found |
|---|---|---|---|
| `mutually-exclusive-group` | no | **yes**: cloup, click-option-group | issue 257 closed in 2015 without the feature |
| `path-extensions` | no | none found | issue 1063 closed in 2018 without the feature |
| `runner-assert-helpers` | no | no result methods found; click-extra has a related pytest fixture | none found |
| `config-file-source` | no (only the `default_map` hook) | **yes**: click-extra; click-config-file (other formats) | issues 386 and 971 closed without the feature |
| `usage-error-hints` | no | partly: lib-cli-exit-tools maps exceptions to exit codes through a wrapper function | none found |
| `help-sections` (r5 set; replaced in r6) | no | **yes**: cloup, click-option-group, rich-click, click-extra | issue 373 still open |

So two of the five current tasks (`mutually-exclusive-group`, `config-file-source`) rebuild, inside click, something
that mature third-party packages already provide; one (`usage-error-hints`) has a partial equivalent with a different
shape; for two (`path-extensions`, `runner-assert-helpers`) no packaged equivalent was found. "Not found" means not found
in the pages listed here, not proof of absence. In every case the feature is absent from click itself at the base
commit and on upstream `main` as fetched for the run, which is what the guide's rule and the pipeline's check are about.

## Per feature

### Mutually exclusive options (`mutually-exclusive-group`)

* **cloup 4.0.0** ("enriches Click with several features", https://pypi.org/project/cloup/): constraints such as
  `mutually_exclusive`, `require_one`, `RequireAtLeast`, `all_or_none`, applied with `@constraint` or on an option group
  (https://cloup.readthedocs.io/en/stable/pages/constraints.html).
* **click-option-group 0.5.10** (a "Click-extension package that adds option groups missing in Click",
  https://pypi.org/project/click-option-group/): `MutuallyExclusiveOptionGroup` and
  `RequiredMutuallyExclusiveOptionGroup` (https://click-option-group.readthedocs.io/en/latest/tutorial.html).
* **Upstream:** https://github.com/pallets/click/issues/257 asked for this in click and was closed in July 2015; the
  closing comment says there is no likely API for it and that it can be checked by hand in callbacks.
* **What that means for the task:** the behaviour is well known in the ecosystem and an agent may have seen cloup's or
  click-option-group's code. The task's API (a command decorator with named parameters, "supplied" meaning a
  command-line source) is the pipeline's own and matches neither package, and the hidden tests check that API. It is
  new to click, not new to the world.

### Options under custom headings in `--help` (`help-sections`, r5 only)

* **cloup:** `@option_group` renders each group as its own titled help section
  (https://cloup.readthedocs.io/en/stable/pages/option-groups.html). **click-option-group:** `OptionGroup`,
  `optgroup.group()`. **rich-click 1.9.9:** groups commands and options into named panels
  (https://pypi.org/project/rich-click/). **click-extra 10.5.0** describes itself as a drop-in replacement
  for click and cloup and builds on cloup's option groups (https://pypi.org/project/click-extra/).
* **Upstream:** https://github.com/pallets/click/issues/373 is still open (label "help output"); contributors in the
  thread are split between adding it to click and leaving it to an extension, and the thread points to the packages
  above.
* This was the task with the most ecosystem prior art. It was replaced in round 6 (`docs/MANUAL_FIXES.md`).

### A `Path` type restricted to file extensions (`path-extensions`)

* **click:** `click.Path` has no suffix or extension argument (https://click.palletsprojects.com/en/stable/api/).
* **cloup:** its `path`, `dir_path` and `file_path` helpers expose the `click.Path` options only
  (https://cloup.readthedocs.io/en/stable/autoapi/cloup/types/index.html). **click-params 0.5.0:** its PyPI
  description names no path or extension type. click-pathlib and click-extra: not checked for this.
* **Upstream:** https://github.com/pallets/click/issues/1063 ("Add option to restrict Files/Paths to specific
  filetypes") was closed in July 2018; the closing comment says file extensions carry no meaning and a custom type can
  do it. So the maintainers have declined exactly this feature once. The task is realistic as a request users make, and
  less realistic as a change click would merge; we state that instead of hiding it.

### Assertion helpers on the test result (`runner-assert-helpers`)

* **click:** `click.testing.Result` has the attributes `runner`, `stdout_bytes`, `stderr_bytes`, `output_bytes`,
  `return_value`, `exit_code`, `exception`, `exc_info` and the properties `output`, `stdout`, `stderr`; no assertion
  methods (https://click.palletsprojects.com/en/stable/api/).
* **typer** (0.29.3; it has vendored click since 0.26.0): `typer.testing` offers a `CliRunner`; its testing guide uses
  plain `assert result.exit_code == 0` (https://typer.tiangolo.com/tutorial/testing/). **pytest-click 2.0.0:** two
  runner fixtures, no result helpers. **click-extra:** its own runner and result plus pytest fixtures, one of which
  (`assert_output_regex`) wraps an output comparison in an assertion (https://kdeldycke.github.io/click-extra/testing.html);
  no `assert_success`-style methods on the result. cloup: not checked.
* **Upstream:** no issue or statement found.

### Defaults from a TOML file into `default_map` (`config-file-source`)

* **click:** documents the hook only: `Context.default_map` lets defaults be loaded from a configuration file, without
  a parser or a format (https://click.palletsprojects.com/en/stable/commands/).
* **click-extra 10.5.0** ("Drop-in replacement for Click"): a configuration-file option whose values are loaded into
  click's `default_map`; TOML, YAML, JSON, XML and other formats, with `pyproject.toml` discovery
  (https://kdeldycke.github.io/click-extra/config.html). **click-config-file 0.6.0** (last release 2020): one
  decorator, ConfigObj format by default, other formats through a custom provider
  (https://pypi.org/pypi/click-config-file/json). typed-settings: not checked.
* **Upstream:** https://github.com/pallets/click/issues/386 was closed in September 2018 with the position that click
  should not handle configuration formats and that this is better left to another library;
  https://github.com/pallets/click/issues/971 was closed in 2019 with the existing workarounds called sufficient.
* **What that means for the task:** the behaviour exists in click-extra in a richer form, and a click maintainer
  declined config-format handling in core "at this time" in issue 386 (issue 971 was closed without the feature, which
  is not the same as a maintainer decision). The task's function (`click.load_default_map(paths, section=None)`, first
  existing file, dotted section, hyphen-to-underscore keys) is a much smaller helper than either package. Realistic as a
  user request; a real pull request would also have to answer the maintainers' objection.
* **Python version:** click 8.5.1 declares `requires-python = ">=3.10"` (`pyproject.toml` at the base commit), and
  click has no dependencies. The reference solution imports the standard library's `tomllib`, which exists from
  Python 3.11, inside the function. On Python 3.10 a call would fail with `ImportError`; importing click would still
  work. The task image uses Python 3.12, so the tests do not see this. A real pull request to click 8.5.x would need a
  3.10 answer (a fallback, or a clear error). The upstream `main` branch already declares `>=3.11`
  (https://raw.githubusercontent.com/pallets/click/main/pyproject.toml).

### Mapping ordinary exceptions to exit codes and clean error messages (`usage-error-hints`, new in r6)

* **click:** in standalone mode `ClickException` (and subclasses) is shown and turned into
  `ClickException.exit_code`; `Abort`, `Exit`, `EOFError` and `KeyboardInterrupt` and an EPIPE `OSError` have their own
  fixed handling; any other exception propagates as a traceback. `standalone_mode=False` turns most of that handling
  off. There is no registry for other exception types (https://click.palletsprojects.com/en/stable/exceptions/).
* **lib-cli-exit-tools 2.5.0:** maps exceptions to platform exit codes, through a `run_cli(cli, ...)` wrapper around
  the command and not through a mapping on the command (https://pypi.org/pypi/lib-cli-exit-tools/json).
  **typer:** its `pretty_exceptions_*` settings format tracebacks; no exit-code mapping
  (https://typer.tiangolo.com/tutorial/exceptions/). click-extra and cloup: not checked for this.
* **Upstream:** no issue or statement found.

## Candidates that were considered and not built

* Unique-prefix abbreviation of subcommand names (`group-command-prefix`, excluded by the operator in round 6):
  click's own documentation contains a hand-written `AliasedGroup` recipe that accepts a unique prefix
  (https://click.palletsprojects.com/en/stable/extending-click/). The recipe is user code, not a built-in feature, so
  the pipeline's check would not have to reject it, but an agent could copy most of the task from the docs in the
  checkout. cloup and click-aliases offer explicit aliases only.

## Limits of this note

* It is a manual check of the pages named above on one day, not a systematic search of PyPI or GitHub.
* It is not part of the pipeline. A generator that reads the ecosystem (for example PyPI packages that depend on the
  starter library) before admitting a candidate would be the automated version; it does not exist here.
* "Upstream position" quotes or paraphrases issue-closing comments from 2015 to 2019; maintainers' views may have
  changed since.
