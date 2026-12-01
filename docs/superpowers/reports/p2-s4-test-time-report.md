Outcome: done

# Report: the tests check finishes well inside its limit again

PR: AlobarQuest/sds#14 (branch `hq/p2-s4-test-time`), against `main`, not merged.

## What I built

On main, `tests/checks/test_make_check.py` took 675 of the suite's 694 seconds. Of its 68 tests, 47 cut-down
proofs took 10 to 12.3 seconds each in their call, 2 took 9.6, 12 took about 3 (their nested pytest stops
early or doesn't start), and the clean tree's proof took 24.2. A full nested `make check` in a cut-down copy
took 12.4 seconds. About 9 of those seconds went to the nested
pytest rerunning the 370 tests in `tests/checks/`, and 5.9 of the 9 went to `test_pytest_check.py`
starting a pytest run of its own for each of its 45 tests. No proof reads those tests' answers, except
two files that two groups of proofs rely on.

The change, all in `tests/checks/test_make_check.py`:

- A cut-down copy leaves out the test files of every area, `tests/checks/` among them. Before, it left out
  the other areas' tests only. `is_in_another_areas_tests` became `is_in_an_areas_tests`.
- A cut-down copy keeps, as before, each file that the list of word exceptions or the list of recorded
  failures names, and every file that isn't a test file in an area that holds a kept file. It also keeps
  the files in `KEPT`, a new constant:
  - `FILTERED` (`tests/checks/test_result.py`): `test_a_filter_from_the_caller_is_couldnt_check` leaves it
    out with `--ignore`, and `-k combine` selects only some of its tests. The `--ignore` option is now
    built from `FILTERED`, so the dependency has one home. The test ID is unchanged.
  - `READS_THE_WORDS` (`tests/checks/test_word_list.py`): its test fails when the list of words is missing
    or empty, which `test_a_missing_or_empty_list_of_words_is_couldnt_check` asserts as `tests: failed`.
- The clean tree's proof still runs `make check` over the whole copy, so it still runs every test,
  `tests/checks/` included.
- The module docstring says what a cut-down copy holds and why. `README.md`'s paragraph on the proofs
  says the same.

I made no change to `src/sds/checks/`, `pyproject.toml`, `uv.lock`, the workflow, or any limit. I didn't
add `pytest-xdist`: the serial cut reached the target.

## Measurement on main

I ran `pytest --durations=0` on `e514b40` locally (PostgreSQL 16 at `localhost`,
database `sds_test_hq_w_370`). The run took 694.37 seconds: 1 failed (the recorded failure), 2,370 passed.
pytest lists 494 phases at 0.005 seconds or more, which add up to 691.6 seconds.

Totals per test directory:

| Directory | Seconds |
|---|---|
| `tests/checks` | 683.4 (675.4 of them in `test_make_check.py`) |
| `tests/record` | 8.1 |
| `tests/instance` | 0.0 |
| `tests/identity_and_secrets` | 0.0 |
| `tests/members_and_directives`, `tests/modules`, `tests/orchestrator` | under 0.005 per phase |

By phase: call 645.8, teardown 31.3, setup 14.5 seconds. In `test_make_check.py`: call 633.0, teardown
30.7 (removing each copy), setup 11.7 seconds (extracting and running `uv sync` for each copy). The copy
fixtures were cheap; the time was the nested `make check` itself.

Next to `test_make_check.py`, the files that took the most time were `test_pytest_check.py` (6.0 seconds),
`tests/record/test_rule_29.py` (3.0), `tests/record/test_the_conveyor_on_the_record.py` (1.6),
`tests/record/test_adding_at_once.py` (1.2), and `tests/checks/test_tool.py` (1.1).

The top 30, all in `tests/checks/test_make_check.py`:

| # | Seconds | Phase | Test |
|---|---|---|---|
| 1 | 24.21 | call | `test_the_clean_tree_is_passed` |
| 2 | 12.28 | call | `test_a_file_that_pyright_passes_over_is_couldnt_check` |
| 3 | 12.26 | call | `test_a_listed_word_is_failed_and_named[other]` |
| 4 | 12.26 | call | `test_a_dead_exception_is_failed` |
| 5 | 12.24 | call | `test_a_listed_word_is_failed_and_named[file]` |
| 6 | 12.23 | call | `test_a_listed_word_is_failed_and_named[comment]` |
| 7 | 12.23 | call | `test_a_setting_cannot_leave_a_file_out_of_lint_or_format[force-exclude = true\n]` |
| 8 | 12.22 | call | `test_types_is_failed` |
| 9 | 12.21 | call | `test_a_setting_cannot_leave_a_file_out_of_lint_or_format[]` |
| 10 | 12.20 | call | `test_a_listed_word_is_failed_and_named[directory]` |
| 11 | 12.18 | call | `test_a_list_anywhere_else_excuses_nothing` |
| 12 | 12.18 | call | `test_a_word_that_only_holds_a_listed_one_is_passed` |
| 13 | 12.17 | call | `test_an_expected_failure_is_failed_and_named` |
| 14 | 12.17 | call | `test_a_filter_that_leaves_out_a_listed_test_is_couldnt_check` |
| 15 | 12.17 | call | `test_a_listed_word_is_failed_and_named[document]` |
| 16 | 12.15 | call | `test_a_listed_word_is_failed_and_named[docstring]` |
| 17 | 12.13 | call | `test_a_skipped_test_is_couldnt_check_and_named` |
| 18 | 12.13 | call | `test_lint_is_failed` |
| 19 | 12.13 | call | `test_a_listed_word_is_failed_and_named[identifier]` |
| 20 | 12.13 | call | `test_an_exception_excuses_its_phrase` |
| 21 | 12.12 | call | `test_a_hook_cannot_pass_a_failure_off_as_a_listed_one` |
| 22 | 12.11 | call | `test_a_file_outside_the_areas_is_failed` |
| 23 | 12.11 | call | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[strict expected failure that passes]` |
| 24 | 12.10 | call | `test_a_check_that_raises_an_error_is_couldnt_check` |
| 25 | 12.10 | call | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[expected failure]` |
| 26 | 12.09 | call | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[teardown error]` |
| 27 | 12.09 | call | `test_a_listed_word_is_failed_and_named[string]` |
| 28 | 12.09 | call | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[passes]` |
| 29 | 12.08 | call | `test_a_setting_cannot_turn_a_marked_test_into_a_recorded_failure` |
| 30 | 12.08 | call | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[failure and teardown error]` |

Inside one cut-down copy, timed check by check: lint 0.03, format 0.02, types 1.38, tests 9.27, areas
0.01, words 0.15 seconds; `make check` 12.4 seconds in all. The nested pytest's own durations were
`test_pytest_check.py` 5.9, `test_tool.py` 1.1, `test_static_checks.py` 0.6, `test_word_list.py` 0.4
seconds, with collection taking 0.27 seconds.

## Tests and checks run

Wall-clock time of the tests check, and collected tests:

| Where | Before | After |
|---|---|---|
| Local, the suite (`pytest --durations=0`) | 694 s on `e514b40`, 2,371 collected | — |
| Local, `test_make_check.py` alone | 675 s | 300 s (68 passed) |
| Local, `make check` | — | 311 s on `5029fac` (2,371 collected); 310 s on the merged tree `ddb8814` (2,376 collected) |
| CI, main `e514b40` (run 46584686965) | tests check 15 min 0 s (05:41:03 to 05:56:04), `make check` step 15 min 6 s, 2,371 collected | — |
| CI, main `eccde19` (run 46587119513) | tests check 15 min 2 s (06:00:54 to 06:15:56), `make check` step 15 min 9 s, 2,376 collected | — |
| CI, PR #14 at `c94293b` (run 46587689021, merge with `eccde19`) | — | tests check 6 min 57 s, job 7 min 33 s, 2,376 collected |
| CI, PR #14 at `ddb8814` (run 46588771309, branch merged with `eccde19`) | — | tests check 6 min 1 s (06:13:55 to 06:19:56), job 6 min 32 s, 2,376 collected |
| CI, PR #14 at `e0b837b` (run 46590011950, attempt 1; the report's change only) | — | tests check 8 min 53 s (06:23:44 to 06:32:57), job 9 min 50 s, 2,376 collected |
| CI, the same run, attempt 2 | — | tests check 9 min 18 s (06:33:54 to 06:43:12), job 9 min 51 s, 2,376 collected |
| CI, PR #14 at `33975bb` (merge with a later main that holds 2,418 tests) | — | tests check 7 min 3 s (06:44:24 to 06:51:27), passed, 2,418 collected |

Locally, the before is bare pytest and the after is `make check`, which also runs the other five checks
(about 2 seconds together), so the local after slightly overstates the tests check's own time.

The tests check's times come from the timestamps of the `types` line and the `tests` line in the job log,
because the tests check runs between them. The CI tests line on the merged tree:

```text
tests: passed (2376 tests collected, 2375 passed: tests/checks/test_area_check.py 29, tests/checks/test_gitignore.py 4, tests/checks/test_make_check.py 68, tests/checks/test_pytest_check.py 45, ...
```

Main gained #11 (`eccde19`, 5 tests in `test_area_check.py`) while I worked, so the count on the merge
with main is 2,376 before and after. No test is lost. The 1,200-second limit, the workflow's 30 minutes,
and every check's answers are unchanged.

`make check` on the merged tree `ddb8814`, locally:

```text
lint: passed (164 Python files)
format: passed (164 Python files)
types: passed (164 Python files)
tests: passed (2376 tests collected, 2375 passed: ...)
recorded failures: 1 failed
  tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
areas: passed (165 files of code)
words: passed (173 files)
all checks: passed
```

### Mutations

Each mutation undoes one part of the change, and each makes a proof fail. I restored the file from
`git` after each one.

1. **`KEPT` without `test_result.py`.** `test_a_filter_from_the_caller_is_couldnt_check[--ignore=tests/checks/test_result.py]`
   fails: with the file absent, `--ignore` leaves nothing out, and the tests check passes.
2. **`KEPT` without `test_word_list.py`.** All three cases of
   `test_a_missing_or_empty_list_of_words_is_couldnt_check` (`None`, `""`, and `{"words": []}`) fail: no
   kept test reads the list, so `tests` passes where the proof expects failed.
3. **The cut keeps `tests/checks/` again** (the old `path.parts[1] != "checks"` put back).
   `test_a_cut_down_copy_leaves_out_only_the_areas_tests` fails: the kept test files are no longer within
   the lists' files and `KEPT`.

### Reviews

- `code-standards risk --repo .`: `normal`, so `vendor-review` didn't run.
- `/code-review` (medium) gave three nits. I took one and left two, as described in the following
  section.

## Files changed

- `tests/checks/test_make_check.py`: the cut, `KEPT`, the `--ignore` option built from it, the docstring,
  and the two proofs of the cut.
- `README.md`: the paragraph on how the proofs' copies run.
- `docs/superpowers/reports/p2-s4-test-time-report.md`: this report.

## Self-review

- **Two proofs of the cut changed, as the cut did.** Every assertion elsewhere is unchanged.
  - `test_a_cut_down_copy_leaves_out_only_the_other_areas_tests` is renamed
    `test_a_cut_down_copy_leaves_out_only_the_areas_tests`, because the old name would be wrong. It still
    asserts that something is left out and that only the areas' tests are. Its last assertion went from
    `kept <= named_by_the_lists()` to `KEPT <= kept <= named_by_the_lists() | KEPT`: the bound now counts
    `KEPT`, and it adds that the copy holds every file in `KEPT`. The test count doesn't change.
  - `test_a_cut_down_copy_keeps_a_file_that_a_list_names_and_its_areas_other_files` has the same
    assertions. Because `tests/checks/` now counts as an area, the named file it picks is
    `tests/checks/test_area_check.py` rather than one in another area.
- **A cut-down copy still collects a test.** `cut_down` still asserts that the copy holds a test file, and
  `KEPT` holds two, so that's true even when the list of recorded failures is empty.
- **Review nit taken:** the first docstring quoted the measured seconds, which would go stale. The
  docstring now says the choice and the rule for a new dependency; the figures are in this report.
- **Review nits left:**
  - `KEPT` is chosen by hand, and a later proof that relies on another `tests/checks/` file must add it.
    The docstring says so. Mutations 1 and 2 show that a missing dependency fails a proof rather than
    passing it.
  - An area with a kept file also keeps its files that aren't test files. That's the rule from #9, and
    `tests/checks/` holds none.
- **Proofs' strength (handoff item 6):** every proof still drives the real `make check` in a copy. The
  clean tree's proof still runs it over the whole copy. No pool of workers was added.

## Concerns

- **One proof's assertion changed.** The handoff says every test still asserts what it asserts today. The
  proof of the cut itself had to change with the cut: `test_a_cut_down_copy_leaves_out_only_the_other_areas_tests`
  is renamed `test_a_cut_down_copy_leaves_out_only_the_areas_tests`, and its last assertion went from
  `kept <= named_by_the_lists()` to `KEPT <= kept <= named_by_the_lists() | KEPT`, which is stronger: it
  also requires the files in `KEPT`. I didn't treat this as a stop point, because the handoff names this
  kind of fix; Self-review has the detail.
- **CI's time varies by runner, and the slow runs sit near the target.** Four runs of the same code took
  6:01, 6:57, 8:53, and 9:18 for the tests check. Each is at most 10 minutes, and each is under half the
  20-minute limit. In the slow runs the types check took 10 seconds instead of 5, which points to a slower
  runner, not the code. The handoff says to stop cutting at the target, so I did. What's left in each proof
  is the real `make check`: pyright, the nested pytest's start, and the copy's `uv sync`. The next cut
  would be `pytest-xdist` for the outer run, which handoff item 4 allows only if serial fixes miss.
- **The time grows.**
  `test_make_check.py` holds 68 proofs; each new one adds about 4 seconds locally and somewhat more in CI,
  and the clean tree's proof adds the whole suite's time once.
- **I merged main into the branch** (`ddb8814`) instead of rebasing, so there was no force push.
- The handoff's Standards section names no rule on test speed or test fixtures; nothing here needed one.

## Rules followed

| Rule | How |
|---|---|
| 5 | Not applicable: no stage flow is touched. This changes the checks foundation's own tests. |
| 6 | Not applicable: no stage or record. |
| 21 | Served: the tests check runs well inside its 1,200-second limit again, so a merge isn't refused on time. The limit itself is unchanged. |
| 30 | Not applicable: nothing from outside SDS is read. |
| 9 | Served: `make check` still checks that nothing broke. The clean tree's proof still runs every test, and each answer the proofs assert is unchanged. |
| 10 | Not applicable: no acceptance changes. The Verify check's answers are unchanged. |
| 16 | Not applicable: no step done by hand. |
| 27 | Not applicable: no release. |
| 34 | Respected: the change is to the proofs' copies, not to what `make check` runs or how it answers. |
| 11 | Not applicable: no record entry. |
| 28 | Not applicable: no record. The record's tests are untouched. |
| 23 | Respected: no secret. The local database address has no password and isn't in a tracked file. |
| 35 | Not applicable: no lane or stop. |

No rule's test was written or changed.

## Standards followed

| Standard | How |
|---|---|
| Code Brain 4 (BLOCK) | No exception is caught. |
| Code Brain 5 (BLOCK) | Nothing logged. |
| Code Brain 3 (BLOCK) | No logging added. |
| Code Brain 6 (WARN) | No `print()` added; the existing one is in test code. |
| Code Brain 68 (WARN) | `is_cut` keeps one question per predicate: in an area's tests, holds a kept file, in a kept file's area. |
| uv pin rule | Not applicable: no dependency changed. `pyproject.toml` and `uv.lock` are untouched. |
| Infra Brain 211 (BLOCK) | The PR targets `main`. |
| Infra Brain 2, 591, 592, 593 (BLOCK) | No secret, `.env` file, or BWS token in a tracked file or in history. |
| `STANDARDS.md` (testing) | Tests prove behavior, and the mutations show each kept file and the cut are checked. No test is skipped or marked. |
| Build quality 1 | The `--ignore` path comes from `FILTERED`, so the file a proof relies on is named once. |
| Build quality 7 | `README.md` and the docstring say what the copies hold. |
