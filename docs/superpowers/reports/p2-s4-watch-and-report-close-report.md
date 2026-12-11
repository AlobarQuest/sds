Outcome: done

# Report: the Warden's close, a client's cancel, and stopped work reach Watch and report (step 4; D-148, D-150; piece C)

Worker W-519. Branch `hq/p2-s4-watch-and-report-close`, from `origin/main` `23b0a40`. `origin/main` hadn't moved
when I pushed, so there was nothing to merge.

## What I built

1. **Closed or cancelled work at Make or later moves to Watch and report.** The new
   `next_move.after_the_end(place, lined)` gives a `MoveTo(Watch and report)`. Its `accounts_for` holds each stage
   strictly after the stage of the counted `Closed` or `Cancelled` and before Watch and report. Its `because` is fixed:
   "the Warden closed the work" or "the client cancelled the work". The conveyor's new `_after_the_end` adds those
   lines through the existing `_account_for`: fixed text, by the instance, in the work's round. Then it adds the move.
   Watch and report then runs as built and deletes the round branches.
   - A stage that already holds a line in the round is skipped (`lined`). A budget stop after Make failed already
     added Verify's "nothing was needed" line, and the record would refuse a second, different line at that key. This
     also makes a retry safe (rule 21): a step that failed after some lines adds only the rest.
   - Work that raced to Release after a cancel at Verify is a case already in the tests. Release gets the "nothing was
     needed" line, and Release's stage never runs.
2. **The stage where the work stood keeps only its `Closed` or `Cancelled`.** No line is added there. **D-151 is still
   open:** option B would add a "nothing was needed" line at that stage in a later piece. Nothing here blocks that,
   since the stage holds no line today.
3. **Before Make, a close or a cancel still ends the work at once.** The new `Place.ends_at_once` decides this from
   the ended entry's stage, using `place.FROM_MAKE`. Such work gets no later lines, never moves, and is never past a
   limit.
4. **A counted `Closed` lifts earlier stops** (`place.py`).
   - `_ended` counts a close that comes after the first stop when that stop is at Make or later.
   - `Place.stopped` is now the first stop after the counted close, or the first stop when no close counts. So a stop
     after the close still shows.
   - A cancel after a stop still has no effect. A stop after a counted cancel shows too.
   - Review fix: a close after a stop *before* Make still has no effect, matching item 5's refusal. It would only reach
     the record through a race, and counting it would grant a close that `refusal_to_close` refuses.
     `test_closing.py::test_a_close_after_a_stop_has_no_effect` is therefore unchanged.
5. **The Warden may close stopped work that reached Make** (`closing.py`), Watch and report included. The close
   leaves the work at Watch and report, and the next step runs the stage again.
   - Stopped work before Make is still refused by name. The text is now "closing work stopped before Make isn't built
     yet".
   - Finished work is still refused as finished even if a stop came after it (review fix).
   - Review fix: the conveyor's `is_overspent` check ran at every stage. A work stopped at Make for overspending would
     have stopped again at Watch and report after the close, and its branches would never be deleted.
   - The budget isn't asked for closed or cancelled work, which runs only Watch and report and asks no model. The test
     is `test_closing_stopped_work.py`, case "a model overspent, at Make", which failed before the fix.
6. **The Warden's stop holds the deletes.** The ended-work path runs after `read_stop`. It is held at the stage where
   the work stands, and again at Watch and report. Nothing is added while the stop is on.
7. **Watch and report's limit counts for closed or cancelled work** (`limits.py`). `past` returns None for ended work
   only while it isn't at Watch and report. A delete that couldn't check after the tries therefore alerts past the
   limit.
8. See "Item 8's answer" below.
9. **Docstrings updated:**
   - `next_move`, `conveyor`, `place.Place`, `closing`, `limits`, `close_the_work`, `not_deployed`, and
     `watch_and_report.branches`.
   - `sds/orchestrator/__init__.py`'s package docstring. It is inside `src/sds/orchestrator/` but not on the
     handoff's file list. It said "closing stopped work isn't built" and "Closed work goes no further", which are no
     longer true (build quality 7).
   - `waiting.py` needed no change. Closed or cancelled work is never waiting at Release, and nothing there reads a
     stop that a close lifted differently.
10. **Merged but not deployed still reads right.** `merged_but_not_deployed` read Release's write through a `Given`
    built from the work's current place. After the move, that `Given` is at Watch and report, and `Given.replies()`
    only sees that stage's replies. It now builds the `Given` at the close's stage and round with
    `replace(place, ...)`. The new test is
    `tests/release/not_deployed/test_merged_but_not_deployed.py::test_a_merge_then_a_close_at_release_moved_on_to_watch_and_report_is_still_merged`.

