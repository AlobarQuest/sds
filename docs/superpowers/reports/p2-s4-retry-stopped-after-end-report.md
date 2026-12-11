Outcome: done

# Report: the Warden's retry reruns the stopped stage of work already closed or cancelled (step 4; D-153, first piece)

Worker W-522. Branch `hq/p2-s4-retry-stopped-after-end`, from `origin/main` `c120ce6`. `origin/main` had
not moved when last fetched. The second close (D-153's other half) is not built.

## What I built

1. **The retry is allowed** (`retrying.py`). A new `stop_to_lift(place)` gives the stop that shows on work
   that is closed or cancelled, at the stage and round where the work stands, when that stage's retry
   names a stop (Watch and report only). `refusal_to_retry` answers None for it before any other check.
   Every other refusal and its text is unchanged: work that is stopped and not ended still gets
   "retrying stopped work isn't built yet", and ended work that isn't stopped still gets
   CLOSED or CANCELLED. Only the Warden retries, as before (`one_act`).
2. **The retry names the stop it lifts** (`entries.py`, `retried_check.py`).
   - `RETRY_NAMES` is the one place that says what a `Retried` names at each stage: `Stuck` or `Replied`
     at Release, `Stopped` at Watch and report.
   - `Retried` is allowed at those two stages. At Watch and report its name must be a stop's name
     (`stop_number`).
   - `refusal_of_retried` accepts a kept entry of the kinds `RETRY_NAMES` gives for the retry's stage,
     matched on work, stage, round and name, and refuses anything else.
   - `_Retry.made` takes the name from the stop in the record, never from what arrived.
3. **Stops are numbered at their place** (`entries.py`, `bodies.py`, `conveyor.py`).
   - `Stopped.number` defaults to 1, and its name is `stop_name(number)`: `""` for the first stop, then
     `"2"`, `"3"` and so on.
   - The body is unchanged (`{"reason": ...}`), and `_stopped` reads the number back from the row's name.
     A stored row named `""` therefore reads as stop 1 (rule 28), and any other name is unreadable.
   - `Orchestrator._stop` counts the stops the record holds at the work's stage and round
     (`_stops_at`) and adds the next number. A stop after a retry is a new entry with its own alert.
4. **A retry lifts its stop** (`place.py`).
   - `_lifting_retries` collects each `Retried` that names a stop (`Retried.names_a_stop`) when that
     stop is after the end that counts and before the retry. `lifting_retries(entries)` is the public
     form.
   - `_stop_that_shows` skips the stops those retries name.
   - Kept `Replied` entries stay as they are, so the rerun asks again only a delete with no reply.
   - Every other `Retried` after a stop still has no effect, including a Watch and report retry naming a
     stop on work that had not ended. A test covers that case.
5. **The clock restarts** (`place.py`). `_limit_counts_from` also counts lifting retries at the
   arrival's stage and round. `limits.py` is unchanged; it already reads `place.limit_counts_from`.
6. **The act's repeat check** (`retry_the_work.py`). `unstored` for a stop-retry returns None ("stored",
   that is, already done) when the record reads a retry with its key as lifting a stop. That holds even
   when the work has stopped again since, so the answer is never "couldn't check".
7. **Samples, conformance and the secret screen.**
   - `samples.every_kind` now holds a stop numbered 2 at Watch and report and the Warden's retry naming
     it. It replaces the old Make stop, because `tests/record/test_rule_28.py` expects exactly one
     `Stopped`.
   - New conformance point: `_a_retry_at_watch_and_report_naming_no_stop_in_its_place_is_refused`.
   - `_a_secret_is_refused` now screens numbered stops (`_stopped_for` numbers by round).
   - `screened` reports a non-screen refusal (`RefusedReplyError`, `RefusedStuckError`,
     `RefusedRetriedError`) as "isn't refused: it raised <type>". The screen runs before every other
     check in both records, so such a refusal means the entry wasn't screened.
   - Docstrings were updated in `entries`, `place`, `retrying`, `retry_the_work`, `conveyor`,
     `orchestrator/record.py`, `bodies` and `retried_check`.

## Tests

Rule tests and ordinary tests were written before the code they guard. They failed first: 79 failed
before any source change.

New, in `tests/orchestrator/retry_after_the_end/`:

- **`test_the_retry.py`:**
  - The retry lifts the stop and Watch and report reruns, for closed and for cancelled work.
  - With two round branches, the rerun asks only the delete that has no kept reply.
  - Stopped work that isn't ended is refused with today's text, at Make and at Watch and report.
  - Ended work that isn't stopped is refused as CLOSED or CANCELLED.
  - A stop after the retry is numbered "2", shows, alerts, and its own retry lifts it.
  - A Watch and report retry naming a stop on work that hadn't ended has no effect.
  - Two races: losing to the same retry gives stored; losing to the same retry plus a new stop gives
    stored, not couldn't check.
