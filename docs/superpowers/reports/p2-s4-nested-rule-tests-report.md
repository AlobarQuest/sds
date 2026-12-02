Outcome: done

# Report: the recorded-failures list names rule tests in nested areas

Worker W-388. Branch `hq/p2-s4-nested-rule-tests`, PR AlobarQuest/sds#32 (open, not merged). Base
`origin/main` at `3e386b2`. Code commit `b2ef2ff`.

## What I built

- `RULE_TEST` in `src/sds/checks/recorded_failures.py` takes
  `tests/<area>/<any sub-directories>/test_rule_<n>.py::test_rule_<n>_<what it proves>`. The area is
  still the first directory under `tests/`, and `is_a_rule_test` still checks the area against
  `AREAS`, checks that the file's number matches the test's, and checks that the rule is in `RULES`.
  The parameter-id suffix is unchanged. Each sub-directory must be a name of ASCII word characters
  (`\w+`). So `..`, `.`, an empty segment, and an absolute path are refused.
- The module docstring and the refusal message state the new shape. The docstring says there may be
  no sub-directories.
- Step 4: I made `_is_a_rule_test` public as `is_a_rule_test` and renamed every use. There were two:
  the reader itself and `tests/checks/test_recorded_failures.py`. A grep for `_is_a_rule_test` in
  `src` and `tests` returns nothing. The guard `misnamed` passes `is_a_rule_test` each test's full
  name under `tests/`, the same string an entry would hold. It also returns a finding when the walk
  finds no `test_rule_*.py` file at all, so an empty walk can't pass.

### Decision: what a sub-directory may be called

The handoff says "any sub-directories". I limited each one to ASCII `\w+`, the same limit the area
segment already had. That limit is what refuses `..`, `.`, empty segments, and absolute paths without
a separate check. It also refuses a directory such as `a-b`, and the guard reports a rule test placed
in one. No directory under `tests/` has such a name, and Python can't import a package with one. If
HQ wants such names allowed, the refusal of `..` and `.` needs its own check.

### Step 2: every place in `src/sds/checks/` that reads a listed test's path or area

- `recorded_failures.py`: `RULE_TEST` and `is_a_rule_test`. Changed.
- `pytest_check.py`: compares listed names with pytest's collected node IDs by exact string
  (`test in listed`, `test not in collected`) and never parses a listed name. `_left_out` and
  `_by_file` split collected IDs at `::` and walk `tests/` with `rglob`, so they already handle any
  depth. No change needed.
- `pytest_report.py`: records `item.nodeid` and `report.nodeid` as pytest gives them. No path
  parsing. No change needed.
- `area_check.py` (`_in_an_area`): accepts a file at any depth below `tests/<area>/`, with `<area>`
  as the first directory under `tests/`. That already agrees with the new shape. No change needed.
- `own_checks.py`, `tree.py`, and `static_checks.py`: I grepped `src/sds/checks/*.py` for `"tests"`,
  `tests/`, `parts`, `nodeid`, `test_rule`, and `.directory`. These files name `tests` only as a
  check's label or don't read a test path. No change needed.
- In `tests/checks/test_make_check.py`, which is in scope, `named_by_the_lists` and `is_cut` also read
  a listed test's path. `is_cut` keeps a directory that holds a named file at any depth and matches
  areas by `parts[:2]`, so it already handles a nested listed file. No change needed.

Nothing in `src/` disagrees with `RULE_TEST` about what a rule test's name is.

## Tests and checks run

Each new test was written and run red before the change to `RULE_TEST`:

- `test_recorded_failures.py`: two new accepted cases and the real-tree guard were red, along with
  `test_a_rule_test_named_on_the_shape_at_any_depth_is_not_found`. The red came from the reader, not
  from the import: I made the rename on its own first.
- `test_make_check.py::test_a_listed_rule_test_below_its_area_is_judged_as_one_at_its_top` was red,
  with `tests: couldn't check: ... tests/verify/deeper/test_rule_5.py::test_rule_5_bad isn't one
  rule's test`.

After the change, all of them pass.

The new and changed tests are the following:

