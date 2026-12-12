Outcome: done

# Report: a live release that changed a setting fails its health read: held, nothing rolled back

Handoff: `state/handoffs/p2-s4-held-nothing-rolled-back.md` (sds-hq). Branch:
`hq/p2-s4-held-nothing-rolled-back`, on `origin/main` at `6d915bd`. `origin/main` hadn't moved at
the final merge. Worker W-557.

## What I built

These follow HQ's calls 1 to 8, as written.

- **The case (calls 1 and 2).** The new property `FailedHealth.holds_as_it_is` in
  `watch_and_report/health_after.py` is true when the candidate holds a statement and the app's
  answer from before the merge is False or unknown. In that case `health_after` returns
  `Outcome.HELD` straight away, with `Hold(<the name of the failed health read's try>, None)`. It
  asks for no rollback, head read, or deploy. When the app was already failing before the merge,
  the old path still applies: `HealthFailedError`, an alert, and no hold. I removed the "whose
  rollback isn't built yet" branch and its text.
- **`Held` (call 2).** `commit` is now `str | None`. The check accepts None or 40 lowercase hex.
  `said` has a second fixed text for None. It says the app failed its health check, that nothing
  was rolled back because a revert doesn't undo the setting the release changed, that the app
  still runs the failed release and the setting's change stays, and that nothing is retried: the
  Warden lifts the hold once the work is closed or cancelled. It names no setting and no value.
- **The record (call 8).** `bodies.py` writes an empty body for a hold with no commit. A body with
  no `commit` key reads as None. A body with a commit reads as it always has. An explicit
  `"commit": null` is still refused. No migration was needed. `samples.py` adds a commit-less
  `Held` in round 4, so the record's conformance (`_each_kind_comes_back`) and `test_rows` round-trip
  it on both records. `conformance.py` needed no change of its own.
- **The contract (call 3).** `Hold.commit` is `str | None`. `_held_problems` takes a commit-less
  hold only when `read` names a call here, to the health module, whose reply in this round reads
  failed against the address its own call asked, and when this round's candidate holds a
  statement. It has two new problems, `HELD_ON_NO_FAILED_HEALTH_READ` and `HELD_NO_STATEMENT`. A
  hold with a commit keeps today's checks.
- **The conveyor (call 4).** `_held` already passed `returned.held.commit` through, so only its
  docstring changed.
- **The lift (call 5).** `CantLift.NOTHING_TO_RETRY` refuses the lift of a commit-less hold while
  `place.ended` is None. After a close or a cancel the lift is taken, as for closed held work: it
  lifts the update's hold, and the work ends at Watch and report without going round again.
  `CantLift.NOT_HELD`'s text no longer says "SDS rolled back no change", which would now be wrong.
- **The close's account (call 6).** `_left_live` returns `NOTHING_ROLLED_BACK` for this case, so it
  never falls back to the running-commit read. The account says the app failed its health check
  after the release, that the release changed a setting a revert doesn't undo so nothing was
  rolled back, and that the app is still running the failed release. Each round branch follows.
- **The alarm (call 4).** No code change. It raises held work from `Held.said`, so it already
  carries the new text, and `periods_held` re-raises it each period. Its docstrings now describe
  both kinds of hold.
- **The retry and the cancel (calls 5 and 6).** No code change. The retry is refused as
  `NOT_STUCK_OR_WAITING`, because `waits_for_the_wardens_retry` requires no statement. The cancel
  is accepted from the hold as for any held work, and refused for house-rule work (rule 8).
- **Held updates (call 7).** `held_updates.py` is unchanged, and a test shows the update stays held
  until the lift.
- **Text only.** `Outcome.HELD` and `StepKind.CHANGE_HELD` now read "the change is held" instead of
  "…rolled back and held". I also corrected the docstrings in `closing.py`, `place.py`,
  `retrying.py`, `conveyor.py`, `alarm.py`, `wardens_paths.py` (the `/lifts` route),
  `watch_and_report/__init__.py`, and `stage.py`. `cancelling.py` stays true as written.

## Tests and checks run

Each rule test was written first and seen failing (`HealthFailedError` raised; the new names didn't
import) before the code.

