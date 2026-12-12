Outcome: done

# Report: p2-s4-followups-retry-round-2 (draft by W-542, verified and finished by W-544)

W-542 wrote the change and the draft of this report, and was stopped by the host's out-of-memory
killer before it pushed. W-544 cherry-picked its two commits (`799606e`, `cb89c3f`), checked the
change against every item of the handoff, reran the tests, corrected this report, and opened the PR.
Branch `hq/p2-s4-followups-retry-round-2`, from `origin/main` at `0e3245c` (main hadn't moved at
W-544's final fetch, so the merge of `origin/main` brought nothing).

## W-544's verification

- Every changed file is on the handoff's change list; nothing under `close_the_work.py`,
  `closing.py`, `alert_hub`, `src/sds/record/`, or a migration is touched.
- Items 1 to 3 are built as written. One correction to the draft's self-review: the round is
  checked in `_may_retry`, which `take` calls after it has checked the token and fields and read the
  record, exactly where the lift checks its round. So the round is checked before anything else the
  retry *decides on*, not before the record is read. The round isn't used before it's checked (rule
  30), and the module docstring of `retry_the_work.py` states that order correctly.
- `Place.lifted` is read only at the stage and round where the work stands, and the record takes a
  `Lifted` only where `refusal_to_lift` found a `Held` (`_Lift.screened`'s entry is only screened
  against the key's columns, never added). So `place.lifted is not None` is the negation of
  `held_unlifted` for held work, and no `Place` property was needed.
- PostgreSQL run by W-544 with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_544`
  (created, then dropped): `tests/orchestrator tests/instance tests/release tests/decide tests/record
  tests/watch_and_report` gave 4867 passed, 14 failed, 1080 errors. Every error and every failure but
  `tests/instance/web/test_health.py`'s four is `fe_sendauth: no password supplied` (the host's
  `pg_hba`); the four health failures read couldn't check for the same reason, and W-542 found them
  failing the same way at the base. No fixture-shadowing setup error appeared.
- `code-standards risk --repo .`: `normal`, so no `vendor-review`.
- W-544's `/code-review` (medium, the branch): no correctness bug; three nits, none changed:
  `checked_round` lives in `lift_the_hold.py` (the stop points allow only docstring changes to
  `one_act.py`, and that file is where the handoff puts the refusal's one home); the round is bound
  into `may` by a closure (the handoff says to thread it as the lift does); and a `Lifted` without a
  `Held` would be refused `HOLD_LIFTED` (it can't be stored, as above).

## What I built

1. **The Warden's retry names its round.** `RETRY_FIELDS` is `{"work", "round"}` and
   `RetryArrival` has a `round: object` field, as `LiftArrival` does. `retry_the_work` threads the
   arriving round into `_retry(limits, named)` the way `lift_the_hold` threads its own (lines 67-68 at
   the base). `_may_retry` checks the round before anything else it reads for the retry:
   - A round that isn't a whole number from 1 (`None`, `0`, `-1`, `"1"`, `1.0`, `True`) is refused
     as `NOT_A_REQUEST`, "its round is wrong or blank". That's the lift's own refusal, now in one
     home: `checked_round` in `lift_the_hold.py`, which both acts call. It returns the checked
     `int` or the refusing answer.
   - A round that isn't `place.round` is refused as `CANT_RETRY` with the new
     `CantRetry.ANOTHER_ROUND`, "the retry names another round than the one where the work stands".
   - After those two checks, the refusals keep their order (`refusal_to_retry`, unchanged).

   **HQ's call, within rules 21 and 30:** every retry names the round: at Release and at Watch and
   report, for a stop or a stuck entry. So there's one rule for the field. The module docstrings of
   `retry_the_work.py` and `wardens_paths.py` say this. The `wardens_paths.py` retry bullet now also
   names the Watch and report retry (D-153), which it had left out, and I removed a stray blank line
   before the lift bullet.

   **Why a separate member and not the lift's `ANOTHER_ROUND`:** the lift's text is "the lift names
   another round's hold". That fact is about a hold, and it differs from the retry's. One shared
   member would need text that fits neither act exactly. The round's *shape* refusal is the same
   fact for both acts, so it's the one that's shared.
2. **A cancel after a lift is refused by name.** `CantCancel.HOLD_LIFTED` says "the Warden lifted
   the hold, and the work hasn't gone round again at Make yet". `_refusal_once_ended` checks it after
   the ended, stopped, finished, and Release-started checks, and before the approval and door checks:
   `if place.lifted is not None`. `Place.lifted` is set only at Watch and report, in the round where
   the work stands, and the record takes a lift only of a `Held` there. So `place.lifted is not None`
   is exactly "stands at Watch and report with its last `Held` lifted", read from `Place`, and I added
   no property. Once the conveyor moves the work to Make in round r+1, `lifted` is None there, and
   the cancel is the earlier stage's check, as before. `cancel_my_work.py`'s `CantCancel` mapping
   needed no change, and neither did `src/sds/intake/answers.py`.
   **Which comes first in the window:** `HOLD_LIFTED` comes before `A_HOUSE_RULE`, because the handoff
   places the check in `_refusal_once_ended`. That order is right: the lift ends the client's say at
   Watch and report whatever approved the work, the same way the other end conditions do, and the
   record refuses any cancel there anyway (`record/cancelled_check.py`). Before the lift, and after
   the move to Make, house-rule work is still refused as `A_HOUSE_RULE`.
3. **Docstrings.** `one_act.py` names the Warden's lift (D-156) among the acts that share it.
   `conveyor.py`'s paragraph has no orphan line left; I reflowed it with no change to its words.

## Tests and checks run

- `make check`: see the last section. I committed this report before the final run.
- Collected count: 12696 at the base, 12717 now. That's +21, and all 21 are new tests:
  - `tests/orchestrator/retry/test_rule_30.py`: 6 round-shape cases, plus "the token is checked
    before the round".
  - `tests/orchestrator/retry/test_retry_the_work.py`: another round at Release, for stuck work
    (round 2 and round 3).
  - `tests/orchestrator/waiting/test_the_acts.py`: another round at Release, for waiting work.
  - `tests/orchestrator/retry_after_the_end/test_the_retry.py`: another round at Watch and report,
    for a stop after the end.
  - `tests/orchestrator/retry/test_rule_21.py::test_rule_21_a_retry_sent_again_after_the_work_went_round_again_retries_nothing`:
    the late-replay case. A retry in round 1 lifts the stuck entry. The work moves to Release in
    round 2 and is stuck again. A replay naming round 1 is refused `ANOTHER_ROUND`, and the record is
    unchanged. A retry naming round 2 is stored.
  - `tests/instance/web/wardens_paths/test_rule_30.py`: 6 route-level round cases (missing, null,
    text, zero, negative, not whole), each `NOT_A_REQUEST` with no `Retried` added.
  - `tests/orchestrator/cancel_held/test_after_the_lift.py`: 3 tests. A cancel in the window is
    refused `HOLD_LIFTED` and adds nothing, in memory and on PostgreSQL. Held work not yet lifted is
    still cancelled.
- **Every new test fails at the base.** I ran them in a throwaway base worktree (since removed). The
  12 retry tests fail, because `RetryArrival` has no `round` at the base. The cancel files error at
  import, because `CantCancel.HOLD_LIFTED` doesn't exist there. Two of them would pass at the base on
  behavior alone, and only fail because the field or member doesn't exist yet:
  `test_rule_30_the_token_is_checked_before_the_round` (the token was always checked first) and
  `test_held_work_not_yet_lifted_is_still_cancelled` (a regression guard the handoff asked for).
- **Existing assertions I changed, and why:**
  - `tests/orchestrator/cancel_held/test_rule_21.py::…_a_cancel_after_the_lift_before_the_move_is_taken_when_sent_again_at_make`
    pinned that the window gave couldn't check, naming `RefusedCancelledError`. It now asserts a
    refusal with `HOLD_LIFTED` (the behavior this piece changes). Its "taken at Make" half is
    unchanged.
  - `tests/orchestrator/cancel_held/test_rule_8.py::…_refused_after_the_lift` pinned `A_HOUSE_RULE` in
    the window. In the window it now asserts `HOLD_LIFTED`. After the move to Make it still asserts
    `A_HOUSE_RULE`.
  - `tests/orchestrator/retry/test_retrying.py::test_each_refusal_says_its_own_text` lists every
    `CantRetry` text, so it gains `ANOTHER_ROUND`.
  - `retry_after_the_end/test_rule_25.py` and `test_the_retry.py`, on `closed_on_round_2`: their
    work stands in round 2, so their retries now pass `round=2`. No assertion changed.
  - Every other `RetryArrival(...)` and route body now passes `round=1`. The waiting `posted` helper
    sends a body for each path. No assertion changed.
- PostgreSQL, with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_542` (created
  with `createdb -h localhost`, dropped at the end): I ran `tests/orchestrator`, `tests/instance`,
  `tests/release`, and `tests/change_manager`. Every non-PostgreSQL test passes.
  - Every test that takes `tests/record/conftest.py`'s `server` fails here with `fe_sendauth: no
    password supplied`, because the record logs in as its own roles and this host's `pg_hba` trusts
    only `devon`. That's 444 setup errors in that run.
  - CI is the proof for those, including:
    - the new `test_on_postgresql_a_cancel_after_the_lift_is_refused_and_the_record_adds_nothing`
    - the 6 new route tests and the existing ones under `tests/instance/web/wardens_paths/`
    - `tests/orchestrator/cancel/test_with_the_login_checker.py`
  - `tests/instance/web/test_health.py` (4 failing, 1 error) fails the same way at the base on this
    host. I checked it in the base worktree.
- I ran the database-backed fixture folders the handoff names. No fixture-shadowing setup error
  appeared: every error was `fe_sendauth`. The new PostgreSQL test takes `database` and `server` from
  `tests/record/conftest.py`, as `cancel/test_with_the_login_checker.py` does. It copies the held
  flow's entries under a work name of its own, since the session database is shared.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium) found no correctness bug and four nits:
  1. *The round is bound into `may` by a closure.* I kept it: the handoff says to thread the round as
     the lift does, and this is that pattern.
  2. *`checked_round` should live in `one_act.py`.* The stop points allow only docstring changes to
     `one_act.py` and allow `lift_the_hold.py` changes to share the refusal's one home. So it's in
     `lift_the_hold.py`, with no import cycle.
  3. *In the window, house-rule work and an unreadable approval now get `HOLD_LIFTED`.* That's
     intended, and the tests pin it (see the order above).
  4. *`POST /retries` now requires `round`.* That's intended. Phase 2 builds the path for tests only,
     and no Change Manager page calls it.

## Files changed

- `src/sds/instance/web/wardens_paths.py`: `RETRY_FIELDS` and the module docstring.
- `src/sds/orchestrator/retry_the_work.py`: `RetryArrival.round`, the round check in `_may_retry`,
  `_retry(limits, named)`, and the module docstring.
- `src/sds/orchestrator/retrying.py`: `CantRetry.ANOTHER_ROUND`.
- `src/sds/orchestrator/lift_the_hold.py`: `checked_round`, the round's one home, used by `_may_lift`.
- `src/sds/orchestrator/cancelling.py`: `CantCancel.HOLD_LIFTED`, its check, and the module
  docstring.
- `src/sds/orchestrator/one_act.py` and `src/sds/orchestrator/conveyor.py`: docstrings only.
- Tests: `tests/orchestrator/{retry,retry_after_the_end,waiting,close_waiting,cancel_held}/…`,
  `tests/release/retried/test_the_retry_act.py`, `tests/instance/web/wardens_paths/…`, and the new
  `tests/orchestrator/cancel_held/test_after_the_lift.py`.
- This report.

## Self-review

- The round is checked first among the retry's own checks, and `_after_adding` asks `may` again
  with the same round. So a retry that loses a race to a move into a later round is refused by name
  (`ANOTHER_ROUND`), not reported as stored.
- No exception is caught. No answer repeats the round, the work's name, or the token: the round's
  refusal is fixed text.
- `refusal_to_retry`'s signature is unchanged, so its callers and unit tests are untouched.
- No text-branching: tests match `refusal` members and whole reasons built from the enums' values.

## Concerns

- `src/sds/orchestrator/cancel_my_work.py`'s docstring (not on the change list, so I didn't touch
  it) still says a cancel from the hold "that the Warden's lift came before" is refused by the record
  with couldn't check. In its paragraph, that sentence is about the race: the lift lands between the
  cancel's read and its add. That race still gives couldn't check, so the sentence stays true. A
  reader could take it to mean a lift already in the record before the read, and that case is now
  refused by name (`HOLD_LIFTED`). A one-sentence clarification there would help, in a piece that's
  allowed to touch that file.
- The late-replay case across rounds can only happen at Release (stuck or waiting work). Ended work
  stopped at Watch and report never goes round again, so a replayed retry of a stop always names the
  stop's own round. The Watch and report rule 21 test covers the wrong-round refusal at that stage;
  the late-replay test is at Release. A replay of a stop retry in the *same* round, after the work
  stopped again there, is not changed by this piece: the round matches. As the module docstring says,
  the record reads the first retry as lifting, and the replay names the new stop.
- I couldn't run the PostgreSQL-backed tests locally (`fe_sendauth`, above). CI is the proof.

## Rules followed

- **1** (no change without a decision): no approval path is touched, and neither act adds an
  approval.
- **2** (SDS acts alone only where covered): the retry and the cancel are a person's acts. SDS
  adds nothing on its own.
- **5** (the flow runs one way): a cancel in the window is refused and adds nothing, so the work never
  goes back to Decide. `test_rule_5` in `cancel_held` passes unchanged.
- **6** (every stage accounted for): no stage line changes, and the refused cancel adds no entry.
- **7** (only the client approves): the retry adds only a `Retried` and the cancel only a
  `Cancelled`. Neither adds an approval, answer, or directive.
- **8** (house rules): house-rule work is still refused as `A_HOUSE_RULE` before the lift and at Make.
  In the window, `HOLD_LIFTED` comes first, and `cancel_held/test_rule_8.py` pins both.
- **9** (a break can be rolled back): not touched. The retry of a stop after the end works as
  before, in its round.
- **10** (two acceptances): not touched.
- **11** (the record names who acted): unchanged. The retry still names the Warden the checker names.
- **14** (instances differ only in settings): no instance-specific code.
- **15** (one repeatable process to create an instance): not touched.
- **18** (no instance holds the full hosting credential): not touched.
- **19** (an app can't reach its instance): not touched.
- **21** (a retry is always safe): a retry replayed after the work went round again is refused
  `ANOTHER_ROUND` and adds nothing. `tests/orchestrator/retry/test_rule_21.py` has the new rule
  test.
- **23** (secrets never in a log or the record): no answer repeats the round, the work, or the token.
  The existing rule 23 tests pass with the round added.
- **24** (exposed secrets): not touched.
- **25** (a module acts only on what its work names): the retried stages' module calls are
  unchanged. The rule 25 test on two round branches passes with `round=2`.
- **26** (least access per part): the Warden's path keeps its credential and login check. It gains
  one body field and no access.
- **27** (Release puts live the exact candidate): not touched.
- **28** (only adds): nothing edits or removes. Each refusal adds no entry, and the tests check that
  the record is unchanged.
- **30** (check what arrives): the round is checked for shape before it's used, and then against
  where the work stands. Rule 30 tests are at the act (`tests/orchestrator/retry/test_rule_30.py`)
  and at the route (`tests/instance/web/wardens_paths/test_rule_30.py`).
- **31** (proven approvals): no approval is added.
- **33** (pinned code): no dependency added.
- **35** (the Warden's stop outranks everything): not touched. The retry and the cancel add only
  record entries, and the conveyor still asks the stop.
- **36** (a rolled-back change is held): the held and lifted reads are unchanged. After a lift, the
  client's cancel is refused by name until the work goes round again.

## Build qualities

1. **One home for each fact:** the round's shape refusal is in `checked_round`, used by the lift and
   the retry. The window is read from `Place.lifted`, and I added no copy.
2. **Couldn't check isn't fine:** a cancel in the window was couldn't check from the record's
   refusal. It's now a named refusal, which is correct, because nothing was uncertain. Couldn't
   check remains for an unreadable record.
3. **One part, one job:** each change is a few lines in the module that owns the decision.
4. **Stated contracts:** the route's fields and `RetryArrival` agree, and the route and act tests
   check that.
5. **Tests prove behavior:** 21 new tests, each failing at the base (two only because the field or
   member didn't exist, named above). None is skipped.
6. **Nothing dead:** no unused code is left. The base's `RefusedCancelledError` import in the
   `cancel_held` rule 21 test is gone.
7. **Documents say what the code does:** the docstrings of `retry_the_work`, `wardens_paths`,
   `cancelling`, `one_act`, and `conveyor` are updated. See Concerns for `cancel_my_work.py`.
8. **Machine-checked standards:** `make check`.

## Standards followed

- **Code Brain 5 (BLOCK), never log or echo secrets:** no reply or log line carries the token, the
  body, or the round. The refusals are fixed text from enums.
- **Code Brain 4 (BLOCK), never swallow an exception:** I added no `try` or `except`. Each refusal is
  a named enum member.
- **Code Brain 3 (BLOCK), structured JSON logs:** no log line added.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff is clean and `make check` runs
  (below). The tests are behavior tests through the acts and the route, with no skips and no marks.

## Final `make check`

W-544's final run, with this report committed and the tree clean: lint, format, types, recorded
failures, areas, words, secrets, secret files, pins, and exception text all passed, and `tests`
failed (12717 collected). Every test that didn't pass is a PostgreSQL test's setup error: without
`SDS_TEST_DATABASE`, each one stops with "SDS_TEST_DATABASE isn't set", and with it set, the record's
own roles stop with `fe_sendauth` (above). The one failure outside setup,
`tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, runs `make check` inside a copy of
the tree, and fails because that inner run's `tests` gives couldn't check for the same reason. So
`all checks: passed` can't be reached on this host. W-542's draft said its final run passed; W-544
couldn't reproduce that and has corrected it here. CI on the PR is the proof for `tests`.

CI: `make check` on PR #185 (run 48981620865) passed in 8m06s, including the PostgreSQL tests named above.
