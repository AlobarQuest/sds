Outcome: done

# Report: a rule's test that can't pass yet is recorded as failing

Handoff: `p2-s4-recorded-failures` (worker W-363). Branch `hq/p2-s4-recorded-failures`, rebased on
`origin/main` at `2c8b0b5` (the words check and the instance's settings had merged).

## What I built

- **The list.** `src/sds/checks/recorded_failures.toml`, starting with no entries. Each entry is a
  `[[failure]]` with a `test` (one full pytest id) and what fixes it: either `finding = "<ID>"`, or
  `step = <1 to 6>` and `area = "<an area's name from areas.py>"`.
- **The reader.** `src/sds/checks/recorded_failures.py` reads the list before pytest starts, and
  refuses it, naming the entry, for each of the following: a missing, unreadable, or unparseable
  file; a top-level key other than `failure`; an entry that isn't a table; a missing, empty, or
  non-text field; an unknown key; a finding and a step together; a step without its area, or an
  area without its step; a finding id that isn't `LETTERS-digits`; a step outside 1 to 6; an
  unknown area; a test listed twice; and an entry that isn't one rule's test. An empty file is
  valid.
- **The rule-test form,** from the orchestrator's contract (`tests/orchestrator/test_rule_<n>.py`
  holds `test_rule_<n>_...`): `tests/<area>/test_rule_<n>.py::test_rule_<n>_<words>`, with an
  optional parametrized `[...]`. The area is a directory in `areas.py`, both numbers are the same,
  and the number is a rule of the model (1 to 37), with no leading zero. A file, a directory, a
  pattern, a class-held test, and a nested directory are refused.
- **The judgment,** in `pytest_check.py`. Unlisted tests are judged as before. A listed test is a
  recorded failure only when its phases are exactly setup done, call failed, teardown done.
  Everything else blocks (see the following table). pytest exiting 0 while a recorded failure exists
  gives couldn't check; exiting 1 with only recorded failures is expected.
- **The mark.** `pytest_report.py` records "expected failure" for any test that carries an `xfail`
  mark when it's torn down, so a mark added inside the test counts. Without this, a strict
  `xfail` that passes, an `xfail(raises=...)` that raises something else, and an `xfail` under
  `--runxfail` or `-p no:skipping` each look like a plain call failure. I confirmed that with a
  probe before writing the fix.
- **The line.** `Found` and `Result` carry `notes`: lines printed after the answer, which never
  change it. `own_checks.main` prints them, so printing stays in one place. The tests check's notes
  are `recorded failures: n failed`, then one indented line per recorded failure:
  `  <test id>: fixed by finding ORCH-070` or `  <test id>: fixed by step 4, at Verify`. The tests
  line reads `N tests collected, P passed: ...`; a recorded failure is never counted in `P`.
- **Docs.** `README.md` has a "Recorded failures" section: what the list is for, the entry format,
  how a listed test is judged, and that an area's PR adds an entry only for a rule's test that needs
  a later area or step, and the PR that makes it pass takes it off. `CLAUDE.md` states the rule-test
  form and the same rule in brief.

## The answer for each combination

The `all checks` answer is the worst of all checks; these are the tests check's answers.

| The test | Listed | Tests check | Recorded failures line |
|---|---|---|---|
| Fails in its call; setup and teardown ran | yes | passed | counted and named |
| Fails in its call | no | failed | not counted |
| Passes | yes | failed: "passed; take it off src/sds/checks/recorded_failures.toml" | not counted |
| Isn't there (no such test in the file) | yes | couldn't check: "is on ... and wasn't collected" | not counted |
| Its file has a collection error | yes | couldn't check: the collection error, and "wasn't collected" | not counted |
| Deselected by a filter (`--deselect`, `-k`) | yes | couldn't check: "was collected and didn't run" | not counted |
| Skipped | yes | couldn't check: "was skipped" | not counted |
| Marked `xfail` and fails (expected failure) | yes | failed: "is marked as an expected failure" | not counted |
| Marked `xfail(strict=True)` and passes | yes | failed: "is marked as an expected failure" | not counted |
| Marked `xfail(raises=X)`, raises another exception | yes | failed: "is marked as an expected failure" | not counted |
| Marked `xfail` under `--runxfail` or `-p no:skipping` | yes | failed: "is marked as an expected failure" | not counted |
| Error in setup | yes | couldn't check: "had an error in setup" | not counted |
| Passes in its call, error in teardown | yes | couldn't check: "had an error in teardown" | not counted |
| Fails in its call and errors in teardown | yes | couldn't check: "had an error in teardown" | not counted |
| Any other sequence of phases | yes | couldn't check: "ran as [...], which isn't a recorded failure" | not counted |
| A hook renames another test's reports to a listed id | yes | couldn't check: the listed test "wasn't collected", the other "was collected and didn't run" | not counted |
| The list is missing, unreadable, or doesn't parse | — | couldn't check, naming the list | not printed |
| The list holds an entry it refuses (see the preceding section) | — | couldn't check, naming the entry | not printed |
| The list's entry sits in another file | — | the failing test is failed, as unlisted | not counted |