- **`test_the_entries.py`:** the numbered stop's name, refused numbers, and the names a Watch and
  report retry may hold.
- **Rule tests:** `test_rule_25.py` (each delete is named before it is asked, one branch and two),
  `test_rule_21.py` (the clock counts from the retry, a second take does no harm, a later stop is a new
  entry and alerts), `test_rule_11.py` (names the Warden; a client's login retries nothing),
  `test_rule_35.py` (the Warden's stop holds the rerun and no module is asked), `test_rule_23.py` (a
  work name with any secret shape is refused and not repeated; the retry's name comes from the record;
  the record refuses a numbered stop holding a shape).

New elsewhere:

- `tests/record/numbered_stop/test_rule_28.py`: a stored `""` row reads as the first stop, a numbered
  stop is stored under its number and reads back, a wrong name doesn't read, and the database keeps
  both.
- `tests/record/test_retried_check.py`: 7 cases.
- `tests/record/test_conformance.py`:
  - Two broken records: `TakesARetryOfAnyKindOfItsName` and `TakesARetryOfAStopInAnyRound`.
  - One test: `TakesARetryOnlyAtRelease` isn't passed. It gets couldn't check, because the samples'
    retry of a stop is refused before the points run.

### Existing tests changed, and why

- `tests/orchestrator/stuck/test_the_retry.py::test_it_is_refused_at_any_stage_but_release` is now
  `..._or_watch_and_report`. It pinned Release-only `Retried` and its text. Watch and report is dropped
  from its parameters and the text is the new one.
- `tests/record/test_retried.py`: the `REFUSED` text it looks for now names the stop at Watch and
  report. It pinned the Release-only refusal text.
- `tests/record/test_conformance.py`: `TakesARetryOnlyOfAStuckEntry` (the pre-D-144 check) now also
  takes a stop. Without that, the samples' Watch and report retry makes it couldn't check before the
  reply point it exists to fail.
- `tests/record/test_rule_23.py`: a Watch and report `Retried`'s name can hold only a stop's name. The
  test now asserts that putting a secret's shape there is refused when the entry is built (a
  `ValueError`), instead of building it. Every other text is handled as before.

- `tests/record/test_engine.py::test_what_the_database_says_about_a_row_is_not_repeated` took the
  last sample as the stop. The samples' last entry is now the Watch and report retry, so the test
  picks the stop by its kind.
- `tests/orchestrator/accepting/test_ended_work_never_reaches_next_move.py` and
  `tests/release/acceptance/conftest.py`: each helper spread
  `**{"reason": ...}` into the entry it builds. Pyright then reads that dict's `str` as a possible value
  for `Stopped`'s new `int` field `number`. The helper now builds `Stopped` and the other two kinds
  explicitly. The behavior is unchanged.

### Checks run

- `ruff check` / `ruff format`: clean.
- Collected: 11,342 on `origin/main` in this environment (the handoff says 11,340). This branch
  collects 11,434, so +92, all of them new tests. The parameterized stuck test above lost one case.
- Full `pytest` locally with
  `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_522`. Every failure or error
  left is the host's `pg_hba` refusing role logins (`fe_sendauth: no password supplied`). That covers
  the record, migrations, rule 29, health, `instance/web` routes, and the PostgreSQL legs of
  `test_retried.py`, `test_rule_23.py`, `numbered_stop/test_rule_28.py` and
  `test_conformance.py::test_the_real_record_meets_the_contract`.
  - The `tests/checks/test_make_check.py` failures in the serial full run pass when run alone. They
    only failed with `SDS_TEST_DATABASE` set in the same run.
  - CI is the proof for all of these.
- `code-standards risk`: `normal`, so no `vendor-review`.
- `/code-review` (medium) gave 3 nits:
  - Adopted: name the refusal's type in `screened`.
  - Declined: "a lifted name can hide a stop before the end". Stops are numbered over every stop at
    their place, so a name never repeats there.
  - Declined: "`retries[-1]` may not be latest". Ordinary retries are at Release and lifting ones at
    Watch and report, so they never mix at one arrival.
- `make check`: see Proof. Pyright caught three typing gaps on the way, now fixed.

## Rules followed

- **5 (the flow runs one way).** The rerun stays at Watch and report, in the same round. Nothing
  moves back.
