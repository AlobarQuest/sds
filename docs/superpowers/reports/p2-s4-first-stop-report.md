Outcome: done

# Report: one home for the record's first stop in `place.py` (p2-s4-first-stop, W-484)

Branch `hq/p2-s4-first-stop`, based on `7fe94fa`. `origin/main` was merged before the final push;
it was already up to date.

## What I built

- `_first_stop(entries)` in `src/sds/orchestrator/place.py` gives the position of the first
  `Stopped` among the entries, whatever its stage and round, or `None` when there's no stop.
- `where_it_stands` reads `stopped` as the entry at that position.
- `_ended` reads only the entries before that position (`entries[: _first_stop(entries)]`). Its
  own check for a `Stopped` inside the loop is gone, because the slice already ends before the stop.
  A cancel's "what came before it" is the same prefix as before, since the slice starts at 0.
- `_stuck` keeps its slice, `entries[: _first_stop(entries)]`, read from the helper.

No answer, no field of `Place`, and no message text changes. The docstrings of `_ended` and `_stuck`
stay true and are unchanged. The stop cutoff still ignores stage and round in all three readers.

One test, `tests/orchestrator/stuck/test_two_stops.py::test_the_work_is_stopped_by_the_first_stop`,
adds a record with two stops (at Release, then at Verify) and checks that `stopped` is the first.
No existing test had two stops in one record, so mutation (c) was otherwise uncaught (see the
following section). The test passes against the base `place.py` too, which shows the behavior is
unchanged.

## Tests and checks run

- `make check` with `SDS_TEST_DATABASE` set to my own database, `sds_test_hq_w_484`. Before the test
  file was added: `tests: passed (9214 tests collected, 9214 passed ...)`, then
  `all checks: passed`.
- `code-standards risk --repo .`: `normal`. `vendor-review` wasn't needed.
- `/code-review` (medium, `main...HEAD`): three nits, none adopted. For details, see the
  self-review section.

### Mutations

Each mutation was applied to `place.py`, run against `tests` (without `tests/checks`, whose nested
`make check` runs only repeat the same failures), and reverted. The file was then compared with the
saved copy.

| Mutation | Caught by |
|---|---|
| (a) `_stuck` ignores the stop: `retried_here(entries, stage, round)` | `tests/orchestrator/retry/test_retry_the_work.py::test_a_retry_that_loses_the_race_to_a_stop_is_refused_and_kept_with_no_effect`, `tests/orchestrator/stuck/test_the_retry.py::test_a_retry_after_a_stop_leaves_the_work_stuck` |
| (b) `_ended` ignores the stop: `before_stop = entries` | `tests/orchestrator/test_closing.py::test_a_close_after_a_stop_has_no_effect`, `tests/orchestrator/test_cancelling.py::test_a_cancel_after_a_stop_lost_the_race`, `tests/orchestrator/cancel/test_cancel_my_work.py::test_a_cancel_that_loses_the_race_to_a_stop_is_refused_and_kept_with_no_effect` |
| (c) the helper gives the last stop | `tests/orchestrator/stuck/test_two_stops.py::test_the_work_is_stopped_by_the_first_stop` (added; before it, all 8,453 tests passed with this mutation) |

### Final `make check`

Run on a clean tree after the report and the test were committed, with `origin/main` merged:
`tests: passed (9215 tests collected, 9215 passed ...)` (base 9,214, plus the one new test), and
`all checks: passed`. Every other check passed too: lint, format, and types on 702 Python files;
recorded failures 0 failed; areas, words, secrets, secret files, and pins. The timing test in
`tests/checks/test_secret_files_check.py` didn't fail, so no rerun was needed. The only change to
this file after that run is this paragraph, and the PR's CI runs the same gate on it.

PR #122's CI (`pull_request` run 47828647089) gave the same lines:
`tests: passed (9215 tests collected, 9215 passed ...)` and `all checks: passed`.

## Files changed

- `src/sds/orchestrator/place.py`: the helper and its three users.
- `tests/orchestrator/stuck/test_two_stops.py`: new, one test, for mutation (c).
- `docs/superpowers/reports/p2-s4-first-stop-report.md`: this report.

## Self-review

Small choices the handoff left open:

1. The helper's name is `_first_stop`. "first" and "stop" are the model's own words, and neither is
   on the word list. The words check passes.
2. `stopped` keeps the file's existing narrowing form, `x if isinstance(x, Stopped) else None`, as
   `cancelled` and `closed` do. The `else None` arm can't be reached when there's a stop, since the
   helper gives only a `Stopped`'s position. It's there for the type checker. I didn't use `cast`
   or `assert`, because the file's own pattern is the `isinstance` form.
3. The new test sits in `tests/orchestrator/stuck/`, to reuse that directory's `flow` and `stuck`
   fixtures. It isn't named as a rule's test, because the handoff says there's no new rule test.

`/code-review` findings, none adopted:

- Assert `stuck` and `closed` in the two-stop test too. The handoff allows one test, added only
  for an uncaught mutation, and existing tests already catch (a) and (b). I first wrote three tests
  (stopped, closed, stuck between two stops), and trimmed them to the one that (c) needs.
- Rename it to `test_rule_35.py`. The handoff says no new rule test.
- Have the helper give the entry with its position. HQ's choice 1 says the helper gives the
  position.

## Concerns

- None about the code. To set up `make check` locally, I made the database `sds_test_hq_w_484`; it's
  left in place for reruns.

## Rules followed

- 1, 2, 7, 8, 31 (Decide): no decision, approval, directive, or house rule is read or written
  differently. `_ended`'s reading of Decide's line for a cancel is unchanged.
- 5: the flow's direction isn't touched.
- 6: no stage line is added or skipped.
- 21: no time limit or alert changes. A retry is read as before.
- 30: nothing from outside SDS is read.
- 9, 10, 27, 36 (Verify, Release): not touched; no acceptance, rollback, or candidate is read
  differently.
- 11: no entry's actor changes; the test's stops are by the instance.
- 28: the change only reads the record. The test only adds entries.
- 18, 23, 24: no credential or secret is read, held, or logged.
- 35: the Warden's stop still outranks a close, a cancel, and a retry. All three readers take the
  same first stop, whatever its stage and round. Mutations (a), (b), and (c) show the tests guard it.

## Build qualities

1. The first stop has one home, `_first_stop`. The three copies are gone.
2. No check's answer changes.
3. The helper is three lines long, with one job.
4. No contract between parts changes.
5. The existing tests and the new one prove the behavior, and the three mutations show they catch a
   break in each reader.
6. The loop's own `Stopped` check in `_ended`, made redundant by the slice, is removed.
7. The docstrings of `_ended` and `_stuck` still say what the code does. The new helper's docstring
   says what it gives.
8. No new standard is added.

## Standards followed

- Code Brain 4 (BLOCK): no exception is caught.
- Code Brain 5 (BLOCK): no log line is added.
- Code Brain 3 (BLOCK): no log line is added.
- `linting-formatting`: Ruff's lint and format pass on both files.
- `ci-gate`: `make check` is green locally. The PR's CI runs the same gate.
- `testing-strategy`: the behavior is proved by tests that run in `make check`. The one new test
  exists because a named mutation went uncaught without it.
