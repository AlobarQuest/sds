Outcome: done

# Build report: Verify's check that a candidate touches only the files it may touch

PR: https://github.com/AlobarQuest/sds/pull/56 (branch `hq/p2-s4-verify-touches-only-approved-files`, from
`origin/main` at `35c1c3b`; not merged).

## What I built

- `src/sds/verify/touched_files.py`: `check_touched_files(approved, touched) -> Result`, and its name `CHECK`
  ("the candidate touches only the files it may touch").
  - Compares only `ItemKind.FILE_PATH`, through `WhatItMayTouch.covers`. A setting or database entry never
    covers a file.
  - Every touched path covered: passed. Any path not covered: failed, reason
    `touched paths that aren't on what it may touch: <n>`. A path `covers` refuses: couldn't check, reason
    `touched paths that what it may touch refuses to compare: <n>`. Empty set: couldn't check,
    `the candidate touches no file`. Both kinds at once: failed, with both counts in the reason.
  - `examined` is `<n> touched paths, against <m> approved file paths`.
  - `touched` that isn't a `set`, `frozenset`, or `tuple` of `str`, or `approved` that isn't a
    `WhatItMayTouch`: `ValueError`, raised before the check runs, so it never becomes an answer. The
    message is fixed text and never repeats the paths; a test proves it for a list and for a tuple
    holding a non-text item.
  - The docstring states the caller's contract (choice 3): every path added, changed, or deleted, and both
    paths of a rename.
- The check returns a `Found` to `sds.checks.run_check.run_check`, which works out the answer, as this
  repository's `CLAUDE.md` requires. `run_check` orders failed over couldn't check the same way `combine` does.
- `src/sds/verify/__init__.py`: "Takes in" and "Gives out" now state this check's input and result, and
  nothing more.

## Tests and checks run

- Tests written first: `tests/verify/test_touched_files.py` failed at import before the module existed, then
  29 passed.
- Mutations, each in a scratch copy under `/tmp` (deleted afterward):
  1. Answer passed on an empty set (`Found(1, things)`): 1 test failed
     (`test_no_touched_path_is_couldnt_check`).
  2. Skip the coverage test for one path (`for path in sorted(paths)[1:]`): 11 tests failed.
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_417 make check` on the final tree, with this report
  in it: `all checks: passed`. Lint, format, types, areas, words, secrets, and secret files passed;
  `recorded failures: 0 failed`; `tests: passed (5083 tests collected, 5083 passed)`.
- Collected tests: 5054 before, 5083 after (+29, all in `tests/verify/test_touched_files.py`).
- CI on `4937013` (the code and this report, with `origin/main` merged; nothing new on `main`), run
  47298450475: success. `all checks: passed`; `tests: passed (5083 tests collected, 5083 passed)`;
  `recorded failures: 0 failed`; `words` and `secrets` passed. The tests check took 10 min 53 s (from the
  `types` line at 08:33:16 to the `tests` line at 08:44:09 UTC), inside the 15-minute revisit line. The
  commit that adds this CI paragraph changes only the report.
- The `words` check leaves `docs/superpowers/reports` out by design (`LEFT_OUT` in `words_check.py`), so this
  report isn't in its count; the `secrets` check does read it.
- `code-standards risk --repo .`, rerun after the commit: `normal`, so `vendor-review` didn't run.
- `/code-review low 56`, on the PR after the commit: it returned no findings (its result was empty).

## Files changed

- `src/sds/verify/touched_files.py` (new)
- `src/sds/verify/__init__.py` (statement only)
- `tests/verify/test_touched_files.py` (new)
- This report.

`tests/verify/` is a new test directory; the areas check took it with no registration, since Verify is
already an area.

## Small choices I made

- Module `touched_files.py`, function `check_touched_files`, check name "the candidate touches only the files
  it may touch".
- `frozenset` is taken alongside `set` and `tuple`.
- A path given twice is compared and counted once.
- Reasons put the count at the end (`...: 2`), so no singular or plural form is needed.
- In the mixed case the reason carries both counts (`run_check` joins them with `; `), so a reader sees that
  some paths also couldn't be compared.
- `approved` of the wrong type is refused with `ValueError` too, as a caller's mistake.
- Two tests pass a wrongly typed value through a variable typed `Any`, as existing tests do, so pyright
  accepts them without a suppression comment.

## Self-review

- The catch of `covers`'s `ValueError` carries an inline reason: it's turned into couldn't check, not
  swallowed, and its message isn't kept because the answer gives only counts.
- The refusal checks live only in `what_it_may_touch.py`; this module calls `covers` and copies none of them.
- A test builds paths with a distinctive marker and asserts neither the paths nor the marker appear in
  `check`, `reason`, `examined`, or `notes`, for off-list, refused, and mixed cases.

## Concerns

- I had to create my test database (`createdb sds_test_hq_w_417`); it's left in place for later runs.
- CI time varies: the earlier run on `6bdc6c6` (run 47295862186, 5082 tests) took 15 min 7 s for the tests
  check, past the 15-minute line, while `main`'s run on `35c1c3b` took 10 min 53 s with 5054 tests and the
  final run took 10 min 53 s. The 29 new tests run in about 0.01 s locally, and both local full runs took
  about 8 minutes, so the slow run looks like runner variance. HQ may want to watch it.
- No concern with the rules or standards.

## Rules followed

- 5 (the flow runs one way): the check reads its inputs and returns a result; it moves nothing.
- 6 (every stage is accounted for): doesn't apply yet. Verify's line in the record is a later piece.
- 21 (work never waits silently): a pure, fast function with no wait; running it twice gives the same result.
- 30 (what arrives from outside is checked): touched paths are type-checked, and each path goes through
  `covers`, which refuses a path the list wouldn't take. A refused path gives couldn't check, never passed.
- 9, 10, 16, 27, 34: no test written here, as the handoff says. This check is a piece of the acceptance those
  rules describe; joining it to Verify comes later.
- 11 (the record names who acted): doesn't apply; nothing is written to the record.
- 28 (SDS only adds to the record): doesn't apply; nothing touches the record.
- 23 (a secret never appears in a log or the record): no field of a result, and no refusal, repeats a path; a
  test proves it.
- 35 (the Warden's stop): doesn't apply; the check acts on nothing.

## Build qualities

1. One home: coverage and path refusal stay in `WhatItMayTouch.covers`; answer ordering stays in `run_check`.
2. Couldn't check is never fine: a refused path or an empty set is couldn't check; a test proves passed
   isn't given on an empty set, and mutation 1 shows it.
3. One part, one job: one small module, one public function.
4. A stated contract, checked: the docstring states the caller's contract, and wrong types are refused with
   tests for each.
5. Tests prove behavior and run: 29 tests in `make check`; two mutations each fail a test.
6. Nothing dead: no unused code.
7. Documents say what the code does: the area statement and docstrings describe exactly this check.
8. A standard checked by a machine: the check gives the three answers through `run_check`.

## Standards followed

- Code Brain 4 (never silently swallow an exception): the one `except ValueError` turns a refused path into
  couldn't check, with an inline comment saying so. Nothing is logged, since the answer carries the count.
- Code Brain 5 (never log secrets): no path text appears in any result field or refusal message; a test
  proves it.
- Code Brain 3 (structured JSON logs): doesn't apply; the piece adds no logging.
- `linting-formatting`, `ci-gate`, `testing-strategy`: Ruff lint and format and pyright pass in `make check`;
  CI runs the same `make check`; tests were written first and cover each answer with exact reason texts.
- Road `error-logging` (carried, not re-read): a caller's mistake raises; an unreadable path is an answer,
  not an error.