## Item 8's answer

The deletes need no footprint. `watch_and_report.branches.deleted` reads only `Given.round_branches()`, which comes
from the record's `Made` entries and `round_branch`, and the GitHub module. The footprint Release part is used only by
`read_again`, as the running-commit read's address.

This holds for every ending: closed, cancelled, and stopped work, and the endings piece B joined. So an unreadable
part now holds back only the running-commit read:

- `_needs_the_release_part` at Watch and report now also asks the new `branches.deletes_answered(given)`.
- The part is read only once every branch's delete has its answer.
- New test: `test_the_release_part.py::test_a_part_that_cant_be_read_holds_back_the_read_and_never_the_deletes`.
  The reader raises, the delete is still placed and answered, and then the read is refused by name with nothing
  added.

## Tests and checks

- New tests, all written before the code and failing first: 36 failed, 35 passed. Then the overspent case was added
  and failed before its fix.
  - `tests/orchestrator/ended_after_make/`: `test_rule_6.py`, `test_rule_21.py`, `test_rule_25.py`,
    `test_rule_35.py`, `test_before_make.py`, `test_stops_and_the_close.py`, and a `conftest.py`.
  - `tests/orchestrator/close/test_closing_stopped_work.py`: D-150, for rule 37's attempts at Make and at Verify, an
    overspent model at Make, the record's secret refusal at Verify, a stop at Watch and report, and stops before Make
    refused by name.
  - One test each in `test_merged_but_not_deployed.py` and `test_the_release_part.py`.
  - Two in `test_closing.py`: stopped at Make may be closed; finished-then-stopped is refused as finished.
- Orchestrator, release, and watch-and-report tests: 2732 passed. The 1 error is the PostgreSQL fixture without
  `SDS_TEST_DATABASE`.
- Collected: **11,246**, up from 11,196 at `23b0a40`, so +50, all new tests. Two parameter cases moved out of
  `test_ended_work_is_answered_before_next_move_is_asked` into a new test with two cases, so the count is unchanged
  by that.
