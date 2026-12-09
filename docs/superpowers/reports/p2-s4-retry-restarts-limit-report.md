Outcome: done

# Report: the Warden's retry restarts Release's time limit (D-135)

Worker W-486. Branch `hq/retry-restarts-limit`, PR AlobarQuest/sds#124 against `main`, not merged.

## What I built

- `Place.limit_counts_from` (`src/sds/orchestrator/place.py`) is the one home for when the time
  limit counts from at the stage and round where the work stands. `where_it_stands` sets it to the
  later of `arrived_at` and the `at` of the last retry that counts there (choice 2). The `Place`
  docstring documents it.
- A retry counts (choice 1) when all of these hold:
  - It's at the stage and round where the work stands (`retried_here`).
  - It comes before the record's first stop (`_first_stop`).
  - It comes before `closed`, when a close counts.
  - A `Stuck` at its stage and round, with its call name, comes before it in the record.

  "Before" means position in the record, not `at`. `_position` finds an entry by identity, since
  two entries can be equal. The close is the one `_ended` found, which already lies before any
  stop, so the record is cut at the close when there is one and at the first stop otherwise.
- `TimeLimits.past` (`src/sds/orchestrator/limits.py`) counts from `limit_counts_from`, and
  `PastLimit.since` is that time (choice 3). A `now` before the arrival still raises. A `now`
  between the arrival and a later retry is within the limit.
- `_past_limit` (`src/sds/instance/alarm.py`) now says "`{work}`'s time at `{stage}` counts from
  `{since}`, and its limit there is `{limit}`." Its title and key don't change (choice 4).
  `tests/instance/test_alarm.py` changes only that expected text.
- SDS's own tries restart nothing. `test_rule_21_trying_again_does_not_restart_the_clock` and
  `tests/orchestrator/stuck/test_rule_21.py` are unchanged and pass (choice 5).

## Tests and checks

- New `tests/orchestrator/retry/test_the_clock.py`, 8 tests. The first 7 were written before the
  code, and each failed first for the expected reason: no field, or a `since` of the arrival. The
  eighth, for the raise, came with the review fix after `limits.py` changed.
  - A retry at arrival + limit + 1 s: not past at retry + limit; past at retry + limit + 1 s, with
    `since` the retry's time.
  - A time between the arrival and a later retry is within the limit.
  - Two counting retries, at different times: the last one's time is where the limit counts from.
  - A retry after a stop, added straight to the record: restarts nothing; past, `since` the arrival.
  - A retry after a close that counts: `limit_counts_from` stays the arrival.
  - A retry naming no stuck entry before it: restarts nothing; past, `since` the arrival.
  - A new `Stuck` after the retry, within the limit: the step is `StepKind.STUCK` and an alert.
  - A hand-built `Place` with no `limit_counts_from` raises in `past` for work still waiting.
- Mutations, each run on a temporary edit of `place.py` that I then restored from the commit:

  | Mutation | Caught by |
  |---|---|
  | The clock ignores retries | `test_a_retry_restarts_the_limit` and 3 others |
  | It counts a retry after a stop | `test_a_retry_after_a_stop_restarts_nothing` |
  | It uses the first counting retry, not the last | `test_the_last_of_two_counting_retries_is_where_the_limit_counts_from` |
  | It counts a retry after a close | `test_a_retry_after_a_close_that_counts_restarts_nothing` |
  | It ignores the stuck entry before the retry | `test_a_retry_naming_no_stuck_entry_before_it_restarts_nothing` |

