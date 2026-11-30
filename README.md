# sds

SDS: everything an instance runs. The Python code is `sds`, with one area for each of the model's
seven stages, its modules, and its six foundations. The landlord and Change Manager have their own
repositories.

The model is the `MODEL-FOR-AGENTS.md` file in the sds-hq repository (`plan/MODEL-FOR-AGENTS.md`).
It's the authority on what each area is for, and on every rule and word used here.

## Layout

- `src/sds/<area>/` holds an area's code. The docstring in its `__init__.py` is the area's
  statement: its name, what it takes in, and what it gives out.
- `tests/<area>/` holds the area's tests, and is part of the area.
- `src/sds/checks/areas.py` is the one home for the list of areas.

## Commands

You need uv and Python 3.12 or later.

| Command | What it does |
|---|---|
| `uv sync --frozen` | Creates `.venv` with the tools that `uv.lock` pins |
| `make check` | Runs lint, format, types, tests, areas, and words, and prints one answer for each |
| `make fix` | Applies Ruff's fixes and formatting |

## What `make check` answers

Each check answers passed, failed, or couldn't check. The last line is the combined answer: any
failed gives failed; otherwise any couldn't check gives couldn't check.

The command that `make check` runs exits 0 for passed, 1 for failed, and 3 for couldn't check. Make
doesn't pass that code on: `make` exits 0 only when every answer is passed, and prints the code on
its own `Error` line otherwise.

A test that's skipped, filtered out, or marked as an expected failure isn't a pass. The tests take
a few minutes, because `tests/checks/test_make_check.py` runs the real `make check` in copies of
this tree. Each copy leaves out that one file.

The words check examines each file's text, whatever its kind, and each file and directory name. It
fails on a word in the model's "Don't use these words" table: the whole word, in any case, with its
plural, and as a part of an identifier. A file that isn't UTF-8 text gives couldn't check.
A word that the table lists in one sense fails in every sense. Other forms, such as a verb's "-ed"
and "-ing" forms, aren't examined.

- `src/sds/checks/word_list.json` is a generated copy of that table. To write it again, run
  `.venv/bin/python -m sds.checks.word_list_generator <path to MODEL-FOR-AGENTS.md>` from the root
  of this repository. The model has to match its latest commit.
- `src/sds/checks/word_exceptions.toml` is the one list of exceptions. An entry is an
  `[[exception]]` with a `file`, the exact `phrase`, and the `reason` a tool requires it. Write
  each value in double quotes, on its key's line. An entry that excuses nothing fails.
- `src/sds/checks/words_check.py` says what is left out, and why.

For a pull request, and for each push to `main`, the `make check` job runs the same command.