New or changed tests:
- `tests/watch_and_report/test_rule_36.py`, at the stage level:
  - a statement candidate is held with no commit, for "before" False and for unknown;
  - the hold names the failed try (try 2 after a couldn't-check);
  - "before" True with a statement raises and isn't held.
- `tests/orchestrator/watch_and_report/nothing_rolled_back/`, on the conveyor:
  - `test_rule_36`:
    - the work is held with no commit, and no revert or deploy is asked;
    - later steps add nothing;
    - an app already failing before the merge isn't held;
    - the retry is refused, inside and past the limit;
    - the lift is refused while the work isn't closed or cancelled;
    - after the Warden's close, and after the client's cancel, the lift is taken and the work ends
      at Watch and report in round 1;
    - Propose's held-update read keeps the update held before the lift (and after the close), and
      not after the lift.
  - `test_rule_6`: the close's account, written out; the line after the close and the lift.
  - `test_rule_8`: the cancel is taken for the client's, a directive's, and the default approval,
    and refused for house-rule work.
  - `test_rule_23`: no setting name, health address, or reply text in the hold, the held step, the
    lift and retry refusals, or the close.
- `tests/orchestrator/watch_and_report/test_the_held_contract.py`: a commit-less hold is refused
  with no failed health read in the round (none, passed, another module, no reply, another round,
  another reply name), and with no statement (no candidate, an empty statement, another round's). A
  hold with a commit still needs the revert's read.
- `tests/record/test_held.py`: both kinds of hold come back whole, in memory and on PostgreSQL. The
  commit-less row's body is `{}`. A stored row with a commit reads as before. An explicit null is
  refused. The new `said` text is pinned.
- `tests/instance/held/test_rule_21.py`: a commit-less hold is raised, and raised again after the
  period, with its own text.
- `tests/watch_and_report/test_the_failed_health.py` and `test_the_revert.py`: the statement case
  is now held (both used to expect the raise); the `FailedHealth` table gains `holds_as_it_is`.
- `tests/orchestrator/watch_and_report/unknown_before/`: the statement cases that are now held left
  `test_who_may_retry.py`'s refused-retry table, and its close-account test for them was removed
  (`nothing_rolled_back/` covers both). `test_rule_23.py`'s refused retry uses the already-failing
  case.

Runs:
- `ruff check`, `ruff format --check`, and `pyright --pythonpath .venv/bin/python src tests`: clean,
  0 errors.
- Every test under `tests/orchestrator`, `tests/instance`, `tests/watch_and_report`, and
  `tests/record`, with
  `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_557`: 4642 passed. The only
  failures and errors came from the host's `fe_sendauth: no password supplied`, where a fixture or
  test logs in as its own role. That's 1100 errors, plus 14 failures in
  `tests/instance/web/test_health.py`, `tests/record/test_engine.py`,
  `tests/record/test_migrations.py`, and `tests/record/test_rule_29.py`. Every error and failure I
  inspected carried that cause; CI is the proof for those.
- `tests/change_manager`, `tests/decide`, `tests/make`, `tests/release`, `tests/propose`, and
  `tests/modules`, which read the samples or the stage: passed, apart from the same login errors.
- `/code-review` (high) on `main...HEAD`: five nits and no important findings. I fixed two: `said`
  no longer says "until it's closed or cancelled", so it stays true after a close; and a ragged
  docstring wrap in `conveyor._held`. I kept the other three:
  - "a body with no commit reads as None": this is HQ's call 8, as written.
  - "the contract doesn't check failing-before": call 3 names exactly two checks. Its docstring now
    says the stage owns that reading.
  - "the type test is dead": it isn't, because it guards `fullmatch` against a value that isn't a
    string.
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.
- Final `make check`, with the report committed and `SDS_TEST_DATABASE` set, ended with
  `all checks: failed: tests`. These passed: lint, format, and types (1151 files), recorded
  failures (0), areas, words, secrets, secret files, pins, and exception text. The tests answer
  failed on exactly one test, `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. That
  test runs a whole `make check` in a copy of the tree. The copy's tests hit the same
  `fe_sendauth: no password supplied` (for example `tests/instance/web/test_health.py`, "couldn't
  check" where "not ready" was expected), so the failure comes from the host and the change doesn't
  cause it. CI is the proof.

## Files changed

`src/sds/watch_and_report/health_after.py`, `stage.py`, `__init__.py`;
`src/sds/orchestrator/entries.py`, `stage_contract.py`, `conveyor.py`, `lift_the_hold.py`,
`stage_account.py`, `closing.py`, `place.py`, `retrying.py`; `src/sds/record/bodies.py`,
`samples.py`; `src/sds/instance/alarm.py`, `web/wardens_paths.py` (text only). Tests under
`tests/watch_and_report/`, `tests/orchestrator/` (including the new `watch_and_report/
nothing_rolled_back/`, and `watch_and_report/conftest.py`'s `Watching.statement` type), and
`tests/instance/held/` and `tests/record/test_held.py`. No migration, no dependency, nothing under
`identity_and_secrets`.

## Self-review

- Old rows: a body with a commit reads unchanged, and no stored body lacks one, so nothing stored
  reads differently.
- `Held`'s key is unchanged (no name), so a round still holds one hold. `_release_started` and the
  record's cancel check read any `Held`, so the client's cancel from a commit-less hold works with
  no change.
- A lifted commit-less hold that isn't ended would send the work to Make through
  `_for_the_warden`. The lift refusal is what prevents that, and a test shows the work stays held.
- Final `make check`: see "Tests and checks run". Its only failure is the clean-tree test, which
  fails on this host's PostgreSQL role logins, as the handoff expects.

## Concerns

1. **Rule 16 in the contract.** I wanted the contract's commit-less check to also refuse a reply
   that isn't by the module itself. The helper for that, `this_round.by_the_module`, can't be
   imported by `stage_contract` (circular import). Moving it means editing `this_round.py`, which
   isn't in the handoff's file list, and copying it would break build quality 1. So the contract
   checks the call, the reply, and its failed reading. The stage's own read
   (`watch_and_report.calls.answered`) raises `NotByTheModuleError` before any hold is given. If HQ
   wants the contract to check this too, moving `by_the_module` into `stage_contract.py` is a
   one-line change to `this_round.py`.
2. **One docstring left outside scope.** The module docstring of `orchestrator/close_the_work.py`
   still says the Warden closes held work "whose change SDS rolled back". It isn't in the handoff's
   file list, so I left it. It's now incomplete, because held work can also have nothing rolled
   back.
3. **Values on screen.** `Outcome.HELD` and `StepKind.CHANGE_HELD` read "the change is held" now. I
   found nothing that stores either value or matches on it.

## Rules followed

- **5. The flow runs one way.** The hold returns nothing to Release, Make, or Decide. A lift of
  commit-less held work never sends it round again, and the test shows every move stays in round 1.
- **6. Every stage is accounted for.** The close's account of the held stage names the failed
  health read and that nothing was rolled back, never the running-commit fallback. After the lift,
  Watch and report writes its own line.
- **21. Work never waits silently.** The held step is an alert of the HELD condition, raised again
  each `RAISE_HELD_AGAIN_AFTER` period (test). A repeated step adds nothing, and a repeated lift or
  close is answered by the record.
- **25. A module acts only on what its piece of work names.** This case asks no module anything:
  no revert, no head read, no deploy (tests).
- **30. Outside input is checked before use.** The contract reads the health reply strictly against
  the address its own call asked, and the stage reads it only when the module itself gave it.
- **9. A change that breaks the app never successfully rolled out.** No done line is given on a
  failed health read; the work is held.
- **10. Two acceptances.** Doesn't apply: this happens after Release, with no acceptance involved.
- **27. Release puts live the exact candidate Verify checked.** Doesn't apply: nothing is
  deployed here.
- **36. A rolled-back change is held.** Work whose release changed a setting is held too, though
  nothing could be rolled back (D-154 addition 3). It has no retry, and the hold stays until the
  Warden lifts it (D-156 change 4). The update stays held until then (test).
- **11. The record names who acted.** The `Held` is the instance's (house rule 3), the lift and the
  close are the Warden's, and the cancel is the client's.
- **28. SDS only ever adds to the record.** Nothing is edited. Old `Held` rows read as before, and
  the new shape is a new row's body.
- **18. No instance holds the full hosting credential.** Doesn't apply: there's no landlord call on
  this path.
- **23. A secret never appears in a log or in the record.** No text names the setting or its value
  (the `nothing_rolled_back/test_rule_23.py` tests).
- **35. The Warden's stop outranks everything.** The conveyor reads the stop before the held wait,
  unchanged.

## Build qualities

1. **Every fact has one home.** `FailedHealth.holds_as_it_is` is the one home of the case. The
   account and the stage both read it. The hold's text lives in `Held.said`.
2. **"Couldn't check" is never reported as "fine".** An unknown answer from before the merge, with
   a statement, is held, never passed. A health ask the contract can't read is no failed read, so
   the hold is refused.
3. **One part does one job.** Each change is small and stays in its own module.
4. **Parts talk through a stated contract.** `Hold` and `_held_problems` state and check the new
   shape (`test_the_held_contract.py`).
5. **Tests prove behavior, and they run.** The stage, contract, record, conveyor, lift, close,
   cancel, retry, alarm, and held-update read are all tested, and all run.
6. **Nothing dead stays.** The "isn't built yet" text, its raise branch, and the stale tests are
   gone.
7. **A document says what the code does.** Every docstring the handoff named, plus the
   watch-and-report package docstring, is corrected. Concern 2 lists the one I couldn't touch.
8. **A standard that matters is checked by a machine.** Doesn't apply: there's no new standard.

## Standards followed

- **Code Brain 5 (BLOCK), no secrets in logs or echoes.** No line, alert, account, or refusal
  carries a setting's value or name, or a reply's words (tests).
- **Code Brain 4 (BLOCK), never silently swallow an exception.** The one new `except ValueError`
  (in `_is_a_failed_health_read`) is commented and turns into a refused hold. The raise that's gone
  became a recorded hold, not a silence.
- **Code Brain 3 (BLOCK), structured JSON logs.** Doesn't apply: no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`.** Ruff and pyright are clean. Rule
  tests are named `test_rule_<n>_…` and were written first. No suppression comments were added.
- **Concerns the Standards section doesn't cover.** None found.
