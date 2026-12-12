Outcome: done

# Report: the client cancels held work from the hold (D-156 change 2; piece H4a)

Branch `hq/p2-s4-cancel-from-hold`, base `cae7eee` (sds #180). Worker W-538.

## What I built

1. **When Release has started, per hold** (`src/sds/orchestrator/place.py`). The new
   `_release_started(entries)` is the one home for this test. It is true when the work moved into
   Release or a later stage (`entries.FROM_RELEASE`) in a round after its last `Held` round. For
   work never held, the last held round is 0, so any such move counts, as before. `Place.release_started`
   uses it. So does `_cancel_counts`, on the entries before the cancel, and `_ended` reads a cancel
   through `_cancel_counts`. The old `_starts_release` is gone. Held work hasn't started Release
   from the hold until the retry's `Moved` into Release, and then it has.
2. **The entry** (`src/sds/orchestrator/entries.py`). `Cancelled` now refuses only `Stage.RELEASE`.
   The entry can't see the record, so the held condition sits where the record checks an entry
   against the work's entries. That is the new `src/sds/record/cancelled_check.py`
   (`refusal_of_cancelled`): a `Cancelled` at Watch and report is taken only when the record holds
   a `Held` at its work, stage and round, and no `Lifted` there. It raises the new
   `RefusedCancelledError` (`src/sds/record/errors.py`). `PostgresRecord.add`
   (`src/sds/record/postgres_record.py`) and the in-memory test record call the check. Two new
   conformance points in `src/sds/record/conformance.py` check it: a cancel of work not held is
   refused without repeating its account, and a cancel from the hold is taken. The `Record`
   protocol docstring (`src/sds/orchestrator/record.py`) states the check. There is no migration
   and no storage change. `Cancelled.too_late` is replaced by the module constant `FROM_RELEASE`,
   which only `place.py` reads now.
3. **The refusal.** `refusal_to_cancel` is unchanged in code. It reads `place.release_started`,
   which is now item 1's test. The order is unchanged. House-rule work is still `A_HOUSE_RULE` and
   unapproved happened-work is still `NOT_APPROVED_AT_DECIDE`.
4. **After the cancel.** No conveyor change was needed.
   - Cancelled held work waits at `CHANGE_HELD` until the lift. After the lift it takes D-152's
     ended path: Watch and report deletes the round branch, writes its line, and the work finishes.
   - A cancel at Make of round 2, after the lift, ends the work the way a cancel after Make does
     (D-148). Verify and Release of round 2 get "nothing was needed" lines, and Watch and report of
     round 2 deletes the round branches.
5. **The cancel's account.** `account_of` already took Watch and report: for held work it names the
   revert commit the app runs (`READ`), and `check_account` accepts it, since the stage is in
   `FROM_MAKE`. No change to `stage_account.py`. Watch and report gets one line in the held round.
6. **Documents.** I updated these docstrings: `cancelling.py` (module), `cancel_my_work.py`
   (module), `Place` (`release_started`, `cancelled`), `_ended`, `Cancelled`, and the `Record`
   protocol. I also updated the test docstrings that said the client's cancel of held work is
   refused: `tests/orchestrator/lift_ended/conftest.py`, `tests/orchestrator/lift/test_lift_the_hold.py`
   (`CancelledBefore`), and `tests/orchestrator/watch_and_report/test_the_revert.py`.

**The route.** No code in `src/` calls `cancel_my_work`; only tests do. No web route for the
client's cancel exists yet. So the "route" test is the path itself:
`test_the_revert.py::test_the_clients_cancel_of_held_work_is_kept_and_the_work_stays_held` and the
end-to-end test both assert that `cancel_my_work` answers `STORED` (a written cancel) for held work.

## Tests and checks

**Tests first.** I wrote the tests, then added the record check module so that they could import.
With `place.py`, `entries.py` and the docstrings still at the base, I ran the new tests: 33 failed
and 5 errored. Every rule test that proves the new behavior failed there:

- Rule 7: the cancel adds only a `Cancelled`.
- Rule 8: the house-rule refusal, before and after the lift. At the base the answer was
  `RELEASE_STARTED`, not `A_HOUSE_RULE`.
- Rules 5/36: the two "never back to Decide or round again" tests.
- Rule 21: sent twice, and the steps after the cancel.
- Rules 28, 35 and 6.
- The place, entry and record-check tests, the two end-to-end tests, and the rewritten revert test.

Two rule tests passed at the base, because they guard behavior that already held:
`test_rule_7_the_warden_cant_cancel_held_work_through_the_clients_path` and
`test_rule_5_once_the_retrys_release_starts_the_cancel_is_refused`.

New tests:

- `tests/orchestrator/cancel_held/`:
  - `conftest.py`, which reuses the lift's held work. `held_work(approval)` moved into
    `tests/orchestrator/lift/conftest.py` so that both directories build held work one way.
  - `test_rule_5.py`, `test_rule_6.py`, `test_rule_7.py`, `test_rule_8.py`, `test_rule_21.py`,
    `test_rule_28.py`, `test_rule_35.py`, `test_rule_36.py`.
  - `test_place.py`: never held, held, lifted at Make, Verify and Release of the new round, two
    holds using the last, a lost-race cancel followed by a cancel from the hold, and a close before
    a cancel from the hold.
  - `test_the_entry.py`.
- `tests/orchestrator/watch_and_report/test_the_cancel_from_the_hold.py`, beside
  `test_the_lift.py`. It runs two flows end to end:
  - A failed health read, the revert, the hold, the client's cancel, `CHANGE_HELD` until the lift,
    the lift, then the ended run: branch deleted, `FINISHED`, and no move to Make.
  - The hold, the lift, a cancel at Make of round 2, then `FINISHED` with Watch and report of
    round 2 deleting the round branches.
- `tests/record/test_cancelled_check.py`, plus five broken records in
  `tests/record/test_conformance.py`.

**Tests that pinned the old behavior and changed:**

- `tests/orchestrator/watch_and_report/test_the_revert.py::test_the_clients_cancel_of_held_work_is_refused_and_adds_nothing`
  pinned `RELEASE_STARTED` for held work. It is now
  `..._is_kept_and_the_work_stays_held`, because D-156 lets the client cancel from the hold.
- `tests/orchestrator/test_cancelling.py::test_a_cancel_is_never_at_release_or_after_it`, with
  Release and Watch and report as parameters, pinned that no `Cancelled` is built at Watch and
  report. It is now `test_a_cancel_is_never_at_release`, with no parameter (−1 test). The record's
  refusal at Watch and report is tested in the new files.
- `tests/orchestrator/test_rule_5.py::test_rule_5_no_cancel_once_release_has_started[...]` built a
  `Cancelled` at Watch and report and expected it to raise. The refusal assertion stays for both
  stages. The build assertion moved into two new tests: `test_rule_5_no_cancel_is_built_at_release`,
  and `test_rule_5_the_record_keeps_no_cancel_at_watch_and_report_of_work_not_held` (+2 tests).

**Collected count.** 12477 at the base and 12538 now (+61). The rise is the new tests, less the one
parameter removed. No test is skipped or marked.

**Database-backed fixture tests**, with `SDS_TEST_DATABASE` set to my own database,
`sds_test_hq_w_538`, over `tests/decide tests/record tests/instance tests/watch_and_report
tests/orchestrator`:

| Tree | Failed | Passed | Errors |
|---|---|---|---|
| Base `cae7eee` (a throwaway detached worktree in `/tmp`, since removed) | 14 | 4188 | 1054 |
| This branch | 14 | 4247 | 1054 |

The failures and errors are the same set on both trees. Every one is `fe_sendauth: no password
supplied`: the host's `pg_hba` trusts only `devon` over TCP, and these tests log in as their own
roles. They include `tests/record/test_conformance.py::test_the_real_record_meets_the_contract`,
which runs the new conformance points against PostgreSQL, and
`tests/orchestrator/cancel/test_with_the_login_checker.py`. CI is the proof for those. None of the
failures or errors is a fixture setup error.

**Other checks:**

- `make check`, run locally on the committed tree with `SDS_TEST_DATABASE` set:
  - Every check but tests passed: areas, words, secrets, secret files, pins, exception text and
    recorded failures.
  - Tests failed only on the host's `fe_sendauth` database logins, as the base does.
  - The first run, and the first CI run, also failed `tests/checks/test_recorded_failures.py`. A
    test named `test_rule_36_...` sat in `test_rule_5.py`, against the rule-test naming rule. I
    moved it into `tests/orchestrator/cancel_held/test_rule_36.py`.
  - CI `make check` passed after the move, on run 48955787459 at commit `4efbb53`, which is the code this report describes.
- `ruff format` and `ruff check`: clean.
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium) gave three nits:
  1. The `_ended` docstring overstated the rule ("only when held after it"). I reworded it to say
     what the code does.
  2. A cancel from the hold after the Warden's close. The record keeps it, and it has no effect:
     the close came first. I added a place test that proves this, and `refusal_to_cancel` refuses
     it as `CLOSED` before any add.
  3. A `Moved` into Release in the held round, recorded after the `Held`, would be ignored. I left
     this unchanged. The conveyor never writes that order: in a round, Release comes before Watch
     and report, and the next round starts at Make.