- **6 (every stage accounted for).** The rerun ends in Watch and report's one line, naming each
  branch (`test_the_rerun_asks_again_only_the_delete_with_no_kept_reply`).
- **21 (never waits silently; retry safe).** The clock counts from the retry. A second take is refused
  and adds nothing. A stop after the retry is a new entry with its own alert. A race is answered from
  the record.
- **25 (a delete says what it deletes first).** The rerun asks only deletes whose kept `Called` names
  that one branch, recorded before the module is asked (`test_rule_25.py`).
- **30 (outside input checked).** The retry's name is read from the record, never from the arrival.
  The arrival's fields are checked as before.
- **9, 10, 16, 27, 34, 36, 18, 37.** Not touched: no rollout, acceptance, by-hand step, fingerprint,
  Make, hold or hosting path changes. The budget is still skipped for ended work.
- **11 (record names who acted).** The `Retried` names the Warden the token checker names. A client's
  login retries nothing.
- **28 (only adds).** The retry is a new entry. A stop after it is a new entry under the next number.
  Stored `""` stop rows read unchanged, with no migration.
- **23 (secrets).** A secret's shape in the work name is refused and not repeated. A stop's name holds
  only digits. The record screens numbered stops.
- **35 (the Warden's stop).** It is still asked before the rerun, holds it, and adds nothing.

## Build qualities

1. **One home.** `RETRY_NAMES` says what a retry names. `stop_name` and `stop_number` are the one
   place for a stop's name. `lifting_retries` is used by `Place` and by the act.
2. **Couldn't check isn't fine.** The act's repeat check gives stored only when the record shows the
   lift. Otherwise it answers through `may`, as before. The conformance check gives couldn't check for a
   record that refuses valid samples.
3. **Small parts.** Each new function does one thing.
4. **Contract checked.** The record's retry check enforces `RETRY_NAMES`. Conformance points and broken
   records prove it.
5. **Tests prove behavior.** They are end to end on the conveyor with Watch and report's own stage.
6. **Nothing dead.** No unused code was added.
7. **Docs match the code.** Every docstring listed above is updated. `record/errors.py`'s
   `RefusedRetriedError` docstring still says Release only; see Concerns.
8. **Standards checked by machine.** `make check` runs ruff, pyright and the rule checks.

## Standards followed

- **Code Brain 5:** entries hold only ids, numbers and fixed text. The stop's name is a number, and no
  reason carries what arrived.
- **Code Brain 4:** no exception is swallowed. `screened` names the refusal's type as the point's
  problem.
- **Code Brain 3:** no log lines were added.
- **linting-formatting:** ruff is clean. **ci-gate:** `make check`, with CI as the proof.
  **testing-strategy:** rule tests come first, ordinary tests cover the edges, and there are no skips or
  marks.

## Proof

- **CI run `48854895604`** (PR #164, head `1b40a7d`): success. `tests: passed (11434 tests
  collected, 11434 passed)`, `all checks: passed`. That is 11,342 on `origin/main` in this
  environment, plus 92 new tests.
- Earlier CI run `48851058993` (head `9b718d5`) failed on 2 tests:
  - `tests/record/test_engine.py` took the last sample as the stop, and the last sample is now the
    retry.
  - `test_make_check` failed as a knock-on of that same failure in its nested run.
  - Both are fixed in `1b40a7d`. Run `48848536455` was cancelled when a newer commit replaced it.
- **Local `make check`**:
  - lint, format, types, areas, words, secrets, secret files, pins and exception text all pass.
  - tests fail only on this host's `pg_hba` refusing role logins (`fe_sendauth`).
- After this report's own commit, CI runs once more on a docs-only change.

## Concerns and follow-ups

- `src/sds/record/errors.py`: the `RefusedRetriedError` docstring still describes the Release-only
  refusal. It is outside the files the handoff lists, so I left it. It's a docstring-only follow-up.
- `samples.every_kind` lost its Make stop. Its only stop is now the numbered Watch and report one,
  because the existing rule 28 test needs exactly one `Stopped`. Conformance still screens a first stop
  (`_stopped_for` round 1).
- The second close (D-153's other half) isn't built. Today a close of closed work stopped at Watch and
  report is still refused as CLOSED.
- Leftover throwaway files: `/tmp/w522-full.txt`, `/tmp/w522-make.txt`, `/tmp/w522-ids-*.txt` and
  `/tmp/w522-main/` (an archive copy of `origin/main` used to compare collected test ids). My
  `rm -rf` was denied by the sandbox; they are safe to delete.
- The test database `sds_test_hq_w_522` is dropped (see below).
