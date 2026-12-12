Outcome: done

# Report: stuck at Watch and report, the record and the stage contract (D-154 addition 2, D-158; R2 piece 1)

Worker W-547. Branch `hq/p2-s4-stuck-at-watch-record`, based on `54018af` (sds #187), with `origin/main`
(`e987bf5`, sds #188) merged in.

## What I built

1. **`Stuck`** (`src/sds/orchestrator/entries.py`) is taken at Release and at Watch and report, and refused at every
   other stage with "work is stuck only at Release, or at Watch and report". The stages come from one home,
   `STUCK_AT`: the stages where `RETRY_NAMES` gives `Stuck`. Its docstring adds Watch and report's cases: the revert
   was refused, or the default branch's head was no longer the merged commit (D-154 addition 2, D-158). `call_name`
   still names the reply that holds why. `record/stuck_check.py` behaves as before.
2. **`RETRY_NAMES[Stage.WATCH_AND_REPORT]`** is `(Stuck, Stopped)`, and its comment names D-158 and D-153.
3. **`Retried.names_a_stop`** is exact. A new helper, `names_a_stop_at(stage, name)`, is the one home for "this
   name is a stop's name at a stage where a retry names a stop". It's true at Watch and report when `is_stop_name`
   accepts the name (`""`, or a number from 2 with no leading zero), and never at Release. `Retried.names_a_stop`,
   `Stuck.__post_init__`, and the stage contract all use it. A `Stuck` at Watch and report whose call name is a
   stop's name is refused with one message: "a stuck entry at Watch and report never has a stop's name". `Retried`
   still refuses a blank or non-text call name. `stop_number` now goes through `is_stop_name`. `is_stop_name` reads
   the digits without calling `int`, so a name of any length doesn't raise.
4. **`place.py`**: `_stuck` and `_answers_what_it_names` were already generic over stage, so a `Stuck` at Watch and
   report reads as one at Release does. Only their docstrings changed. In `_limit_counts_from`, I rewrote the comment
   that said the two kinds of retry never mix at one arrival. The last counting retry is now chosen by its position in
   the record (`max(..., key=_position)`), not by list order. A lifting retry still counts as before (D-153).
5. **`stage_contract.py`**: `_stuck_problems` checks `given.stage not in STUCK_AT`. `NOT_RELEASE` is now
   `NOT_A_STUCK_STAGE`, with the text "only Release and Watch and report give work out as stuck". Held is still Watch
   and report's alone. One addition beyond the handoff's text is described under Concerns: `STUCK_ON_A_STOPS_NAME`.
6. **Record files**:
   - `retried_check.py`: the docstring and the refusal text name a stuck entry at Watch and report.
   - `stuck_check.py`: the docstring names both stages. Its refusal text was already stage-neutral, so it's unchanged.
   - `samples.py`: new `_stuck_at_watch`, added to `every_kind`. It holds the revert's call at Watch and report in
     round 3, its reply, the `Stuck` that names it, and the Warden's `Retried` naming it. The order is realistic:
     the Release retry comes first, then the stuck revert and its retry, then the `Held` that follows.
   - `conformance.py`: two new points.
     - `_a_stuck_at_watch_and_report_naming_no_reply_in_its_place_is_refused` keeps a reply of the same name at
       Release in the same round, and one at Watch and report in another round.
     - `_a_retry_of_a_stuck_entry_at_watch_and_report_is_taken` uses the call name `"1"`: a number that isn't a stop's
       name, so a record that reads every number there as a stop refuses it.

## Tests and checks run

### Rule tests, written first and run against the base (`54018af`)

| Test | Result on the base |
|---|---|
| `tests/orchestrator/stuck_at_watch/test_rule_6.py` (4 tests) | all fail |
| `tests/orchestrator/stuck_at_watch/test_rule_21.py` (5) | all fail |
| `tests/orchestrator/stuck_at_watch/test_rule_23.py` (4) | all fail |
| `tests/orchestrator/stuck_at_watch/test_rule_30.py` (2) | all fail |
| `tests/record/stuck_at_watch/test_rule_28.py`, in memory (7) | all fail |
| `tests/orchestrator/stuck_at_watch/test_rule_11.py` | 2 fail (`the_stuck_entry_names_the_instance`, `the_retry_names_the_warden`); the 8 "every other actor is refused" cases pass, because the actor check runs before the stage check |

How they fail matters, because the handoff asked for failures on an assertion:
- No test fails on an import error.
- One fails on an `AssertionError`: `test_rule_28_the_samples_every_record_keeps_hold_them` (the base samples hold no
  stuck entry at Watch and report).
- All the others fail on the entry's own refusal, `ValueError: work is stuck only at Release`, raised when the test
  builds the `Stuck` at Watch and report. That's the behavior being changed. I don't see a way to make a test reach
  an `assert` on the base without first building an entry the base refuses.
- The non-rule `names_a_stop` tests fail at base on `AssertionError` (`assert not retry.names_a_stop`) or on the stop
  ValueError.

### Other tests

- **New, all passing**:
  - `tests/orchestrator/stuck_at_watch/test_the_entries.py`: `names_a_stop` reads a stop's name at Watch and report
    as a stop and any other name as a stuck entry, and never reads a stop at Release. A stuck entry with a stop's name
    is refused. A 5000-digit name raises nothing unexpected.
  - `tests/orchestrator/stuck_at_watch/test_the_contract.py`: stuck from Watch and report passes when it names its
    own call's reply in this round. It fails with no reply, another call's reply, another round's, Release's, or
    anything added, including a hold. A stop's name as `stuck_on` fails at Watch and report and passes at Release.
- **After the change**: the orchestrator, record, release, watch_and_report, and instance suites pass, apart from the
  PostgreSQL items below.
- **Full suite with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_547`**: 15 failed, 11680
  passed, 1109 errors.
  - All 1109 errors are setup errors from `fe_sendauth: no password supplied`: the record tests log in as their own
    roles, and this host trusts only `devon` over TCP. No fixture-shadowing errors appeared.
  - 14 of the failures are the same host problem: `tests/instance/web/test_health.py` (4), `tests/record/test_engine.py`
    (1), `tests/record/test_migrations.py` (5), and `tests/record/test_rule_29.py` (4). The same 14 fail on the base
    run in its own worktree with its own venv.
  - The 15th was `test_make_check.py::test_the_clean_tree_is_passed`, because the tree was uncommitted at that point.
- **Left to CI** (they need role logins this host refuses): every `[on PostgreSQL]` case, including the new
  `tests/record/stuck_at_watch/test_rule_28.py[on PostgreSQL-*]` (4 cases) and the `[on PostgreSQL]` cases in
  `test_stuck.py` and `test_retried.py`, plus `tests/record/test_conformance.py::test_the_real_record_meets_the_contract`,
  which runs the new conformance points against PostgreSQL.
- **Collected count**: 12731 at the base, 12807 on my branch before the merge: 76 new, all mine.
  - 64 in the new folders;
  - 4 in `test_conformance.py` (3 broken records and 1 couldn't-check test);
  - 1 `test_it_is_taken_at_watch_and_report`, and 2 `test_a_row_at_watch_and_report_is_read`;
  - 8 from `tests/record/test_rows.py`, which parametrizes by index over `every_kind`, which now has 4 more entries;
  - less the 3 parametrized cases at Watch and report that the replaced tests no longer cover.

  After merging `origin/main` (#188 adds its own tests) the count is 12887. No test is skipped.
- `code-standards risk`: `normal`, so no vendor review was needed.
- `/code-review` (medium) found 4 nits:
  - The contract could pass a stop-named `stuck_on` that the conveyor can't build: fixed, see Concerns.
  - `is_stop_name` called `int` on unbounded text: fixed.
  - Two stale docstrings outside my allowed files: reported under Concerns.
- `make check`, run after this report was committed on the merged tree, with `SDS_TEST_DATABASE` set: `all checks:
  failed: tests`. Every other step passed: lint, format, types, recorded failures (0), areas, words, secrets, secret
  files, pins, and exception text. In tests, 12887 were collected and 11761 passed. The failures are the 14 host
  failures and the `fe_sendauth` setup errors listed above. `test_make_check.py::test_the_clean_tree_is_passed` also
  fails here, because it runs `make check` again on a copy, which hits the same refusal; the tree was clean. CI, which
  has the roles, is the proof that `make check` ends `all checks: passed`.

## Existing tests changed (each pinned the old behavior)

- `tests/orchestrator/stuck/test_the_entry.py`:
  - "refused at any stage but Release" is now "but Release or Watch and report", with the new message.
  - Added `test_it_is_taken_at_watch_and_report`.
- `tests/orchestrator/stuck/test_the_contract.py`: `NOT_RELEASE` is now `NOT_A_STUCK_STAGE`. The "passes" test is
  parametrized over Release and Watch and report, and the refusal test covers the other stages.
- `tests/orchestrator/retry_after_the_end/test_the_entries.py`:
  - `test_a_retry_at_watch_and_report_naming_no_stops_name_is_refused` expected `"merge"`, `"1"`, and the like to be
    refused at Watch and report. Under item 3 they now name a stuck entry.
  - I replaced it with `..._with_any_other_name_names_no_stop` (6 cases) and `..._with_a_name_that_isnt_text_is_refused`
    (2 cases), so the case count is the same.
  - This folder isn't in the handoff's list. The handoff's "any other the run finds" covers it.
- `tests/record/test_stuck.py` and `tests/record/test_retried.py`: "a row at another stage can't be read" now leaves
  out Watch and report. Each file adds `test_a_row_at_watch_and_report_is_read`. `test_retried.py`'s `REFUSED` text
  follows the new refusal.
- `tests/record/test_rule_23.py`: `_checked_when_made` assumed every retry name at Watch and report is checked when
  the entry is made. A non-stop name there now names a stuck entry, so the record's secret screen refuses a
  secret-shaped name, as it does at Release. The test now expects that refusal.
- `tests/record/test_conformance.py`: new broken records `TakesAStuckOfAReplyAtAnyStage`,
  `TakesAStuckOfAReplyInAnyRound`, and `ReadsEveryNumberAtWatchAndReportAsAStop`, each failed on its new point. Also
  `TakesAStuckOnlyAtRelease`, which can't pass: the samples' stuck entry at Watch and report makes it couldn't check.

## Files changed

- Source:
  - `src/sds/orchestrator/entries.py`, `place.py`, `stage_contract.py`
  - `src/sds/record/retried_check.py`, `stuck_check.py`, `samples.py`, `conformance.py`
- New tests:
  - `tests/orchestrator/stuck_at_watch/`: `conftest.py`, `test_rule_6.py`, `test_rule_11.py`, `test_rule_21.py`,
    `test_rule_23.py`, `test_rule_30.py`, `test_the_entries.py`, `test_the_contract.py`
  - `tests/record/stuck_at_watch/test_rule_28.py`
- Changed tests:
  - `tests/orchestrator/stuck/test_the_entry.py`, `test_the_contract.py`
  - `tests/orchestrator/retry_after_the_end/test_the_entries.py`
  - `tests/record/test_conformance.py`, `test_retried.py`, `test_stuck.py`, `test_rule_23.py`
- This report.

## Self-review

- **One home.** The stuck stages come from `RETRY_NAMES` through `STUCK_AT`. "Is a stop's name here" lives in
  `names_a_stop_at`. Nothing repeats `Stage.RELEASE` or a stage list for stuck.
- **What I left alone in `place.py`.** I didn't add a filter to `_stuck` for lifting retries. Its retries are those
  before the first stop, and a lift always comes after a stop, so the filter would be dead code.
- **`_limit_counts_from`.** Choosing by position gives the same answer as before for every record the base could
  hold. Positionally, ordinary retries come before the first stop and lifts come after one. Choosing by position just
  no longer depends on that ordering.
- **Nothing caught.** The conformance point's `except RefusedRetriedError` returns the problem by name, as its
  neighbors do.
- **Exceptions.** No exception text is read. Tests match `ValueError` messages with `pytest.raises(match=...)`, as the
  existing tests do, and code matches on types.

## Concerns

1. **Addition beyond the handoff's text: `STUCK_ON_A_STOPS_NAME` in `stage_contract.py`.** As written, item 5 would
   pass a Watch and report stage that gives out stuck on a call named, say, `"2"`. Item 3 then makes the conveyor's
   `Stuck(...)` raise `ValueError`: a crash, not a contract refusal. I added one contract problem, using the same
   helper as the entry, so the contract refuses what the record would. It refuses more and allows nothing new. HQ may
   want it removed and left to piece 2 instead.
2. **Stale docstrings outside my allowed files**, left for a follow-up. I didn't stop for them, because behavior is
   correct and they're documentation only. Build quality 7 does want them fixed.
   - `src/sds/orchestrator/record.py`, around line 27: `Record.add` says a retry names "a `Stopped` at Watch and
     report" only.
   - `src/sds/record/errors.py`, `RefusedRetriedError`: says "at Watch and report, a stop (D-153)" only.
   - `src/sds/watch_and_report/revert_deploy.py`, around line 27: "Stuck work at Watch and report isn't built yet".
     The record and contract now hold it; piece 2 builds the stage's side.
3. **`stop_number`** still calls `int` after `is_stop_name` accepts the name. A stop name of more than 4300 digits
   would raise Python's own `ValueError` there, not the stop message. It's still a `ValueError`, and no stop is ever
   numbered that high.
4. **Pieces 2 and 3.** `retry_the_work.unstored` and `retrying.stop_to_lift` already work with the more exact
   `names_a_stop`: a Watch and report retry of a stuck entry takes the ordinary path. Whether the Warden's act and the
   conveyor accept one is pieces 2 and 3's to build. Nothing of theirs was built here.
5. **PostgreSQL proof is CI's.** See the list under "Left to CI" above.

## Rules followed

- **5** (the flow runs one way): no move is added. Stuck at Watch and report holds the work where it stands, and the
  retry runs the stage again in the same round.
- **6** (every stage is accounted for): `Place.stuck` names the stuck entry at Watch and report, and the Warden's retry
  answers it (`test_rule_6_*`). The stage's line for the round stays unwritten while it's stuck, as at Release.
- **21** (work never waits silently): stuck work at Watch and report counts from its arrival. The Warden's retry that
  answers it restarts the limit from the retry's time. A retry after a stop or after the close restarts nothing. The
  last counting retry, whether an answer or a lift, is the one used (`test_rule_21_*`). Raising it as an alert is
  piece 3's.
- **30** (outside input is checked before use): the revert's reply comes from outside. A stuck entry is taken only
  when its reply is in the record at the same work, stage, and round. One naming a Release reply is refused, and the
  entry holds none of the reply (`test_rule_30_*`, plus the conformance point).
- **9** (a breaking change can be rolled back): this lets a refused rollback be recorded and retried, not lost. The
  revert itself is piece 2's.
- **10** and **27**: don't apply. Nothing here touches acceptance or the candidate's fingerprint.
- **36** (a rolled-back change is held): unchanged. Held is still Watch and report's alone, in the contract and the
  entry. In the samples, the hold follows the retried revert.
- **11** (the record names who acted): the stuck entry at Watch and report is the instance's only, and the retry the
  Warden's only (`test_rule_11_*`).
- **28** (only ever adds): the record keeps the stuck entry and the retry and refuses a stuck entry that names no
  reply, adding nothing, in memory here and on PostgreSQL in CI (`tests/record/stuck_at_watch/test_rule_28.py`). The
  samples, and so every record's conformance check, hold them. No migration is needed: `Stuck` and `Retried` rows have
  no stage constraint.
- **18** (the landlord holds the hosting credential): doesn't apply. No credential or landlord act is touched.
- **23** (a secret never appears in a log or the record): the stuck entry's `said`, and every refusal of the stuck
  entry or the retry, hold no reply text or call name (`test_rule_23_*`). A secret-shaped retry name at Watch and
  report is refused by the record's screen (`tests/record/test_rule_23.py`).
- **35** (the Warden's stop outranks everything): unchanged. A retry after a stop answers nothing and restarts nothing
  (`test_rule_6_a_retry_after_a_stop_leaves_the_work_stuck`, `test_rule_21_a_retry_after_a_stop_restarts_nothing`).

## Build qualities

1. **Every fact has one home.** `STUCK_AT` comes from `RETRY_NAMES`. `names_a_stop_at` is the one home of the
   stop-name-at-a-stage test, and `is_stop_name` of the stop-name shape. The contract uses the same helpers as the
   entries.
2. **"Couldn't check" isn't reported as fine.** A record that refuses the samples' stuck entry at Watch and report is
   couldn't check, not passed (`test_a_record_that_takes_a_stuck_entry_only_at_release_isnt_passed`).
3. **One part does one job.** Each new conformance point checks one thing. `_revert_and_its_reply` is a small shared
   builder.
4. **Parts talk through a stated contract.** The stage contract states and checks Watch and report's stuck. The record
   contract (conformance) has two new points, each failed by a broken record built for it.
5. **Tests prove behavior, and they run.** The rule tests fail on the base and pass now. No skip, no
   `recorded_failures` entry.
6. **Nothing dead stays.** `NOT_RELEASE` is gone. The `_stuck` filter was considered and left out, because it would
   be dead.
7. **A document says what the code does.** Every docstring in the files I changed is updated. Three outside them are
   left as Concern 2.
8. **A standard that matters is checked by a machine.** The conformance points make the record's Watch and report
   stuck behavior a machine check.

## Standards followed

- **Code Brain 5 (no secrets in logs or echo)**: no refusal or `said` text carries a reply's text or a call name, as
  the rule 23 tests and the conformance `refused(...)` probe show. No log line was added.
- **Code Brain 4 (never swallow an exception)**: nothing is caught and dropped. The one `except RefusedRetriedError`
  in conformance returns the problem by name.
- **Code Brain 3 (structured JSON logs)**: no log line was added.
- **`linting-formatting`**: `ruff format` and `ruff check` are clean. `make check` runs them again.
- **`ci-gate`**: `make check` is run before the push, and CI runs the PostgreSQL cases.
- **`testing-strategy`**: rule tests come first in the new structure. Ordinary tests cover the contract and the
  entries, and broken-record tests cover the conformance points.
- **Concerns the standards don't cover**: none beyond those above.
