Outcome: done

# Report: the two dependency-update kinds' comparisons at Verify (D-122, piece 4b-1)

Worker W-434, branch `hq/p2-s4-verify-major-version`, from `origin/main` at `24afee1`.

## What I built

- `src/sds/verify/major_version.py` holds two public functions:
  - `within_its_major_version(old, new) -> Found`: one dependency version change examined, and one
    problem ("the new major number isn't the old one's") unless the majors are equal.
  - `to_a_new_major_version(old, new) -> Found`: one dependency version change examined, and one
    problem ("the new major number isn't greater than the old one's") unless the new major is
    greater.
- Both take two `str` version texts. A text whose `type` isn't exactly `str` (a subclass included)
  is the caller's mistake: `ValueError("a dependency's old and new version must each be text")`. The
  message never shows the argument.
- The strict parse is one compiled SemVer 2.0.0 regex run with `fullmatch`. It uses explicit
  `[0-9]` and `[A-Za-z]` classes, so non-ASCII digits and letters never match, and a trailing
  newline doesn't match. It covers `MAJOR.MINOR.PATCH` with no leading zeros, an optional
  pre-release (dot-separated identifiers; a numeric one has no leading zero), and an optional build
  part. Anything else raises `CouldntCheckError("the old version isn't a full SemVer version")`, or
  the same message with "new".
- `int()` converts the major number. A major too long for `int` raises `ValueError` (the
  4,300-digit limit). That one conversion's `ValueError` is caught and re-raised as the same
  `CouldntCheckError`, chained with `from`. This is the only catch in the module.
- `src/sds/verify/__init__.py`'s docstring names the two comparisons and what each takes and gives
  out, and says they aren't joined to the stage yet.
- No kind declared, no `KindCheck` registered, and no other existing file changed.

## Tests and checks run

The tests were written first, and collection failed before the module existed.

- `tests/verify/test_major_version.py` (37 tests) covers:
  - Every pass and fail case the handoff lists for both comparisons, plus a reverse multi-digit
    case (`10.0.0` to `9.0.0` fails) and pre-release and build parts on both sides.
  - The D-122 pin: `1.2.3` to `1.2.3` and `1.4.0` to `1.2.3` both pass within the major version.
  - `count == 1` and at most one problem.
  - The exact failure reasons.
  - No result field (check name, reason, examined, notes, `str(result)`) contains any part of the
    made-up versions `7.31.4-zq`, `8.31.4-zq`, or `v7.31.4-zq`. Both comparisons are covered, with
    valid and invalid texts on both sides.
  - The caller's mistakes: `None`, `int`, `float`, `bytes`, `list`, and a `str` subclass, each as
    the old and as the new argument. The `ValueError` message holds neither `repr(arg)` nor the
    version text.
- `tests/verify/test_rule_30.py` (136 tests) covers rule 30:
  - 31 unreadable texts, each as the old and as the new, through both comparisons, through
    `run_check`. Each gives couldn't check with the reason naming old or new.
  - The unreadable texts cover every case in choice 4: empty, whitespace around and inside, a
    leading `v` or `V`, ranges and operators (`^`, `~`, `>=`, `=`, `1.x`, `1.2`, `1`, `1.2.x`),
    extra parts, a leading zero in each part, Arabic-Indic and full-width digits, a newline at
    either end, empty or malformed pre-release and build parts, a non-ASCII pre-release letter, and
    a 5,000-digit major.
  - Six valid SemVer forms are read, not couldn't check.
- Mutations, each run on the two new test files and then reverted by copying back the saved
  original (`cmp` confirmed `src/` was restored):
  1. `if new_major == old_major` changed to `if True`, so a different major passes within its
     major version: 4 failed.
  2. `>` changed to `>=`, so an equal major passes to a new major version: 1 failed.
  3. The regex prefixed with `v?`, so a leading `v` parses: 4 failed.
- `make check`, locally with `SDS_TEST_DATABASE` set to my own database `sds_test_hq_w_434`, gave
  these lines:
  - `tests: passed (5914 tests collected, 5914 passed: …)`: 5,741 at `24afee1` plus 173 new.
  - `recorded failures: 0 failed`
  - `areas: passed (418 files of code)`
  - `words: passed (426 files)`
  - `all checks: passed`
- CI on PR #72 (run 47445919229, commit before this report update) gave these lines:
  - `tests: passed (5914 tests collected, 5914 passed)`
  - `recorded failures: 0 failed`
  - `areas: passed (418 files of code)`
  - `words: passed (426 files)`
  - `all checks: passed`
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium) gave three nits and no bugs. All three are D-122's literal behavior,
  which the handoff says to build as written. They're listed under concerns.

## Files changed

- `src/sds/verify/major_version.py` (new)
- `src/sds/verify/__init__.py` (docstring only)
- `tests/verify/test_major_version.py` (new)
- `tests/verify/test_rule_30.py` (new)
- `docs/superpowers/reports/p2-s4-verify-major-version-report.md` (this report)