- Locally, `make check` (with `SDS_TEST_DATABASE` on `sds_test_hq_w_486`) printed:
  `lint`, `format`, `types` passed; `tests: passed (9223 tests collected, 9223 passed)`;
  `recorded failures: 0 failed`; `areas`, `words`, `secrets`, `secret files`, `pins` passed;
  `all checks: passed`. Collected tests: 9,215 at `e3ebee6`, and 9,223 on this branch before the
  merge (the 8 new tests). After merging `origin/main` at `5b9485e` (#123, which adds 36 tests),
  `make check` passed again locally with 9,259 tests collected and 9,259 passed.
- CI: see "CI" at the end of this report.
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed and didn't run.
- `/code-review` (medium) ran on `2a6239e`, the first commit, before the reorder in `past`, the
  merge, and the docstring fix. It gave four findings:
  - Taken: `past` raised on a missing `limit_counts_from` before it checked finished or ended
    work. The finished, cancelled, and closed checks now come first, and a test covers the raise.
  - Not taken: "a second `Retried` of the same call name restarts the clock again". The record
    treats an entry with the same kind, work, stage, round, and name as a repeat and keeps nothing
    (`_a_repeat_adds_nothing` in `record/conformance.py`;
    `test_rule_21_a_retry_sent_again_is_refused_and_adds_nothing`).
  - Not taken, already there: "a same-named `Stuck` after a retry is still read as answered". The
    same repeat rule means the record never keeps a second `Stuck` with the same call name in a
    round.
  - Not taken: no alarm test with a `since` from a retry. The alarm formats `PastLimit.since`
    whatever it holds; `test_the_clock.py` proves `since` is the retry's time. A test through the
    alarm would go in `tests/instance/stuck/`, which this handoff doesn't own.

## Files changed

- `src/sds/orchestrator/place.py`: the field, `_limit_counts_from`, `_answers_a_stuck`,
  `_position`, and the docstring.
- `src/sds/orchestrator/limits.py`: `past` counts from the field; `PastLimit` and `past`
  docstrings.
- `src/sds/instance/alarm.py`: `_past_limit`'s message and docstring only.
- `tests/instance/test_alarm.py`: one expected message.
- `tests/orchestrator/retry/test_the_clock.py`: new.
- This report.

## Self-review

- The field defaults to None. A required field would break about ten tests that build `Place` by
  hand, which is a stop point. `where_it_stands` always sets it. `past` raises on None, as a time
  it can't answer, and doesn't fall back to `arrived_at`, so the rule "the later of the two" has one
  home. Only `Orchestrator.past_limit` calls `past`, and it always passes a `where_it_stands` place.
- No other code in `src` reads `arrived_at`, so no other place works out time at a stage from
  the arrival alone.
- The field is set at every stage, not only Release. `Retried` and `Stuck` can only be at Release,
  so at other stages it always equals `arrived_at` and their limits behave as before.
- `retried_here` and `_first_stop` are reused; `_stuck` keeps its own logic, unchanged.

## Concerns

- The record refuses a `Retried` that names no stuck entry (`RefusedRetriedError`), so the
  handoff's case "a `Retried` naming no stuck entry before it" can't be built through the record.
  The test gives `where_it_stands` the entries directly: the stuck record, then a `Retried` of a
  second call name, then that call's `Stuck`. The condition still guards entries read some other
  way.
- `past` returns None for closed work, so for a retry after a close the test asserts
  `limit_counts_from` is the arrival rather than a `since` that `past` never returns.
- Small choices the model leaves open: the field's name `limit_counts_from`; the alert text
  "`{work}`'s time at `{stage}` counts from `{since}`"; and raising when a place has no
  `limit_counts_from`.
- My first background `make check` run was stopped by the session's time limit after its first
  copy ended `all checks: passed`. The run on the final commit, quoted in "Tests and checks", is
  complete.

## Rules followed

- **5** (the flow runs one way): no move changes. The field only reads the record.
- **6** (every stage is accounted for): no stage line changes.
- **21** (work never waits silently): the limit still applies at every stage. A counting retry
  restarts Release's limit, so retried work alerts again only after a whole new limit. A new stuck
  entry after it alerts at once. A retry that has no effect, after a stop or a close, restarts
  nothing. SDS's own tries restart nothing.
- **30** (what arrives from outside is checked): no new input. The retry still arrives through
  `retry_the_work`'s checks, unchanged.
- **9** (a change that breaks the app can be rolled back): not touched.
- **10** (two acceptances): not touched.
- **27** (Release puts live the exact candidate Verify checked): not touched.
- **36** (a rolled-back change is held): not touched.
- **11** (the record names who acted): no entry is added. The alert names no actor beyond what it
  did before.
- **28** (SDS only adds to the record): the change only reads the record.
- **18** (no instance holds the full hosting credential): not touched.
- **23** (a secret goes from the store to what uses it): the alert names the work, the stage, the
  time, and the limit only.
- **35** (the Warden's stop outranks everything): a retry after the first stop restarts nothing,
  through `_first_stop`.

## Build qualities

1. One home: `Place.limit_counts_from` holds when the limit counts from. `past` and the alarm read
   it; `retried_here` and `_first_stop` are reused, not copied.
2. "Couldn't check" isn't "fine": a time before the arrival, or a place with no
   `limit_counts_from`, raises; neither returns None.
3. One part, one job: `_limit_counts_from`, `_answers_a_stuck`, and `_position` are each a few
   lines.
4. Stated contract: the `Place` docstring states the field; `PastLimit` states what `since` is.
5. Tests prove behavior and run: 8 new tests, 5 mutations each caught by a named test.
6. Nothing dead stays: no code was left unused.
7. Documents say what the code does: the `Place`, `PastLimit`, `past`, and `_past_limit`
   docstrings were updated to the new behavior.
8. A standard checked by a machine: no new standard; `make check` ran in full.

## Standards followed

- **Code Brain 4** (never silently swallow an exception): nothing is caught. A time that can't be
  answered raises `ValueError`.
- **Code Brain 5** (never log secrets): no logging added. The alert's text names the work, stage,
  time, and limit only.
- **Code Brain 3** (structured JSON logs): not applicable; no logging added.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: Ruff lint and format, Pyright, and
  the tests pass in `make check`. The tests were written first and are proven by mutation.

## CI

- The run on `05b26a4` (event `pull_request`, so the merge with `main` at `5b9485e`), run
  48383644706: `make check` succeeded. Its log shows `tests: passed (9259 tests collected, 9259
  passed)`, `recorded failures: 0 failed`, `areas`, `words`, and `secrets` passed, and
  `all checks: passed`. The tests check took about 7 min 55 s: `types` printed at 19:16:02 and
  `tests` at 19:23:57 UTC. The whole `make check` step took 8 min 15 s.
- The run on `8b99b28` (the merge of `origin/main` at `5b9485e`, and this report), run
  48387763088: `make check` succeeded with `tests: passed (9259 tests collected, 9259 passed)`,
  `recorded failures: 0 failed`, `areas`, `words`, and `secrets` passed, and `all checks: passed`.
  The tests check took about 9 min 33 s: `types` printed at 19:36:34 and `tests` at 19:46:07 UTC.
- The last commit after it changes only `past`'s docstring (finished, cancelled, or closed work
  returns None before the raise) and this report. Locally, `make check` on it printed
  `tests: passed (9259 tests collected, 9259 passed)`, `recorded failures: 0 failed`, and
  `all checks: passed`. Its CI run is listed on PR #124.