## Tests and checks run

- **Collected tests.** `origin/main` at `2c8b0b5`: 1421 collected. This branch: 1506 collected
  (`pytest --collect-only`). Before the rebase, on `1550483`, `make check` collected 1078.
- **`make check` on this branch:** `all checks: passed`, 1506 collected and 1506 passed. See
  "Final `make check`".
- **Proofs that drive the real `make check` in copied trees** (`tests/checks/test_make_check.py`),
  one for each row of the table: the recorded failure with a finding and with a step (passed, the
  line counts 1 and names it, and passed tests are collected minus 1); an unlisted failing rule
  test; a listed test that passes, isn't there, has a collection error, is skipped, is an expected
  failure, is a strict expected failure that passes, errors in setup, errors in teardown, and fails
  and errors in teardown; a missing and an unparseable list (no line printed); a whole file, a
  test that isn't a rule's test, and a pattern as entries; a filter that leaves out a listed test;
  `--runxfail` in `pyproject.toml` and in `PYTEST_ADDOPTS`; a `conftest.py` hook that renames
  reports; and a list in another file. The clean tree's proof asserts `recorded failures: 0 failed`.
- **Faster tests** with the real pytest on small trees (`test_pytest_check.py`): every row,
  plus `xfail(raises=...)`, a mark added inside the test, and `-o xfail_strict=true`,
  `--runxfail`, and `-p no:skipping`. The reader's refusals are in `test_recorded_failures.py`,
  and `notes` passing through `run_check` for each answer is in `test_run_check.py`.
- **Mutations,** each applied to the committed code, run, and reverted with `git checkout`:

| Mutation | Tests that failed |
|---|---|
| 1. A listed test that passes is a recorded failure | `test_pytest_check.py::...[passes]`, `test_make_check.py::...[passes]` |
| 2. A listed test that isn't collected is ignored | `test_pytest_check.py::...[not there]`, `[collection error]`, and 7 `make check` proofs |
| 3. A whole file is accepted as an entry | `test_recorded_failures.py::...[tests/verify/test_rule_5.py]`, `test_make_check.py::...[a whole file]` |
| 4. An entry for a test that isn't a rule's test is accepted | 13 tests, including `...[not a rule's test]` and the reader's form tests |
| 5. The xfail mark isn't recorded | 7 tests, including `[strict pass]`, `[mark added in the test]`, `[--runxfail]`, and the `PYTEST_ADDOPTS` proof |

- **`code-standards risk`:** `normal`, so no `vendor-review`.
- **`/code-review` (medium):** four findings, all nits. I fixed one (patterns now compile with
  `re.ASCII`, with a test for a non-ASCII digit). The other three are concerns 1 to 3.
- **CI:** PR #7's `make check` job passed in 19 minutes 33 seconds. Its log ends
  `all checks: passed`, with `tests: passed (1506 tests collected, 1506 passed: ...)` and
  `recorded failures: 0 failed`.

## Files changed

- `src/sds/checks/recorded_failures.py` (new), `src/sds/checks/recorded_failures.toml` (new)
- `src/sds/checks/pytest_check.py`, `pytest_report.py`, `run_check.py`, `result.py`, `own_checks.py`
- `tests/checks/test_recorded_failures.py` (new), `test_pytest_check.py`, `test_make_check.py`,
  `test_run_check.py`
- `README.md`, `CLAUDE.md`

## Small choices I made

1. **A refused list is couldn't check,** like the word exceptions list, not failed. It's read
   before pytest runs, so a refused list gives no test results; both answers block.
2. **The recorded failures line is left out when the list can't be read,** never printed as
   `0 failed`. The tests line names why.
3. **Steps 1 to 6 are accepted,** because the plan has six steps; I didn't narrow to the steps not
   yet done.
4. **A finding id is checked by form** (`[A-Z]+-\d+`), not against `plan/review/INDEX.md`, which is
   outside this repository.
5. **The area is the area's name** from `areas.py` (`"Verify"`, `"The orchestrator"`), not its
   directory.
6. **The names follow on indented lines** after `recorded failures: n failed`, so the line itself is
   exactly the form the Warden gave.
7. **A deselected listed test** reads "was collected and didn't run", because pytest reports it
   collected before the filter drops it. It's couldn't check either way.

## Self-review

- Each part does one job: the reader reads the list, `pytest_check` judges, the plugin records,
  `own_checks` prints. The judgment for a listed test is a cascade that refuses the unmatched case.
- A recorded failure needs the exact phase sequence, so anything new pytest adds lands in the
  refusal, not in the pass.
- Nothing outside the list can add to it: the list's path is a constant read in the runner's own
  process, which runs with `python -I`, and pytest settings, hooks, marks, and variables only
  change what pytest reports, which is judged after.

## Concerns