`tests/verify/conftest.py` is unchanged. The new tests' constants are local to their files.

## Self-review

- The module imports only `re` and `sds.checks.run_check`. It reads nothing and calls no module.
- No reason, examined text, or error message is built from a version text. The f-string in
  `_major` interpolates only the fixed word "old" or "new".
- Small choices I made:
  - The file name `major_version.py`, and the function names.
  - The examined thing: "dependency version change".
  - The two problem texts and the one unreadable-text reason.
  - The caller's-mistake test uses `type(x) is not str`, matching `kind_check.py`'s strictness, so
    a `str` subclass is refused too.
  - Whitespace inside a version is tested as `1. 2.3`.
  - I wrote rule 30's tests as `tests/verify/test_rule_30.py`, a new file in the new structure.

## Concerns

- D-122 read literally, which choice 5 says to do and which `/code-review` flagged:
  - Within its major version passes an unchanged version and a lowered one (`1.4.0` to `1.2.3`,
    or `1.0.0` to `1.0.0-rc.1`). The test
    `test_within_its_major_version_passes_an_unchanged_or_lower_version_with_the_same_major` pins
    this so 4b-2's change shows.
  - Within its major version treats a `0.y.z` major literally. SemVer calls `0.y.z` unstable, so
    `0.1.0` to `0.9.0` passes even though it may break.
  - To a new major version passes a move to a pre-release of the new major (`1.0.0` to
    `2.0.0-rc.1`), because pre-release parts aren't compared (choice 4).
  - HQ may want to carry the last two to 4b-2 together with the unchanged-or-lowered question.
- Choice 6 cites rule 23 for keeping version texts out of reasons. A version text isn't a secret,
  so I kept that test as an ordinary test in `test_major_version.py` and didn't name it
  `test_rule_23`.
- The standards don't cover input-format parsing. The parse follows choice 4 and the SemVer 2.0.0
  grammar.

## Rules followed

- 5 (the flow runs one way): doesn't apply. Nothing here moves work between stages.
- 6 (every stage is accounted for): doesn't apply. The comparisons aren't joined to the stage.
- 21 (work never waits silently; a retry is safe): the functions are pure and fast, so a second run
  gives the same answer.
- 30 (everything from outside SDS is checked before use): a version text from a member's files is
  read only in SemVer 2.0.0's full form, and anything else is couldn't check. The tests are in
  `tests/verify/test_rule_30.py`.
- 9 (a change that breaks the app never successfully rolled out): doesn't apply yet. These are
  inputs to a later kind check.
- 10 (two acceptances): doesn't apply. No acceptance is recorded here.
- 16 (SDS checks a step done by hand): doesn't apply. No step done by hand.
- 27 (Release puts live the exact candidate Verify checked): doesn't apply. No candidate is read.
- 34 (Make can't change what Verify checks): the comparisons are fixed code that takes only two
  texts. Nothing Make produces picks or tunes them.
- 11 (the record names who acted): doesn't apply. Nothing is written to the record.
- 28 (SDS only adds to the record): doesn't apply. No record access.
- 23 (a secret never appears in a log or the record): no version text appears in any result field
  or error message (choice 6), and tests show this with distinctive made-up versions.
- 35 (the Warden's stop outranks everything): doesn't apply. No acting.

## Build qualities

1. Every fact has one home: the SemVer grammar is one compiled pattern, and the unreadable reason
   is built in one place.
2. Couldn't check is never reported as fine: every unreadable text, including the too-long major,
   gives couldn't check through `run_check`, and the code never says passed.
3. One part does one job: one 53-line module with two comparisons and one parse.
4. Parts talk through a stated contract: each comparison returns a `Found` for `run_check`, as the
   area docstring states, and the tests check it through `run_check`.
5. Tests prove behavior and they run: 173 tests, and three mutations each caught.
6. Nothing dead stays: no unused code. The pre-release and build parts are matched but not
   captured.
7. A document says what the code does: the area docstring and module docstring describe the two
   comparisons, and that they aren't joined to the stage.
8. A standard that matters is checked by a machine: `make check` covers this code, including
   areas, words, lint, and types.

## Standards followed

- Code Brain 4 (never silently swallow an exception): the one catch is choice 4's re-raise of the
  `int` conversion's `ValueError` as `CouldntCheckError`, chained with `from`. It's not a swallow.
- Code Brain 5 (never log secrets): no logging, and no version text in any reason or message.
- Code Brain 3 (structured JSON logs): doesn't apply. No logging added.
- Code Brain 6 (no bare `print()`): none.
- Code Brain 7 (log exceptions with context): doesn't apply. No logging added.
- The estate's code standards (`STANDARDS.md`): small pure functions, no suppression comments, no
  new dependency. `/code-review` found no bugs.
