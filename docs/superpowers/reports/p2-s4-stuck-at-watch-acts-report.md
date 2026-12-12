Outcome: done

# Report: the Warden's retry and close of stuck work at Watch and report (R2 piece 3)

Branch `hq/p2-s4-stuck-at-watch-acts`, based on `f134f11`, with `origin/main` (`658f662`, #189) merged in.

## What I built

1. **The conveyor ends closed stuck work at Watch and report** (`conveyor.py`, `_waits_for_the_warden`).
   Stuck work waits for the Warden only while it hasn't ended. Once the Warden has closed it, the
   step goes on as for any ended work at Watch and report. Nothing is out (the stuck call has its
   reply), so the step runs the stage with `Given.ended`. The stage gives its line from the kept delete
   replies, and the next step finishes the work. Work stuck at Release is unchanged: closed, it takes
   `_after_the_end` before this function is reached (`step`'s order). Work that is stuck and not
   ended still waits, as `STUCK`.
   - The revert's calls and ended work. For stuck work, none of the revert's calls is out: the
     stuck entry names a call that has its reply. For ended work, the stage never reaches the health
     read or the rollback, because `read_again` gives None once the work has ended. So the close of
     stuck work asks no `REVERT`, `REVERT_HEAD`, `REVERT_DEPLOY` or `REVERT_READ`, and the rule 25
     test proves no station is asked anything at all. I didn't stop them in `_ended_read`. That would
     change the decided case where the work was *waiting* with a write out (see Concerns).
2. **The close's account says where the rollback stood** (`stage_account.py`). It's checked before
   the deployed-check. Stuck on the rollback's write: "the revert wasn't written; the app is still
   running the failed release". Stuck on the head read before the revert's deploy, or on that
   deploy: "the revert <commit> was written but not deployed; the app is still running the failed
   release". Each round branch follows: "Watch and report left the round branch X" for one in
   `branches_left`, and "Watch and report deleted the round branch X, or found it gone" for the
   others. With no round branch, it says "Watch and report left no round branch".
   - The one helper is `sds.watch_and_report.revert.revert_written(given, stuck_on)`. It names
     each call of `CHAIN` as it's called in the round (`chain_after_retries`), and matches
     `stuck_on` against every try's name (`try_name`). A name renamed after a retry is matched too.
     The write step gives None. The deploy step gives the revert commit, read from the rollback's
     kept reply through the same `answered` path `reverted` uses (both now share `_written`). Any
     other name, or a deploy step whose rollback reply names no revert, raises
     `UnplacedStuckError` by name.
3. **The retry is unchanged in logic.** Tests drive it through the real `retry_the_work` path. A
   retry is taken for each of the three cases, restarts the limit, and the stage asks again from
   the stuck call. A retry of work *waiting* at Watch and report stays refused (already proven by
   `tests/orchestrator/close_waiting/test_who_may_act.py`; `is_waiting_at_release` is unchanged).
4. **Docstrings** now name the three stuck cases at Watch and report: `retrying.py` (module
   docstring and the `NOT_STUCK_OR_WAITING` text), `retry_the_work.py`, `closing.py`,
   `close_the_work.py`, `stage_account.py`, `conveyor.py` (module docstring and
   `_waits_for_the_warden`), and `instance/web/wardens_paths.py`. In `wardens_paths.py` I also
   corrected "Release's time limit" to "the time limit of the stage where the work stands": the
   close at Watch and report reads that stage's limit.
5. **The `Stuck` entry's docstring** (`entries.py`) now says a refused rollback wrote no revert. It
   also says a moved head or a refused deploy left the revert written and not deployed. Either way
   the app is still running the failed release.

## Tests and checks

- **Base count:** `make check` at `f134f11` collected 13,260 tests (12,134 passed). The rest
  failed on this host's `fe_sendauth` only.
- **Now:** 13,416 collected, a rise of 156. 79 are mine: the folders I touched went from 76 to 155
  tests (`tests/orchestrator/watch_and_report/stuck`, `tests/watch_and_report/stuck`,
  `tests/instance/stuck`, and the two edited refusal-text files). The other 77 come from merging
  `origin/main` (#189).
- **Rule tests fail against the base on an assertion.** I put `f134f11`'s `src/` back and ran the
  rule files: 38 failed, all on assertions, with no import or collection error:
  - rule 6 (10): the close's account, branch left, renamed call after a retry;
  - rule 21 (12): one pass ends it, a second pass adds nothing, never past its limit once ended,
    and the alarm raises nothing (`STUCK` came back instead of `RAN` or `FINISHED`);
  - rule 23 (1), rule 25 (6), rule 30 (3), rule 35 (3), rule 36 (3).
  - I then made the rule 30 branch-left test also assert that the account names the branch, so it
    fails at base too.
- **Rule tests that pass at base, as they should.** They prove behavior item 3 says must not change:
  - rule 9 (3): the retry asks again from the stuck call, and doesn't read health again;
  - rule 21: a retry restarts the limit (3); a retry after a close or a stop is refused and
    restarts nothing (6); stuck work that isn't closed is past its limit and raised, on the
    conveyor (3) and by the alarm (3).
- **Database tests:** `tests/orchestrator`, `tests/watch_and_report` and `tests/instance` ran
  locally with `SDS_TEST_DATABASE` set to `sds_test_hq_w_551`: 4,019 passed. 453 errors and 4
  failures, all `fe_sendauth`, are the tests that log in as their own roles. Among them are
  `tests/orchestrator/held_updates/*`, `cancel/test_with_the_login_checker.py`,
  `cancel_held/test_after_the_lift.py`, `tests/instance/web/wardens_paths/*` and
  `tests/instance/web/test_health.py`. Before my change the same folders gave the same host errors
  and nothing else. CI is the proof for those.
- `ruff check`, `ruff format --check` and `pyright` (orchestrator, watch_and_report, instance):
  clean.
- `code-standards risk`: **normal**, so no vendor review was needed.
- `/code-review` (medium, `origin/main...HEAD`): 3 nits, each checked and none needing a change.
  - Does "left" in the account contradict the deletes that follow? No: the stage deletes the
    round branches before any read, so every delete has its answer before work can be stuck.
  - The close raises on a call it can't place. That's intended ("refused by name"); see Concerns.
  - Could closed stuck Release work reach the new condition? No: `step` sends ended work at Release
    to `_after_the_end` first.
- **Final `make check`** on the committed tree. Passed: lint, format, types, areas, words,
  secrets, secret files, pins, exception text, and recorded failures (0). Failed: `tests` only,
  13,416 collected and 12,281 passed. All 1,135 failures and errors are `fe_sendauth` from this
  host's `pg_hba`, in database-backed files. That's the base's 1,126, plus 9 in
  `tests/record/settings/`, which came with the merged #189. A full `pytest -rfE tests` run shows
  none of them in a file this change touches. CI is the proof for those.
- **Type fixes before that run:** an earlier `make check` found 3 pyright errors in my new tests,
  in `test_rule_25.py` and `test_rule_6.py`. I fixed them in a follow-up commit.

## Files changed

- `src/sds/orchestrator/conveyor.py`: one condition, plus docstrings.
- `src/sds/orchestrator/stage_account.py`: the stuck account and a `_given` helper shared with the
  second close.
- `src/sds/watch_and_report/revert.py`: `revert_written`, `_written` (shared with `reverted`),
  `WRITE_STEP` and `DEPLOY_STEP`, and `UnplacedStuckError`.
- Text only: `retrying.py`, `retry_the_work.py`, `closing.py`, `close_the_work.py`, `entries.py`,
  `instance/web/wardens_paths.py`.
- New tests in `tests/orchestrator/watch_and_report/stuck/`: `test_rule_9.py`, `test_rule_21.py`,
  `test_rule_23.py`, `test_rule_25.py`, `test_rule_36.py`, and `test_the_account.py`.
- Tests added to `tests/orchestrator/watch_and_report/stuck/`: `test_rule_6.py`, `test_rule_30.py`,
  `test_rule_35.py`, and `conftest.py` (`close`, `wardens_retry`, `stuck_again`, the expected texts).
- New `tests/watch_and_report/stuck/test_the_revert_written.py`.
- Tests added to `tests/instance/stuck/test_rule_21.py`.
- **Existing tests changed for pinned text (item 4):** `tests/orchestrator/retry/test_retrying.py`
  (`test_each_refusal_says_its_own_text`) and `tests/orchestrator/waiting/test_who_may_act.py`
  (`test_the_new_refusals_say_their_own_text`). Both pin `NOT_STUCK_OR_WAITING`, which now reads
  "the work isn't stuck at Release or at Watch and report, or waiting at Release past its time
  limit".
- **A test docstring corrected (item 5's false statement):** `tests/orchestrator/stuck_at_watch/conftest.py`.
  It said a moved head meant no revert was written.

## Self-review

- The conveyor change is one condition. The ended path it reuses is the D-152 path that other closed
  work at Watch and report already takes, so no new path was added.
- I placed the tests in `tests/orchestrator/watch_and_report/stuck/` rather than
  `tests/orchestrator/stuck_at_watch/`. The first holds piece 2's harness, which drives the real
  stage to each stuck case, and the close and the account need the real stage's replies. The
  `stuck_at_watch` harness adds a hand-made "revert" call that `CHAIN` doesn't hold.
- The account names the revert commit. It comes from GitHub's reply, read strictly as a commit by
  `revert_call.read_reply`, so it isn't GitHub's text. No account carries a head, a `Why`, a
  landlord `Refusal` value, or the marker; tests check each.

## Concerns

1. **Write calls still out when waiting work is closed.** The handoff asked me to stop the revert's
   calls for ended work "if they could be" asked. For stuck work they can't be, and the tests prove
   it. For work *waiting* at Watch and report with the rollback or the revert's deploy still out,
   the conveyor still asks that write again after a close. That's the decided D-152/D-154
   behavior, pinned by `tests/orchestrator/close_waiting/test_the_revert.py` and
   `test_the_revert_deploy.py`. I left it alone. If HQ wants ended work to ask none of the revert's
   calls in every case, that's a change to a decision and its tests.
2. **An unplaced stuck call raises; the close doesn't return a refusal.** `UnplacedStuckError`
   raises out of `close_the_work`, so nothing is stored and the error has a name. The close path has
   no `Refusal` member for it, and adding one would touch `sds.intake.answers`, which is outside the
   stop points. The case can't arise from the stage's own `Stuck` entries: they are only ever the
   names `CHAIN` gives.
3. **Try-name matching in two places.** `revert_written` matches a name against every try's name
   with the public `try_name`. `this_round.chain_after_retries` does the same match for retries with
   its private `_try_names`. Making it one helper would mean changing `this_round.py`, which isn't
   on the handoff's list of files, so I didn't. A small follow-up could expose `_try_names` and use
   it in both places.
4. **The stage's own line names a left branch's head.** The line after the close comes from
   `branches.py` and names the head GitHub reports for a branch it left (D-148, read strictly as a
   commit). The close's account doesn't. The rule 30 test checks the line for outside words only in
   the deleted-branch case, and the account in both cases.

## Rules followed

- **5 (the flow runs one way):** the close ends the work at Watch and report. Nothing moves it
  back, and the retry asks only Watch and report's own calls again.
- **6 (every stage is accounted for):** the `Closed` entry is Watch and report's account, with item
  2's wording and each round branch. The stage then adds its own line once, and the work ends.
  Proven by `test_rule_6.py` (3 cases, branch deleted and branch left, renamed calls after a retry).
- **21 (work never waits silently, a retry is safe):** one pass ends closed stuck work; a second
  pass asks nothing and adds nothing. Once ended, it's never past its limit, and the alarm raises
  nothing. Stuck work that isn't closed stays past its limit and is raised. A counted retry
  restarts the limit; one after a close or a stop is refused and restarts nothing (`test_rule_21.py`
  in both folders).
- **25 (a module acts only on what the work names; a delete says what it deletes first):** the only
  delete is of the round branch the record names, under its `asked_to_delete` name, called before
  its reply. Ended stuck work asks nothing more (`test_rule_25.py`).
- **30 (outside input checked before use):** the revert commit in the account is read strictly from
  the module's own reply. No account or line carries a head, a `Why`, a landlord refusal, or
  GitHub's words (`test_rule_30.py`).
- **9 (a breaking change can be rolled back):** after a retry of a refused rollback, it's asked
  again and health isn't read again. After a retry of a moved head or a refused deploy, the revert
  isn't written again, and the head is read again before the deploy (`test_rule_9.py`, through the
  Warden's path).
- **10 (two acceptances):** doesn't apply. Nothing here touches acceptance.
- **27 (Release puts live the candidate Verify checked):** doesn't apply. Release is unchanged.
- **36 (a rolled-back change is held):** nothing is recorded as `Held` while the work is stuck or
  after the close (`test_rule_36.py`); a refused or undeployed revert isn't a rollback.
- **11 (the record names who acted):** the `Closed` and `Retried` entries name the Warden the
  checker names, and the stage's line names the instance. Paths unchanged.
- **28 (only adds to the record):** the close, the retry and the line are new entries, and nothing
  is edited.
- **18 (no instance holds the full hosting credential):** doesn't apply. No deploy is asked by
  ended work.
- **23 (a secret never reaches a log or the record):** GitHub's words, the stand-in for a secret in
  a reply, aren't in the `Closed` entry or the line (`test_rule_23.py`).
- **35 (the Warden's stop outranks everything):** under the stop, the step after the close is
  `HELD`, adds nothing and asks nothing. Once clear, the work ends with one line
  (`test_rule_35.py`).

## Build qualities

1. **One home:** the stuck call's place in `CHAIN` is read only in `revert_written`. The rollback's
   kept reply is read through `_written`, shared with `reverted`. The account reuses
   `branches_left`, and texts are constants. One exception is in Concerns 3.
2. **Couldn't check isn't fine:** a stuck call the helper can't place raises by name and is never
   guessed.
3. **One job per part:** the conveyor's condition, the account's `_stuck`, and the helper are each
   small.
4. **Contracts:** the stage contract is unchanged. Ended work runs through `contract_problems` as
   before.
5. **Tests prove behavior and run:** 79 new tests, none skipped, and the rule tests fail against
   the base on assertions.
6. **Nothing dead:** the three lines `reverted` used to read the rollback moved into `_written`,
   which both callers use.
7. **Documents say what the code does:** item 4's and item 5's docstrings, plus the
   `wardens_paths` time-limit wording and the `stuck_at_watch` conftest docstring.
8. **Machine-checked standards:** `make check` (ruff, pyright, words, exception text, areas) runs
   over all of it.

## Standards followed

- **Code Brain 5 (never echo secrets or bodies):** no account, line, step reason, or error carries
  a reply's, GitHub's, or the landlord's text. `UnplacedStuckError` names the work only.
- **Code Brain 4 (never silently swallow an exception):** nothing is caught. An unplaceable case
  raises `UnplacedStuckError`, and the helper catches nothing.
- **Code Brain 3 (structured JSON logs):** no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** ruff and pyright are clean, and
  `make check` is the gate. Tests are behavioral, through the real conveyor, the real close and
  retry paths, and the alarm.
- **Not covered by the standards section:** none beyond the above. No infrastructure, network call,
  or credential is touched.
