Outcome: done

# Report: Verify compares a candidate's statement with what it may touch (D-121)

Worker W-432. Branch `hq/p2-s4-verify-statement`, from `origin/main` at `edd890e`.

## What I built

- `src/sds/verify/statement.py`: `check_statement(approved, candidate)`, which returns a `Result` or `NoStatement.EMPTY`.
  - It takes the approved `WhatItMayTouch` and the `Candidate` as arguments. It reads no record, takes no `Made`, and imports
    nothing from `sds.orchestrator` or `sds.record`. An argument of the wrong type raises `ValueError`, as
    `check_touched_files` does.
  - It asks `approved.covers(kind, item)` about each statement item and counts the items not covered. Any item not covered
    makes the result failed. The comparison runs through `run_check`, so the code never says passed, and an exception is
    couldn't check.
  - It has no `except` and no couldn't-check branch (choice 4). An approved setting or database that the statement doesn't name
    isn't a failure (choice 5).
  - Its reasons give counts only. Examined is `"<n> statement items, against <m> approved settings and databases"`; a failure's
    reason is `"statement items that aren't on what it may touch: <k>"`. No item text appears in any field.
  - `NoStatement` is an enum with one member, `EMPTY`, whose `__bool__` raises `TypeError`. It's declared in this file, after
    `NoKindCheck`; `kind_check.py` isn't imported or changed.
- `src/sds/verify/__init__.py`: the docstring's "Takes in" and "Gives out" name this check and its not-a-result outcome.
- `tests/verify/test_statement.py`: 16 tests. `tests/verify/conftest.py` is unchanged; the new file holds its own made-up values.

### How the caller tells an empty statement apart

`check_statement` returns `NoStatement.EMPTY` exactly when `candidate.statement` is empty: a candidate that holds a commit only.
The caller compares `outcome is NoStatement.EMPTY`. It isn't a `Result`, it has no `answer`, and `bool(outcome)` raises
`TypeError`, so it can't be read as passed or failed by accident. Any other outcome is a `Result`, whose `answer` the caller
compares with `is`.

## Tests and checks run

- New tests, written before the code: they failed at collection with `ModuleNotFoundError: No module named
  'sds.verify.statement'`, then passed once the module existed. `tests/verify/`: 79 passed.
- The tests cover the following:
  - All items on the list pass, with the count examined. One item off the list fails with a count of 1. Three off the list fail
    with a count of 3. An approved item the statement doesn't name doesn't fail. A statement on a candidate with a commit is
    compared as well.
  - A setting isn't covered by an approved database of the same text, and the reverse. Approved file paths aren't counted in
    the examined text.
  - An empty statement gives `NoStatement.EMPTY`, which isn't a `Result` or an `Answer`, has no `answer`, and raises on `bool`.
  - Choice 4's pin walks every `ItemKind` member. For each kind a `Candidate` accepts in its statement, `covers` answers an item
    on the list (`True`) and one off it (`False`) without raising, and `check_statement` gives passed and failed. For a kind the
    candidate refuses, the test asserts that the refusal is the "names a file" one, so a kind refused for any other reason can't
    drop out of the pin. It also asserts that at least one kind is accepted.
  - No result field (check name, reason, examined, notes, `str(result)`) contains the made-up items `zz-on-list-marker-q5` or
    `zz-off-list-marker-q6`.
  - Caller's mistakes: the list's tuple of items instead of a `WhatItMayTouch`, `None`, a bare statement tuple, and a dict each
    raise `ValueError`, and the message doesn't repeat an item.
- Mutations, each on the committed code, with `src/` restored from a copy in a new `mktemp -d` directory afterwards, and
  `git diff --stat` showing no change to `src/`:
  1. An off-list item reads as passed (`if not approved.covers(...)` changed to `if False`): 5 tests failed:
     `test_one_item_off_the_list_fails_with_the_count`, `test_every_item_off_the_list_is_counted`,
     `test_a_setting_isnt_covered_by_a_database_of_the_same_name`, `test_a_database_isnt_covered_by_a_setting_of_the_same_name`,
     and `test_covers_answers_every_kind_a_statement_takes_without_raising`.
  2. An empty statement reads as passed (`return NoStatement.EMPTY` changed to `return Result(CHECK, Answer.PASSED)`): 1 test
     failed: `test_an_empty_statement_names_no_act_and_isnt_a_result`.
  - My first run of these two mutations, before formatting, kept its backup directly in `/tmp`
    (`/tmp/w432-statement.py.bak`, removed afterwards). The handoff allows only a new `/tmp` directory. The run on the committed
    code used a new directory.
- `make check`, locally, with `SDS_TEST_DATABASE` naming my own database, `sds_test_hq_w_432`, which I created, on `ce4d70f`:
  `lint`, `format`, `types` passed (402 Python files); `tests: passed (5640 tests collected, 5640 passed)`; `recorded failures: 0
  failed`; `areas: passed (403 files of code)`; `words: passed (411 files)`; `secrets` and `secret files` passed; `all checks:
  passed`. 5,640 is 5,624 at `edd890e` plus the 16 new tests. A run without `SDS_TEST_DATABASE` gives `tests: couldn't check`.
- `code-standards risk --repo .`: `normal`, so I didn't run `vendor-review`.
- `/code-review` on `origin/main...HEAD`: no findings.
- The final `make check` after merging `origin/main`, and the CI lines, are in the section "Final checks" at the end.

## Files changed

- `src/sds/verify/statement.py` (new)
- `src/sds/verify/__init__.py` (docstring only)
- `tests/verify/test_statement.py` (new)
- `docs/superpowers/reports/p2-s4-verify-statement-report.md` (this report)

