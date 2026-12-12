Outcome: done

# Report: the Warden's lift of held work that was closed or cancelled (D-156 change 3; the hold, piece H3a)

Branch `hq/p2-s4-watch-lift-ended`, from `origin/main` at `f263010`. `origin/main` hadn't moved
when this was written.

## What I built

1. **The act** (`src/sds/orchestrator/lift_the_hold.py`). A lift of held work that was closed or
   cancelled is no longer refused. It writes `Lifted` at the held stage and round, by the Warden, as
   for other held work. The other refusals keep their order: `NOT_HELD`, `ANOTHER_ROUND`,
   `LIFTED`. `CantLift.ENDED` is removed, and so is `_Lift.unstored`'s check that read ended work as
   unstored. Nothing else used either of them: `src/sds/intake/answers.py` names only the enum, so
   it didn't change. A lift that loses the race to a close is now stored.
2. **The conveyor** (`src/sds/orchestrator/conveyor.py`).
   - `_waits_for_the_warden` now waits on `place.held is not None and place.lifted is None`.
   - `_for_the_warden` returns `None` for lifted held work that has ended. That work has no budget
     check and no `Moved(MAKE, round + 1)`, so the step goes on to the ended path at Watch and
     report (D-152): the stage runs with `Given.ended` and writes its line, and the work finishes.
   - Lifted held work that hasn't ended goes round again, as before.
   - The Warden's stop still comes first, because `step` reads it before `_for_the_warden`.
   - Watch and report neither refused nor raised for ended work whose round holds a `Held` and a
     `Lifted`, so `watch_and_report/` is unchanged.
3. **The alarm.** No alarm code changed. The end-to-end test pins that `condition_of` gives
   `Condition.HELD` before the lift and never after it.
4. **Documents.** I rewrote these docstrings to say what the code now does:
   - the module docstring of `lift_the_hold.py`, and `lift_the_hold`'s own docstring;
   - the module docstring of `conveyor.py` (the old lines 11-12, now a paragraph of their own);
   - `_waits_for_the_warden` and `_for_the_warden`.

   The tests named `..._refused_as_not_built_yet` were replaced, as listed below.

Once lifted, the ended run reads nothing again and places no call. The hold's round branch was
already deleted before the hold, because Watch and report's deletes don't wait. Its line is the
"the round branch … was deleted" line that other closed work at Watch and report writes.

## Tests and checks

### Rule tests, written first

The rule tests are in `tests/orchestrator/lift_ended/`, and the conftest builds the Warden's close
through `close_the_work`, past the limit. I ran them against the base code before changing it: 9 of
10 failed. The one that passed is `test_rule_36_ended_held_work_asks_nothing_until_the_warden_lifts_the_hold`.
It pins behavior the base already had (held until the lift), which this change must keep. All 10
pass after the change.

| Rule | Test(s) |
|---|---|
| 36 | `test_rule_36.py`: held before the lift. After the lift, Watch and report runs as ended work, writes the deleted-branch line, places no call, the work finishes, and no `Moved` to Make in a later round is ever written. |
| 7 | `test_rule_7.py`: the lift adds exactly one `Lifted`, and the ended run after it adds exactly one `StageLine`. No approval, answer or directive is added. |
| 21 | `test_rule_21.py`: a lift sent twice writes one `Lifted`, and the second is refused as `LIFTED`. Steps run again after the work finishes add nothing, the branch is deleted once, and there is one line. |
| 25 | `test_rule_25.py`: the delete `Called` names the branch in `may_act_on` and `may_delete` before the GitHub module is asked, and the ended run after the lift asks GitHub nothing more. |
| 28 | `test_rule_28.py`: everything before the lift, including `Held` and `Closed`, stays as it was. |
| 35 | `test_rule_35.py`: with the stop set to `STOPPED` or `UNREADABLE`, lifted closed work gives `HELD`, adds nothing and asks nothing. Once the stop is clear, it runs to its end. |

### The act (`tests/orchestrator/lift/test_lift_the_hold.py`)