- `make check` with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_519`:
  - lint, format, types, areas, words, secrets, secret files, pins, and exception text all passed.
  - tests failed, only on host-bound cases:
    - Every error and failure is `fe_sendauth: no password supplied`: the record tests that log in as their own
      roles. They span `tests/record/*`, `tests/instance/web/*`, `tests/intake/*`, `tests/decide/*`, and
      `tests/orchestrator/cancel/test_with_the_login_checker.py`.
    - `tests/instance/web/test_health.py` gives couldn't check, on the same database.
    - The clean-tree test re-runs those tests. This is the host's `pg_hba`, not this change; CI is the proof.
- `code-standards risk`: **normal**, so no vendor review.
- `/code-review`:
  - The first run resolved the wrong base, since there is no local `main`. Its findings were in files this branch
    doesn't touch; I set them aside.
  - The second run used `origin/main...HEAD` and found 1 important and 4 nits. I fixed the important one in part (the
    overspent case, below under concerns) and fixed 2 nits: the close after a pre-Make stop, and finished-then-stopped
    work. I left 2 nits, listed under concerns.

## Proof

- First CI run, 48813836892: `tests: failed (11246 tests collected, 11244 passed: ...)`. It failed
  `test_with_the_login_checker.py::test_a_cancel_is_stored_in_the_postgresql_record`, which still expected CANCELLED
  at Make, and the clean-tree test that re-runs it. Fixed in the next commit.
- CI run **48814953601** on `1a98b1d`: success. `tests: passed (11246 tests collected, 11246 passed: ...)` and
  `all checks: passed`. This commit changes only this report.

## Existing tests changed, and why

Each changed only to expect the new behavior.

- `tests/orchestrator/test_cancelling.py`:
  - `test_a_cancel_stops_the_work_where_it_stands` → `test_a_cancel_at_make_moves_the_work_on_and_make_never_runs`.
    A cancel at Make now moves to Watch and report (D-148).
  - `test_a_move_to_release_after_a_cancel_lost_the_race`: the step is now MOVED to Watch and report, and Release
    gets a "nothing was needed" line. Release still never runs.
  - `test_a_stop_after_a_cancel_lost_the_race` → `test_a_stop_after_a_cancel_still_shows`. A stop after the cancel
    now shows (item 4).
- `tests/orchestrator/test_rule_5.py::test_rule_5_a_cancel_never_moves_the_work_backward`: Make and Verify now finish
  at Watch and report, the only new visit. Propose and Decide are unchanged.
- `tests/orchestrator/close/test_closing_stuck_work.py::test_the_conveyor_answers_closed_stuck_work_as_closed_and_adds_nothing`
  → `..._moves_closed_stuck_work_to_watch_and_report_with_no_line_at_release`. The only entry added is the move, and
  Release keeps only its close.
- `tests/orchestrator/test_closing.py`:
  - `test_stopped_work_is_refused_as_not_built_yet` → `test_work_stopped_before_make_is_refused_as_not_built_yet`: at
    Decide, with the new text.
  - `test_stuck_and_stopped_work_is_refused_as_stopped` → `test_stuck_and_stopped_work_may_be_closed` (D-150).
- `tests/orchestrator/waiting/test_who_may_act.py::test_an_ended_or_stopped_place_keeps_its_refusal_ahead_of_waiting`:
  the close's refusal for stopped work at Release is now None (D-150).
- `tests/orchestrator/accepting/test_ended_work_never_reaches_next_move.py`: CANCELLED and CLOSED at Verify moved
  out of `ENDED` into `test_work_cancelled_or_closed_at_verify_moves_on_before_next_move_is_asked`. They move on, and
  `next_move` is still never asked.
- `tests/orchestrator/cancel/test_cancel_my_work.py`:
  - `test_a_cancel_is_stored_where_the_work_stands_and_the_work_stops` → `..._and_the_work_ends`: Make now gives
    MOVED.
  - `test_a_cancel_at_verify_waiting_for_acceptance_is_stored`: the run now finishes, and Release is still never
    visited.
  - `test_a_cancel_that_wins_the_race_to_release_stops_the_work` → `..._ends_the_work`: MOVED to Watch and report.
- `tests/orchestrator/cancel/test_with_the_login_checker.py::test_a_cancel_is_stored_in_the_postgresql_record`:
  after a cancel at Make, the next step is now MOVED, and the record's last entry is the move to Watch and report.
  It needs PostgreSQL with role logins, so it couldn't run on this host. The first CI run (48813836892) caught it,
  and it is the only test that run failed apart from the clean-tree test that re-runs it.
- `tests/orchestrator/not_accepted/test_a_cancel.py::test_a_cancel_before_the_work_ends_counts`: it now finishes, and
  Release's line names the cancel.
- `tests/orchestrator/stuck/test_the_conveyor.py::test_a_close_after_it_takes_effect`: the step is now MOVED to Watch
  and report.
- `tests/orchestrator/retry/test_retry_the_work.py::test_a_retry_that_loses_the_race_to_a_close_is_refused_and_kept_with_no_effect`:
  the last step is now MOVED to Watch and report.
- `tests/orchestrator/watch_and_report/test_the_release_part.py::test_work_release_deployed_with_no_reader_joined_is_refused_and_adds_nothing`
  → `..._deletes_then_is_refused_and_adds_nothing`. This follows from item 8: the delete runs first, and the refusal
  comes at the read.
- `tests/orchestrator/watch_and_report/conftest.py`: `Watching.run_to(stage)` is added as a helper, and
  `run_to_watch_and_report` now calls it. No test's behavior changes.

## Files changed

- **Source:**
  - `src/sds/orchestrator/`: `place.py`, `next_move.py`, `conveyor.py`, `closing.py`, `limits.py`,
    `close_the_work.py` (docstring), and `__init__.py` (docstring).
  - `src/sds/watch_and_report/branches.py`: adds `deletes_answered`.
  - `src/sds/release/not_deployed.py`.
- **Tests:** as listed above, plus the new files.
- **Report:** this file.

## Self-review

- One home for each fact:
  - `FROM_MAKE` in `place.py` is used by `ends_at_once`, `_ended`, and `closing`.
  - The two reasons live in `next_move` and are reused by `StepKind.CANCELLED` and `StepKind.CLOSED`.
  - The cause of a line moved into one `_because` helper.
- `_after_the_end` uses `assert then.because is not None` to narrow a type `after_the_end` always sets. The conveyor
  already uses the same pattern (`_stuck`, `_release_part`).
- No new entry kind, migration, setting, or dependency. No log lines.

## Concerns

- **A stop after a counted close or cancel has no way out.** The handoff says that stop "still shows". But
  `refusal_to_close` refuses such work as closed or cancelled, and a retry refuses ended work. So work stopped at
  Watch and report after a close or a cancel stays stopped, and its branches stay.
  - I fixed the one cause I found where the stop would always happen (overspent at Make).
  - Others remain: an entry at Watch and report refused for a secret's shape, or a stop that races the close.
  - The model doesn't say what follows. This is a question for HQ, perhaps alongside D-151.
- **D-151 (open):** the stage where the work stood holds only its `Closed` or `Cancelled`, so rule 6's "never skipped"
  rests on that entry until D-151 decides.
- **Left from review (nits):**
  - At Watch and report, `deleted(given)` runs twice per step: once in `deletes_answered`, once in the stage. It's
    harmless and the same code path, but it's repeated work.
  - Older than this change: during Watch and report's wait, a deployed work's footprint part is still read each step
    once the deletes are answered. A failing read gives a refusal during a wait that should be quiet.
- **Host:** the PostgreSQL tests that log in as their own roles can't run here (`fe_sendauth`). CI is the proof for
  them.

## Follow-ups

- D-151 option B: a "nothing was needed" line at the stage where closed or cancelled work stood, with the close or
  the cancel as its reason. It would go through `after_the_end`'s `accounts_for`, minus the `lined` stages.
- A model answer for a stop that comes after a counted close or cancel (concern 1).
- Read the footprint part at Watch and report only once the read's wait is over.

## Rules followed

- **5 (the flow runs one way):** ended work moves only forward, to Watch and report. `test_rule_5.py` shows the only
  new visit is Watch and report.
- **6 (every stage accounted for):** each stage strictly after where the work stood gets a "nothing was needed" line
  (`ended_after_make/test_rule_6.py`). Watch and report gives its own line. The stage where the work stood holds its
  close or cancel (D-151 open).
- **21 (never waits silently; a retry is safe):** Watch and report's limit counts for ended work. A delete that
  couldn't check after the tries alerts past it. A step that failed mid-way is run again without a duplicate line, and
  finished work runs again with nothing added (`ended_after_make/test_rule_21.py`). A close re-runs Watch and report
  for work stopped there.
- **25 (a module acts only on what the work names; a delete says what it deletes first):** the delete call names
  exactly the round branch in `may_act_on` and `may_delete`, and is recorded before GitHub is asked
  (`ended_after_make/test_rule_25.py`).
- **30 (check what arrives from outside):** unchanged. Replies are still read strictly by Watch and report's own code.
- **9, 10, 16, 27, 34, 36:** don't apply. Nothing here changes Verify's checks, acceptance, Release's candidate, a
  rollback, or a step done by hand.
- **11 (the record names who acted):** the lines and the move are by the instance. The close is by the Warden and the
  cancel by the client.
- **28 (only adds):** only `StageLine` and `Moved` entries are added. Nothing is edited or removed.
- **37 (a model's budget):** a budget stop after Make can be closed. Closed or cancelled work asks no model, so the
  budget isn't asked for it, and an overspent work's close reaches the deletes. Verify's line from a budget stop stays
  the only one.
- **18 (no full hosting credential):** doesn't apply. No landlord call.
- **23 (secrets):** the lines hold only fixed text. The record's secret refusal is a tested stop that can be closed.
- **35 (the Warden's stop outranks everything):** the move, its lines, and the deletes are all held while it's on
  (`ended_after_make/test_rule_35.py`).

## Build qualities

1. **One home:** `FROM_MAKE`, the two reasons (shared with `StepKind`), `_because`, and `deletes_answered` are each
   defined once and reused.
2. **Couldn't check isn't fine:** a delete that couldn't check still raises by name and alerts past the limit.
   `merged_but_not_deployed` still gives None for couldn't check.
3. **One part, one job:** `after_the_end` says where ended work moves, the conveyor's `_after_the_end` acts on it, and
   `place` reads the record.
4. **Stated contracts:** `after_the_end` raises `ValueError` for work it doesn't cover. `MoveTo` is unchanged.
5. **Tests prove behavior, and they run:** 50 new tests, written before the code, plus the overspent case that failed
   before its fix.
6. **Nothing dead stays:** the old `stopped` reading and the "isn't built yet" text for stops after Make are removed.
7. **Documents say what the code does:** the docstrings listed under item 9 are updated.
8. **Checked by machine:** not changed.

## Standards followed

- **Code Brain 5 (BLOCK, no secrets in logs or echoes):** the new lines hold only fixed text and the round. No reply
  text reaches a line. The secret-refusal stop is tested.
- **Code Brain 4 (BLOCK, never swallow an exception):** nothing is caught. Couldn't check from the deletes still
  raises (`StageRaisedError` from `CouldntCheckError`). `deletes_answered` runs under `_as_the_stage`, so a raise
  there is the stage's raise.
- **Code Brain 3 (BLOCK, structured logs):** no log line is added.
- **Roads:**
  - `linting-formatting`: ruff check and format are clean.
  - `ci-gate`: `make check` is unchanged, and CI is the proof.
  - `testing-strategy`: behavior is tested through the conveyor and the close path, with no mocks of the code under
    test.
- **No exception-text matching:** the tests match on exception types (`StageRaisedError`, `CouldntCheckError`,
  `OSError`).