## Self-review

- Small choices the model left open, made here:
  - The file name is `statement.py`, the function `check_statement`, the check name `"the candidate's statement names only what
    it may touch"`, and the outcome `NoStatement.EMPTY`.
  - The examined text counts approved settings and databases together, as every kind that isn't a file path. If `ItemKind`
    gains a kind, the wording names only these two; the count still covers it.
  - The no-item-text test is an ordinary test in `test_statement.py`, not a `test_rule_23.py`. That follows
    `test_touched_files.py` and `test_kind_check.py`, which test the same property of their checks the same way.
- A statement item given twice can't reach the check: `Candidate` refuses it. So the count examined is the statement's length.
- `covers` re-checks each item with `check_text`, which `Candidate` already ran. That isn't a branch here; it's the list's own
  guard.

## Concerns

- Rules 16, 27, and 34: this check takes the word of Make's `Candidate` for what the statement holds. An empty statement from Make
  means no comparison runs. That's HQ's choice 6, and whether Verify re-derives the statement is left out on purpose; I built
  nothing toward it.
- Two "doesn't apply" enums exist in Verify (`NoKindCheck`, `NoStatement`), as HQ accepted. One home for them is the follow-up
  for Verify's join.
- None of the handoff's stop points arose: no new word, entry kind, migration, `StepKind`, import cycle, or recorded failure; no
  file outside the handoff's list; no existing test changed; and `covers` can't raise for an item a `Candidate` accepts.

## Rules followed

- **5 (the flow runs one way):** the check only answers; it sends nothing back to Decide.
- **6 (every stage is accounted for):** an empty statement gives a named outcome, `NoStatement.EMPTY`, never silence and never
  passed. Joining Verify's record lines is left out.
- **21 (work never waits silently):** the check is a pure comparison in memory with no wait. Running it again gives the same
  answer and does no harm.
- **30 (everything from outside is checked):** both arguments are type-checked and refused with `ValueError`; the statement's
  items were checked by `Candidate`, and `covers` checks each again.
- **9 (a change that breaks the app never rolled out):** a statement naming a setting or a database off the approved list fails,
  so Verify can't pass an act nobody approved.
- **10 (two acceptances):** this is one of SDS's own checks at Verify. The acceptance record isn't touched.
- **16 (SDS checks a step done by hand):** not applicable to a comparison; the question of re-deriving the statement is left out,
  as stated under Concerns.
- **27 (Release puts live the exact candidate):** fingerprint matching is left out. The check reads the same `Candidate` object
  the fingerprint is taken of.
- **34 (Make can't change what Verify checks):** the comparison's logic and the approved list come from Propose and Verify, not
  Make. Make's candidate supplies only the items compared. An empty statement makes no comparison run, which is HQ's choice 6
  and is stated under Concerns.
- **11 (the record names who acted):** the check writes nothing to the record; joining is left out.
- **28 (SDS only adds to the record):** the check writes nothing to the record.
- **23 (a secret never appears in a log or the record):** no item text appears in the check name, reason, examined text, notes,
  or `str(result)`, and the refusal messages repeat nothing given. A test pins it with made-up items.
- **35 (the Warden's stop outranks everything):** the check acts on nothing; the stop isn't touched.

## Build qualities

1. **One home for each fact:** whether an item is on the list is answered only by `WhatItMayTouch.covers`. `NoStatement` is the
   duplication HQ accepted.
2. **Couldn't check is never fine:** the answer comes from `run_check`. An exception there is couldn't check. An empty statement
   is a named outcome, not passed.
3. **One part, one job:** one function and one helper, about 50 lines in all.
4. **A stated contract, checked:** the docstrings state the arguments and outcomes, and the tests check every outcome and every
   refusal.
5. **Tests prove behavior, and they run:** 16 tests, two mutations each caught, and `make check` passed with them collected.
6. **Nothing dead stays:** no `except` and no couldn't-check branch, per choice 4. The pin shows that branch can't be reached.
7. **A document says what the code does:** the module docstring and `__init__.py` docstring describe this check as built.
8. **A standard that matters is checked by a machine:** no new standard; `make check` covers lint, format, types, areas, and
   words.

## Standards followed

- **Code Brain 4 (never swallow an exception):** no `except` added; an exception inside the comparison reaches `run_check`,
  which answers couldn't check.
- **Code Brain 5 (never log secrets):** no item text in any reason or message, and there's no logging.
- **Code Brain 3 (structured JSON logs):** not applicable; this piece adds no logging.
- **Road `linting-formatting`:** Ruff lint and format pass; no suppression comment added.
- **Road `ci-gate`:** `make check` ends `all checks: passed` locally; the CI lines are in the section "Final checks".
- **Road `testing-strategy`:** tests written before the code, failing first; each outcome has a mutation that a test catches.

## Final checks

- `git merge origin/main` before the final push: `origin/main` was still `edd890e`, so nothing merged.
- Final `make check` locally on `ec9b3d1` (the report committed), with `sds_test_hq_w_432`: `tests: passed (5640 tests
  collected, 5640 passed)`, `recorded failures: 0 failed`, `areas: passed (403 files of code)`, `words: passed (411 files)`,
  `all checks: passed`.
- CI on PR #70 (https://github.com/AlobarQuest/sds/pull/70), run 47416541553 on `ec9b3d1`: `make check` passed. From the CI
  log: `tests: passed (5640 tests collected, 5640 passed)`, `recorded failures: 0 failed`, `areas: passed (403 files of code)`,
  `words: passed (411 files)`, `all checks: passed`.
- This section was added in a follow-up commit after CI; it changes only this report.
