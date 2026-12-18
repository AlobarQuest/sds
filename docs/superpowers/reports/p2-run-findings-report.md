Outcome: done

# p2-run-findings: close and retry at Verify, Release's deploy pause, the runbook

## What changed

- **Verify.** Work at Verify past its limit with no line now waits (`WAITS_AT`). Work with Verify's
  line waits for the client, not the Warden. The Warden's close is Verify's account (D-151), and
  Watch and report then names each round branch before deleting it (D-148, rule 25). The retry names
  the latest reply (`RETRY_NAMES[VERIFY] = (Replied,)`). After it, every read is asked again under
  the retry's name with its own tries, and Verify's limit restarts (D-135). A retry after a close or
  a stop is refused. `this_round.try_of` reads a try's number under any retries, so the
  member-checks pause still applies after a retry.
- **Release.** New setting `deploy_try_pause`, with no default and a ceiling of 600 s. The secret
  store station (`PausedReads` inside `BackupsOffTheLoop`) pauses tries 2 and 3 of the deploy ask.
  At start, 2 deploy pauses plus 3 `running_commit_read_pause` must be below `release_time_limit`,
  or the instance refuses to start and names the setting. The running-commit read already paused.
- **Runbook.** P1 waits in its own shell until the container runs. New R1: a restart of the
  landlord service is stop, pull, start. In S12 the Warden's stop now comes before the token. S9
  and S15 say the member's entry holds no commit. S0 lists the service tools. The secrets doc says
  "service" and has a row for `deploy_try_pause`; the example settings file has the setting.

## Checks

- `make check`, run locally against a throwaway `sds_test_hq_w_641`: `all checks: passed`. 20116
  tests were collected and 20116 passed, end-to-end included. #276 had 20093.
- The 5 new rule tests in `tests/orchestrator/verify_waiting/` fail on the old code. Also new:
  4 Verify who-may-act tests, 8 deploy-pause tests, 7 rule 20 tests, and 1 wiring test.
- `code-standards risk`: `normal`. `/code-review` (medium) gave 3 nits; I changed nothing, see
  Concerns.

## Concerns

- The deploy-pause fit check counts pauses only, not other calls' time, as #274's checks do.
- Rewrapped docstrings make a few paragraphs' diffs larger than their change.

## For HQ

- `src/sds/record/retried_check.py`'s docstring still names Make, Release, and Watch and report. It
  reads `RETRY_NAMES`, so it already takes a Verify retry. I left it, since record isn't mine. I did
  update `tests/record/test_retried.py`, which this change breaks.
- The Warden's `/retries` and `/closes` still have no caller outside tests.

## Calls

- Waiting at Verify means no line; with a line the work waits for the client's acceptance.
- A Verify retry asks every read again, since the handoff says "reruns Verify's check".
- The deploy pause holds tries 2 and 3 and not the first, for "a pause between tries".
- The name `deploy_try_pause` and its 600 s ceiling match `running_commit_read_pause`.
- In S12 I only moved the stop and pointed its wait at P1; onboarding and S13 are unchanged.
- The test database is named `sds_test_hq_w_641`, since this repo's tests take only `sds_test*`.

## Rules followed

- 5, 6: a close goes forward; at Verify it's the stage's account, and later stages say nothing was
  needed.
- 21: a retry restarts Verify's limit, a repeat adds nothing, and Release's pauses fit its limit.
- 25: after a close at Verify, the delete names its one branch before GitHub is asked.
- 30, 11, 28: the retry's fields are checked as before, the Warden is named from the token, and
  entries are only added.
- 9, 10, 16, 27, 34, 36: Verify's checks and the holds are unchanged; a retry asks the same reads
  again.
- 18, 23: the deploy still goes through the landlord; no secret is in the setting, the logs, or the
  runbook's arguments.
- 20, 32: `deploy_try_pause` has no default and a ceiling, and the instance refuses to start on a
  bad one, naming it.
- 35: the runbook places the Warden's stop before the token.

## Standards followed

- Code Brain 3, 4, 5: no new logging, no exception swallowed, and no secret or value in a refusal.
- Infra Brain 2, 591-593, BWS: no secret in git; the runbook moves values by ID through pipes.
- Memory: I ran the touched areas' tests and one `make check` at a time; CI runs the full suite.