- Accepted at two and three directories under `tests/`: `tests/verify/deeper/...` and
  `tests/modules/github/writes/...` (with a parametrized case's `[...]`). I read "two and three
  levels deep" as directories under `tests/`, matching the real `modules/github` and
  `modules/github/writes`.
- Refused: a first directory that isn't an area (`tests/nowhere/verify/...`, `tests/deeper/verify/...`),
  a number mismatch at depth (`deeper/test_rule_5.py::test_rule_6_a`), a rule out of range at depth
  (`deeper/still/test_rule_38.py`), `..` in two places, `.`, two absolute paths, three empty-segment
  paths, and a sub-directory with a hyphen. The case `tests/verify/deeper/test_rule_5.py::test_rule_5_a`
  moved from the refused list to the accepted list.
- Guard: a rule test in `verify/a-b/` is found, a rule test under a non-area directory nested in
  another is found, and a tree with no rule test file is found.
- `make check` through the real runner: a listed nested rule test that fails in its call is a recorded
  failure, and all checks pass, as for a top-level one.

Collected tests: 3,500 before (`pytest --collect-only` at `3e386b2`), 3,518 after. That's 19 cases
added and 1 removed, the moved case. `test_recorded_failures.py` went from 55 to 72, and
`test_make_check.py` went from 70 to 71. Rule 2's listed test is still the only recorded failure, and
`recorded_failures.toml` is unchanged.

Commands and results:

- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_388 make check`: `all checks: passed`, with
  3,518 tests collected and 3,517 passed. The one recorded failure is
  `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`. I
  created the database `sds_test_hq_w_388` for this run.
- `code-standards risk --repo .`: `normal`, so no vendor review.
- `/code-review` (medium) on `origin/main...HEAD`: no correctness findings. It found three stale
  documents (see Concerns). It also flagged that the guard now fails a tree with no rule test file,
  which is what the handoff asked for.
- CI on `b2ef2ff`: passed. See the CI section.

## CI

The `make check` job on `b2ef2ff` passed in 11m42s:
https://github.com/AlobarQuest/sds/actions/runs/46773367101. Its log shows `tests: passed (3518 tests
collected, 3517 passed`, `recorded failures: 1 failed`, and `all checks: passed`. This report's
commit adds no code; its own run is on the PR.

## Files changed

- `src/sds/checks/recorded_failures.py`
- `tests/checks/test_recorded_failures.py`
- `tests/checks/test_make_check.py`
- `docs/superpowers/reports/p2-s4-nested-rule-tests-report.md` (this report)

## Self-review

- The regex change is one optional group, `(?:\w+/)*`. Under `fullmatch` with `re.ASCII`, nothing
  outside word characters and `/` can enter the path part.
- The guard and the list now judge the same string, the full name. The guard was red on the real tree
  before the regex change, which proves it reads the full path and not only the area.
- The new `make check` proof reuses the existing helpers. `write_rule_test` gained a `file` parameter
  that defaults to the old path, so no other caller changed.

## Concerns

- Three documents outside my scope state only the top-level shape. They are still true for a
  top-level test, but incomplete, so build quality 7 isn't met for them. Proposed wording for each
  is `tests/<area>/<any sub-directories>/test_rule_<n>.py::test_rule_<n>_<what it proves>`, with
  "where the area is the first directory under `tests/`":
  - `README.md:81`
  - `CLAUDE.md`, the bullet "A rule's test is named ..."
  - `src/sds/checks/recorded_failures.toml:4`, the header comment
- The `\w+` limit on sub-directory names is a decision HQ may want to confirm (see the earlier
  section).

## Rules followed

- **5 (the flow runs one way):** doesn't apply. This change moves no work between stages.
- **6 (every stage is accounted for):** doesn't apply. No stage record is touched.
- **21 (work never waits silently):** doesn't apply to the checks foundation's reader. The change is
  safe to run twice: reading the list has no side effects.
- **30 (everything from outside is checked):** the list is input that a person writes. Every entry is
  still checked against the full shape. The widened shape refuses `..`, `.`, empty, and absolute paths,
  and tests prove each refusal.
- **9 (a change that breaks the app never rolled out):** the whole suite passes, and every earlier
  refusal case except the deliberately moved one still holds.
- **10 (two acceptances):** doesn't apply. This is SDS's own check code, with no client request.
- **16 (SDS checks a step done by hand):** doesn't apply. No step is done by hand.
- **27 (Release puts live what Verify checked):** doesn't apply. Nothing is released.
- **34 (Make can't change what Verify checks):** the change widens which tests may be listed, but
  only through the one list in `src/sds/checks/`. A listed test is still judged only by a clean
  failure in its call, and the existing proofs that nothing else excuses a failure still pass.
- **11 (the record names who acted):** doesn't apply. Nothing is written to the record.
- **28 (SDS only adds to the record):** doesn't apply. Nothing is written to the record.
- **23 (a secret goes from the store to the thing that uses it):** no secret is read or written. The
  test database address named no password.
- **35 (the Warden's stop outranks everything):** doesn't apply. No lane is touched.

Build qualities:

1. **One home:** the shape lives only in `RULE_TEST`. The guard calls `is_a_rule_test` and doesn't
   copy the pattern.
2. **Couldn't check isn't fine:** an entry the reader can't hold is still `CouldntCheckError`. An
   empty walk is now a finding, not a pass.
3. **One part, one job:** the change is a single regex group and a rename.
4. **Stated contract, checked:** the shape is stated in the docstring and the refusal message, and
   tests prove each accepted and refused case.
5. **Tests prove behavior and run:** each new test was red first, and one runs through the real
   `make check`.
6. **Nothing dead:** the guard's unused `area` variable is gone with the change to full names.
7. **Documents say what the code does:** met for the module's docstring and message. Not met for the
   three out-of-scope documents under Concerns.
8. **A standard that matters is checked by a machine:** the guard checks every rule test's name on
   every `make check`.

## Standards followed

- **Code Brain 4 (BLOCK), never silently swallow an exception:** no exception is caught. A list that
  can't be read stays `CouldntCheckError`.
- **Code Brain 5 (BLOCK), never log secrets:** no logging is added. The refusal message repeats only
  the entry's test name.
- **Code Brain 3 (BLOCK), structured JSON logs:** not applicable. This change adds no logging.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format, Pyright, and
  pytest pass through `make check`. The CI gate runs the same command.
