Outcome: done

# p2-run-findings: close and retry at Verify, Release's deploy pause, the runbook

## What changed

- **Close and retry at Verify.** Work at Verify with no line, past Verify's time limit, now counts
  as waiting (`waiting.WAITS_AT` gains Verify). Work at Verify with its line waits for the client's
  acceptance, not for the Warden, so it doesn't count. The Warden may close waiting work, and the
  close is Verify's account (D-151). The work goes on to Watch and report, which names each round
  branch before it deletes it (D-148, rule 25). The Warden may retry waiting work as at Release:
  the retry names the latest reply (`RETRY_NAMES[VERIFY] = (Replied,)`). After it, every Verify read
  is asked again under the retry's name (`this_round.after_retries`), with its own tries, so the
  check runs again, and Verify's limit counts from the retry (D-135). A retry is refused after a
  close (closed) or a stop (stopped). Closing work stopped at Verify already worked (D-150).
- **`this_round.try_of`** reads which try of a call a name is, under any number of retries.
  Verify's member-checks pause now uses it too, so that pause still applies after a retry.
- **Release's deploy pause.** New setting `deploy_try_pause` in `src/sds/release/deploy_pause.py`:
  no default, 0 to 600 s. The wiring wraps the secret store station in `PausedReads`, inside
  `BackupsOffTheLoop`, and pauses only tries 2 and 3 of Release's deploy ask. At start, a check
  refuses the setting, naming it, unless 2 deploy pauses plus 3 `running_commit_read_pause` fit
  below `release_time_limit` (rules 20, 21, 32). The running-commit read already paused through
  `running_commit_read_pause`, so it's unchanged.
- **Runbook.** P1 now waits, in the same shell, until the container is running. There's a new R1:
  restarting the landlord service is stop, pull, start. In S12 the Warden's stop is placed before
  the token. S9 and S15 say the member's entry in the services file holds no commit. S0 lists the
  service tools. The secrets doc says the landlord is a "service" and has a row for
  `deploy_try_pause`. The example settings file has the new setting.

## Checks

- Touched areas (`orchestrator`, `verify`, `release`, `instance`, `record`, `watch_and_report`,
  `end_to_end`, `landlord/dev_kit`) against a local throwaway PostgreSQL: 8064 passed, end-to-end
  included.
- New tests: 5 rule tests in `tests/orchestrator/verify_waiting/`, all of which fail on the old
  code; 4 who-may-act tests at Verify; 8 deploy-pause tests; 7 rule 20 tests; 1 wiring test.
- `SDS_TEST_DATABASE=<local throwaway sds_test_hq_w_641> make check`: `all checks: passed`, 20116
  tests collected and 20116 passed (main's last count, in #276's report, was 20093). A first run
  failed on one pyright error in a new test (`account` may be None), which is now fixed.
- `code-standards risk`: `normal`. `/code-review` (medium): 3 nits, none changed (see Concerns).

## Concerns

- The deploy-pause fit check counts only the pauses, not the time Release's other calls spend.
  That matches #274's checks. It also leaves a read pause that alone doesn't fit to the read
  pause's own check.
- Rewrapping docstrings after the edits makes the diff of a few paragraphs bigger than their
  change.

## For HQ

- `src/sds/record/retried_check.py`'s docstring still lists the stages as Make, Release, and Watch
  and report. Its code reads `RETRY_NAMES`, so it takes a retry at Verify, and its refusal text now
  says "Make, Verify, Release, or Watch and report". I didn't edit it (record isn't mine). I did
  update `tests/record/test_retried.py`'s expected stages and text, which this change breaks.
- The Warden's `POST /retries` and `/closes` still have no caller outside tests (the run's
  finding); this piece doesn't add one.

## Calls

- Waiting at Verify means no line: work with Verify's line waits for the client, not the Warden.
- A retry at Verify asks every read afresh, not from the retried read on: "reruns Verify's check".
- The deploy pause holds tries 2 and 3, not the first: "a pause between tries".
- Setting name `deploy_try_pause`, ceiling 600 s, as `running_commit_read_pause`.
- In S12 I only reordered the stop and pointed the wait at P1. The onboarding bullet and S13 are
  as they were.
- The test database is `sds_test_hq_w_641`: this repo's tests take only `sds_test*` names.

## Rules followed

- 5: nothing returns to Decide; a close goes forward to Watch and report.
- 6: a close at Verify is Verify's account; the later stages add their nothing-needed lines.
- 21: the retry restarts Verify's limit; a repeat adds nothing; Release's pauses fit its limit.
- 25: after a close at Verify, the delete names its one branch before GitHub is asked.
- 30: the retry's fields and round are checked as before; nothing new arrives from outside.
- 9, 10, 16, 27, 34: Verify's checks are unchanged; a retry only asks the same reads again.
- 36: no change to holds.
- 11: the retry and the close name the Warden from the token checker.
- 28: only entries are added.
- 18: the deploy still goes through the landlord; the pause wraps the station.
- 23: no secret in the new setting, logs, or runbook commands; P1 still pipes values.
- 20, 32: `deploy_try_pause` has no default and a ceiling, and the instance refuses to start on a
  bad value, naming it.
- 35: the runbook places the Warden's stop before the token.

## Standards followed

- Code Brain 3: no new logging.
- Code Brain 4: no exception swallowed.
- Code Brain 5: no secret, token, or body logged; the refusal names settings, not values.
- Infra Brain 2, 591-593, and the BWS standards: no secret in git; the runbook moves values by ID
  through pipes.
- Memory: only the touched areas' tests and `make check` ran locally; CI runs the full suite.
