# sds

This repository is everything an SDS instance runs. Read the model before you change anything:
`~/Projects/sds-hq/plan/MODEL-FOR-AGENTS.md`, in the sds-hq repository. Its rules and words outrank
the code here. Pending work is in `PROJECT.md`.

## Commands

- `uv sync --frozen` creates `.venv`.
- `SDS_TEST_DATABASE` must hold the address of a PostgreSQL 16 test database, or the tests check
  answers couldn't check. `README.md` says how to make one.
- `make check` runs every check, and must end with `all checks: passed`. `README.md` describes its
  answers and exit codes.
- `make fix` applies Ruff's fixes and formatting.

## How this repository works

- Every file of code sits in `src/sds/<area>/` or `tests/<area>/`, apart from an image's Dockerfile in
  `images/<name>/` and a deploy kit's files in `deploy/<kit>/`, whose tests sit in an area's tests. The
  areas check refuses anything else. Put a `conftest.py` in an area's test directory, not at the root
  of `tests/`.
- Every Python file under `tests/` holds tests, except `conftest.py` and `__init__.py`. A file that
  pytest collects nothing from gives couldn't check.
- `pyproject.toml` names `sds` and `tests` as first-party for Ruff's import order. Without that, Ruff
  files a module that doesn't exist yet as third-party, so a test written before its code gets an
  order that `make check` fails once the code exists (I001).
- CI runs the tests in parts, each in its own job, and the last job, `make check`, gives the answer.
  `src/sds/checks/parts.py` cuts the parts by measured time; a new test needs no entry. `README.md`
  says how to balance them again.
- A check returns a `Found` to `sds.checks.run_check.run_check`, which works out the answer. A check
  doesn't build its own result.
- The words check fails on a word the model lists as one not to use. Reword first. Add an exception
  to `src/sds/checks/word_exceptions.toml` only where a tool requires the word: an `[[exception]]`
  for a phrase in one file, or an `[[assigned_name]]` for a variable that a tool reads from every
  file in a folder, such as a migration's two Alembic variables. Never edit
  `src/sds/checks/word_list.json` by hand; `README.md` gives the command that writes it.
- A test can't hold a listed word either. Use a made-up list, or look the word up in the list.
- The exception text check fails on code that reads meaning out of an exception's text, by
  comparing it, matching its start or end, or running a pattern over it. Give the exception a typed
  field and match on that, as `SecretInEntryError.kinds` does. A line that can't is excused only by a
  `# text-branch: <reason>; expires <date>; approved by Devon <date>` comment on it or alone above
  it, expiring at most 90 days after Devon approved it; an expired one fails `make check`.
  `tests/checks/test_exception_text_check.py` holds the rule.
- A rule's test is named
  `tests/<area>/<any sub-directories>/test_rule_<n>.py::test_rule_<n>_<what it proves>`, where the
  area is the first directory under `tests/`, and there may be no sub-directories. One that
  can't pass yet goes on `src/sds/checks/recorded_failures.toml`, with the finding or the Phase 2
  step that fixes it; never skip it or mark it. Add an entry only for a test that needs a later area
  or a later step, and take it off in the change that makes it pass. `README.md` says how a listed
  test is judged.
- The last release has to read what this code adds to the record (rule 29). A new kind of entry or a
  new field is read one release before it's written, and a release adds one migration at most.
  `src/sds/record/last_release.py` holds it, and `docs/operations/release-of-sds.md` says how a
  release is made and undone.
- A pass never reads a finished work again (`src/sds/record/works_in_memory.py`). So code that looks
  over every work, in a lane, a station, or a step, asks `WorkList.gists` for a `Gist`: what it needs
  of one work, worked out from that work's entries alone, never from the time or a setting. Add a new
  one to `GISTS` in `src/sds/instance/outside.py`; a test compares the two.
- Every rule and house rule has a test, or an entry on `src/sds/checks/rules_without_tests.toml`
  that says what brings it. `README.md` says when an entry comes off.
- Nothing turns lint, format, or types off: no suppression comment, and no configuration file for
  Ruff or Pyright but the root `pyproject.toml`. The suppressions check fails on either.
- Compare a result's `answer` with `is`. Reading a result as true or false raises an error.
- The `Makefile` and the workflow are owned here. Don't replace them with code-standards' templates,
  which have steps that skip.
- Coding standards are in `~/Developer/code-standards/STANDARDS.md`.