| Test | What it proves |
|---|---|
| `test_held_work_the_warden_closed_is_lifted_and_no_longer_held` | A lift of closed held work writes `Lifted` at the hold's stage and round, by the Warden. |
| `test_a_second_lift_of_held_work_the_warden_closed_is_refused` | A second lift of closed held work is refused as `LIFTED`. |
| `test_a_lift_of_held_work_the_warden_closed_naming_another_round_is_refused` | A lift that names another round is refused as `ANOTHER_ROUND`. |
| `test_held_work_the_client_cancelled_is_lifted` | A lift of cancelled held work is stored, and a second one is refused as `LIFTED`. |
| `test_held_work_the_client_cancelled_is_refused_only_for_another_round_or_a_second_lift` | `refusal_to_lift` gives `None` for cancelled held work, `ANOTHER_ROUND` for round 2, and `LIFTED` once lifted. |
| `test_a_lift_that_came_after_a_close_is_stored` | A lift whose close lands between its read and its add is stored. |

The cancelled case is built by hand, as the handoff asked. Through the act, a record wrapper puts a
client's `Cancelled` at Verify into each read, before the move to Release. This is the one place a
cancel counts, and the record refuses a `Cancelled` at Watch and report. `refusal_to_lift` is also
checked on a `replace`d `Place`.

**ENDED refusal tests replaced, and why.** The behavior they pinned is removed on purpose:

- `test_held_work_the_warden_closed_is_refused_as_not_built_yet`
- `test_held_work_the_client_cancelled_is_refused_as_not_built_yet`
- `test_a_lift_that_lost_the_race_to_a_close_is_kept_with_no_effect_and_refused`

They are replaced by the first, fourth and sixth tests in the table above.

### End to end, the alarm and the route

- **End to end**: `tests/orchestrator/watch_and_report/test_the_lift_of_closed_work.py` runs a
  failed health read, the revert and its deploy, and the hold. The Warden's close goes through
  `close_the_work` past the limit, then the lift through `lift_the_hold`. The steps go RAN,
  FINISHED, FINISHED, with the deleted-branch line and no new call. There is no round-2 Make. The
  alarm condition is `HELD` before the lift and not after it.
- **Route**: `tests/instance/web/wardens_paths/test_the_lift_route.py::test_held_work_the_warden_closed_is_lifted`.
  `POST /lifts` for closed held work answers `200 {"taken": "stored"}` and writes one `Lifted`, and
  a second post is `CANT_LIFT`.

### Counts and runs

- **Collected tests**: 12462 at the base, 12477 now (+15). That is 12 new tests, plus 6 act tests
  replacing 3. No test is skipped.
- **Last `make check`**: run with `SDS_TEST_DATABASE` set to my own database. Lint, format, types,
  recorded failures, areas, words, secrets, secret files, pins and exception text all passed.
  `tests` failed on one test, `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`.
  - That test runs `make check` again in a clean copy. Its inner `tests` fails on the
    PostgreSQL role logins (`fe_sendauth`).
  - In the outer run, the rest of the 12477 tests either passed or are database tests that this
    host can't log in to. Without `SDS_TEST_DATABASE`, those tests raise in setup.
  - So `all checks: passed` can't be reached on this host. CI, which has the database, is the proof.
  - **CI**: the `Check` workflow ran `make check` on PR #180 (run 48951286413) and passed.
  - Before the last fix, `types` caught a `Place | None` read in my act test. I fixed it, and
    `types` now passes.
- **`code-standards risk`**: `normal`, so no `vendor-review`.
- **`/code-review` (medium)**: found nothing to report.
- **Database-backed fixture tests**: run locally with `SDS_TEST_DATABASE` set to my own database, over
  `tests/decide/`, `tests/record/`, `tests/instance/`, `tests/watch_and_report/` and
  `tests/orchestrator/`.
  - No fixture-shadowing or other setup errors.
  - Every failure and error was `fe_sendauth: no password supplied`. That is this host's `pg_hba`,
    which lets in only `devon` over TCP.
  - The tests that fail for that reason locally are the `tests/instance/web/` route tests (both
    `client_paths/` and `wardens_paths/`, including my new route test), the `tests/decide/` login
    and PostgreSQL tests, and `tests/record/test_engine.py`, `test_migrations.py` and
    `test_rule_29.py`.
  - CI is the proof for those.
- I dropped the test database and deleted `/tmp/w536`.

## Files changed