## Files changed

- `src/sds/orchestrator/place.py`, `entries.py`, `cancelling.py` (docstring only),
  `cancel_my_work.py` (docstring only), `record.py` (protocol docstring only).
- `src/sds/record/cancelled_check.py` (new), `errors.py`, `postgres_record.py`, `conformance.py`.
  These are the record's entry check in Python, as item 2 allows.
- `stage_account.py` is unchanged.
- Tests: `tests/orchestrator/cancel_held/*` (new),
  `tests/orchestrator/watch_and_report/test_the_cancel_from_the_hold.py` (new),
  `tests/record/test_cancelled_check.py` (new), `tests/orchestrator/conftest.py` (the in-memory
  record's check), `tests/orchestrator/lift/conftest.py` (`held_work`),
  `tests/orchestrator/lift/test_lift_the_hold.py` and `tests/orchestrator/lift_ended/conftest.py`
  (docstrings), `tests/orchestrator/watch_and_report/test_the_revert.py`,
  `tests/orchestrator/test_cancelling.py`, `tests/orchestrator/test_rule_5.py`,
  `tests/record/test_conformance.py`.
- This report.

## Self-review

- **Build quality 1.** One function, `_release_started`, holds the "Release has started" fact for
  the refusal, `release_started`, `_cancel_counts` and `_ended`. The record's held check is a
  separate fact: whether a cancel may be kept at Watch and report. It has its own home and is
  checked by conformance.
- **Work never held** reads as before. The base's place, cancel and rule 5 tests still pass
  unchanged, apart from the two that built a cancel at Watch and report.
- **A record holding a lost-race cancel** at Verify, and then a hold: a cancel from the hold
  counts, because the client's say opens again under D-156. This is tested and documented in
  `_ended`.

## Concerns

1. **There is a gap between the lift and the conveyor's move to Make.** The Warden has lifted the
   hold, but the work still stands at Watch and report in the held round. In that gap,
   `refusal_to_cancel` allows a cancel, because Release hasn't started under item 1. The record
   then refuses it under item 2, because the round has a `Lifted`. The client gets couldn't check,
   naming `RefusedCancelledError`, and nothing is added. A retry once the work is at Make is taken.
   This is tested in
   `test_rule_21_a_cancel_after_the_lift_before_the_move_is_taken_when_sent_again_at_make` and
   stated in `cancel_my_work`'s docstring. It is honest (rule 21, build quality 2), but it is not a
   named refusal. A named refusal would need `refusal_to_cancel` to read the lift, which item 3
   kept unchanged. HQ may want a refusal like `CantCancel.HOLD_LIFTED`, or an answer that says to
   retry.
2. **This handoff left one place unsaid.** It names "the record's entry check in Python" without
   naming its files. I took that to mean `src/sds/record/{cancelled_check,errors,postgres_record,conformance}.py`
   and the `Record` protocol docstring. None is a migration or a storage change.
3. **No web route calls `cancel_my_work` yet.** The route test is therefore the path's own answer.

## Rules followed

- **1:** The cancel isn't a change; it adds no decision. Nothing at Decide changes.
- **2:** No act of SDS's is added. The cancel is the client's act, and the conveyor runs only what
  it ran before.
- **5:** A cancel never sends work back to Decide or round again. Two tests show this: from the
  hold, the moves after the cancel are none; after the lift, they are only Watch and report of
  round 2. Once the retry's Release starts, the cancel is refused as `RELEASE_STARTED`.
- **6:** The cancel at Watch and report is that stage's account, naming the revert commit. Watch
  and report gets one line in the held round. A cancel at Make of round 2 is Make's account, and
  Make gets no line.
- **7:** The cancel adds only a `Cancelled`, by a person at the client. A Warden's login through
  the client's path is couldn't check and adds nothing.
- **8:** Held work a house rule approved is refused as `A_HOUSE_RULE`, before and after the lift.
- **9:** The rolled-back change stays rolled back. The cancel only ends the work.
- **10:** Not touched. A cancel adds no acceptance.
- **11:** The `Cancelled` names the person the token checker names. The `Lifted` stays the
  Warden's.
- **18:** Not touched. No hosting credential is involved.
- **21:** A cancel sent twice writes one `Cancelled`, and the second is `CANCELLED`. Steps after
  the cancel while held write nothing and place nothing. A cancel lost in the lift gap is safe to
  send again.
- **23:** No answer, refusal or record error repeats the token, the work's name or the account. A
  conformance point checks that the refusal doesn't repeat the account.
- **24:** Not touched.
- **25:** The ended run's branch deletes are unchanged, and the run names what it deletes (D-152).
  Tests check that the round branch is deleted once.
- **27:** Not touched.
- **28:** `Held`, `Cancelled` and `Lifted` all stay, and every act leaves the earlier entries as
  they were. A refused cancel adds nothing.
- **30:** The cancel's fields and token are checked as before (`one_act`). The record checks a
  cancel at Watch and report against what it holds.
- **31:** No approval is added or recorded.
- **35:** With the Warden's stop on, the steps after a cancel from the hold, or after the lift,
  answer `HELD` and add and place nothing. Once the stop is clear, the work ends.
- **36:** Cancelled held work waits held until the Warden lifts the hold, and is never tried
  again (`test_rule_36.py`).

## Build qualities

1. One home for "Release has started" (`_release_started`), and one for the record's held-cancel
   check (`cancelled_check.py`).
2. A cancel lost in the lift gap is couldn't check, never stored and never "fine".
3. Each new part does one job: `_release_started`, `refusal_of_cancelled`.
4. The record's contract states the new check in the `Record` docstring, and `check_record` checks
   it with two points and five broken records.
5. The tests prove behavior end to end and run. None is skipped.
6. `_starts_release` and `Cancelled.too_late` are removed. Nothing dead stays.
7. Every docstring that said a cancel ends at Release start, or that held work can't be cancelled,
   now says what the code does.
8. `make check` and the conformance check are the machine checks.

## Standards followed

- **Code Brain 5 (BLOCK, secrets):** `Cancelled` and `RefusedCancelledError` carry no token,
  credential or body. The refusal names the entry by kind and place only (`WORK_ROWS.about`).
- **Code Brain 4 (BLOCK, no swallowed exceptions):** Nothing new is caught. The record raises a
  named `RefusedCancelledError`, and the path's existing `refusal_of_adding` answers couldn't
  check naming its type. I matched on exception types only.
- **Code Brain 3 (BLOCK, structured logs):** I added no log line.
- **Roads `linting-formatting`, `ci-gate` and `testing-strategy`:** `ruff format` and `ruff check`
  are clean, and `make check` passes. Rule tests are named `test_rule_<n>_...` and were written
  before the code.
- **Concerns the standards don't cover:** none beyond the lift-gap answer under Concerns.