1. **Why a listed test fails isn't checked.** A listed test that fails for an unrelated reason (a
   `NameError` after a rename) still counts as the recorded failure. D-92 says a listed test that
   fails in its call is recorded, so I didn't narrow it. An entry could name the expected
   exception if the Warden wants that.
2. **Copies of two facts.** `RULES = range(1, 38)` and `STEPS = range(1, 7)` copy the model's rule
   count and the plan's step count, whose home is in sds-hq. Nothing keeps them in step. A new rule
   38 would have its entries refused (couldn't check, so it blocks rather than passes). The words
   list solves this with a generator from the model; the same could be done here.
3. **A marked test that's also skipped or errors in setup** reads failed ("marked as an expected
   failure"), not couldn't check. It blocks either way, and today's check already reads an
   expected failure as failed.
4. **A collection error stops pytest's whole run** (pytest exits with "Interrupted"), so every
   other test reads "collected and didn't run". That's existing behavior, not changed here.
5. **CI time.** The job took 19 minutes 33 seconds against the workflow's 30-minute limit. Runs of
   other branches on the same day took 8 to 20 minutes. Each `make check` proof costs about 10
   to 20 seconds, and this change adds 22. Later areas that add proofs will reach the limit; the
   proofs need to run in parallel, or the limit needs raising, before then.
6. **Standards not covered by the handoff:** none found.

## Rules followed

- **Rule 5 (the flow runs one way):** doesn't apply; nothing here moves work between stages.
- **Rule 6 (every stage is accounted for):** doesn't apply to this tooling. The list's counterpart
  is that every failing test is accounted for: recorded with what fixes it, or blocking.
- **Rule 21 (work never waits silently):** the tests check keeps its 1200-second limit; a recorded
  failure is printed on every run, also when there are none.
- **Rule 30 (outside input is checked):** the list and pytest's report are read as data; every
  entry is validated and an unexpected shape is refused by name.
- **Rule 9 (a change that breaks the app never rolled out):** an unlisted failure, and a listed
  test that passes, is marked, or doesn't run, block `make check`, which is required before a merge.
- **Rule 10 (two acceptances):** doesn't apply; no client acceptance here. The check side holds:
  nothing that passed before can fail silently.
- **Rule 16 (SDS checks a step done by hand):** the list is written by hand, and the check holds
  each entry to its form and to what the run shows; a test that starts passing must be taken off.
- **Rule 27 (Release puts live what Verify checked):** doesn't apply.
- **Rule 34 (Make can't change what Verify checks):** marks, hooks, settings, and environment
  variables can't change how the list is read; proofs cover each.
- **Rule 11 (the record names who acted):** doesn't apply; nothing writes the record.
- **Rule 28 (SDS only adds to the record):** doesn't apply.
- **Rule 23 (secrets go from the store to the user):** doesn't apply; no secret is handled.
- **Rule 35 (the Warden's stop outranks everything):** doesn't apply.
- **Writing no rule test:** none written. The proofs use made-up rule tests inside copied trees.
- **Build qualities.** 1: the list has one file; the rule-test form is one pattern. 2: every
  unknown case is couldn't check, never passed. 3: one job per part. 4: `Found.notes` and
  `Result.notes` are the stated contract, tested in `test_run_check.py`. 5: the proofs drive the
  real `make check`. 6: nothing dead. 7: `README.md` describes the code. 8: the list's rules are
  machine checked.

## Standards followed

- **Code Brain 4 (no swallowed exceptions):** none. Every failure in reading the list raises
  `CouldntCheckError` with its cause chained.
- **Code Brain 5 (no secrets in logs):** nothing logged.
- **Code Brain 3 (structured logs):** no logging added.
- **Code Brain 6 (no bare `print`):** the only prints are in `own_checks.main`, the report's one place.
- **Code Brain 7 (exceptions with context):** each refusal names the list and the entry.
- **Code Brain 68 (one question per predicate; refuse the unmatched case):** `_listed`, `_fix`,
  and `_exited_unexpectedly` are cascades that end in an explicit refusal or answer.
- **Infra Brain 211 (`main` is the default branch):** the PR targets `main`.
- **Infra Brain 2, 591, 592, 593 (no secrets in tracked files or history):** none added.
- **`ci-gate` and `testing-strategy` (code-standards):** the workflow and `Makefile` are
  unchanged; the tests prove behavior through the real `make check`. No suppression comments added.

## Final `make check`

Run locally on the commit that added this report:

```
lint: passed (84 Python files)
format: passed (84 Python files)
types: passed (84 Python files)
tests: passed (1506 tests collected, 1506 passed: ...)
recorded failures: 0 failed
areas: passed (85 files of code)
words: passed (93 files)
all checks: passed
```

It exited 0 and took 14 minutes 50 seconds on a loaded machine; the same command took 7 minutes
20 seconds on `main` before this change. The workflow's limit is 30 minutes. This change adds 22
`make check` proofs.