- `src/sds/orchestrator/lift_the_hold.py`
- `src/sds/orchestrator/conveyor.py`
- `tests/orchestrator/lift/test_lift_the_hold.py`
- `tests/orchestrator/lift_ended/` (new: `conftest.py`, and `test_rule_7.py`, `test_rule_21.py`,
  `test_rule_25.py`, `test_rule_28.py`, `test_rule_35.py`, `test_rule_36.py`)
- `tests/orchestrator/watch_and_report/test_the_lift_of_closed_work.py` (new)
- `tests/instance/web/wardens_paths/test_the_lift_route.py`
- `docs/superpowers/reports/p2-s4-watch-lift-ended-report.md` (this report)

## Self-review

- **A lift with no effect on a second close.** Work the Warden closed a second time ends at once in
  `step`, before any hold check. A lift of such work, if it's still held, is stored with no effect.
  That does no harm, and it's how other acts behave on work that ended at once.
- **The new conftest.** It imports `flow`, `held` and `lift` from `tests/orchestrator/lift/conftest.py`
  in the same way that one imports `checker` and `token`. It adds a single fixture, `closed_held`,
  whose name nothing else uses.

## Concerns

- **The cancelled case can't run on the conveyor.** The record refuses a `Cancelled` at Release or
  later, and a client's cancel of held work is refused as `RELEASE_STARTED`. So cancelled held work
  can't be built in the record. The conveyor tests cover the Warden's close only, and the act
  covers the cancelled case by hand. H4, which decides the client's cancel from the hold, should add
  the conveyor test.
- **Nothing in this handoff conflicts** with the repository's `CLAUDE.md` or its code.

## Rules followed

- **1, 2, 8, 31 (Decide).** Don't apply: no approval, directive or house rule is read or written.
  The lift isn't a decision about the change.
- **7.** The lift adds only `Lifted`, and the ended run adds only its line (`test_rule_7.py`).
- **5.** Nothing returns to Decide. Ended lifted work goes forward to its end at Watch and report.
- **6.** Watch and report still writes its line for the ended work. The stage isn't skipped.
- **21.** A lift sent twice writes one `Lifted`, and steps run again add nothing
  (`test_rule_21.py`). Held work stays an alert (`CHANGE_HELD`) until it's lifted.
- **25.** The branch delete is named in `Called` before GitHub is asked, and nothing more is asked
  after the lift (`test_rule_25.py`).
- **30.** No new input. The lift's fields are checked as before, and the route test covers the
  lift over HTTP.
- **9.** Unchanged: the rollback and the Warden's choice stand. This piece only ends a hold on work
  the Warden ended.
- **36.** A rolled-back change is held until the Warden lifts the hold, and after a close it's never
  tried again (`test_rule_36.py`).
- **11.** `Lifted` names the Warden the token checker names (the act tests and the route test).
- **28.** Only adds: `Held` and `Closed` stay (`test_rule_28.py`).
- **23.** No secret is in any entry, answer or log. Test tokens are made up when the tests run.
- **24.** Doesn't apply: no exposed secret is handled.
- **35.** The Warden's stop still comes first for lifted ended work (`test_rule_35.py`).

## Build qualities

1. **One home for each fact.** The ended path is the existing D-152 path. The lift reuses
   `one_act.take`.
2. **"Couldn't check" isn't reported as fine.** Unchanged: the act still answers stored, refused or
   couldn't check.
3. **One part, one job.** `_for_the_warden` still does one job: the wait, or the next round's move.
4. **Stated contracts.** `CantLift` refusals are matched by name in the tests and the route.
5. **Tests prove behavior, and they run.** The rule tests failed against the base and pass now.
6. **Nothing dead stays.** `CantLift.ENDED` and its `unstored` check are removed.
7. **Documents say what the code does.** Every docstring that said this lift wasn't built is
   rewritten.
8. **Standards checked by a machine.** No new standard. `make check` covers the change.

## Standards followed

- **Code Brain 5 (BLOCK).** `Lifted` and the refusals carry no token, credential or body. The route
  test that checks no reply repeats the work or the token still covers the lift.
- **Code Brain 4 (BLOCK).** No exception is caught. The one refusal removed is removed, not
  swallowed. There's no text-branching on exceptions.
- **Code Brain 3 (BLOCK).** No log line is added.
- **Roads (`linting-formatting`, `ci-gate`, `testing-strategy`).** Ruff lint and format and the
  type check pass in `make check`. No test is skipped or marked. The rule tests are named
  `test_rule_<n>_…`.
