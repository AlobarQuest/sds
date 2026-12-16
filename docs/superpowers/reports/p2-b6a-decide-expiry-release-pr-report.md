Outcome: done

# B6a: Decide reminds and expires unanswered work; Release merges through a pull request

## What I built
- **Reminder and expiry at Decide (rule 21).**
  - A new required setting, `decide_reminder_after` (seconds), declared in `limit_settings.py`. The instance refuses to start when it isn't below `decide_time_limit` (`REMINDER_NOT_BELOW`).
  - `decide/expiry.py` decides what an unanswered wait calls for. Past the reminder time, the instance adds one `Reminded` entry. Past the limit, it adds an `Expired` entry naming the version's fingerprint.
  - Expiry gives an `EXPIRED` step, and the alarm raises a new `Condition.EXPIRED`. Decide then writes "nothing was needed", and Make, Verify, Release, and Watch and report each give their own "nothing was needed" line, as for a refusal (D-119). The member is left as it was.
  - An answer that arrives after `Expired` is refused with `CantAnswer.EXPIRED`. Waiting with only couldn't check is never expiry.
- **Release through a pull request.**
  - The reader gains three reads: `branch_rule` (`branches/{b}`, then `/protection`), `pull_requests`, and `tree`.
  - `pull_request_write.py` opens the round branch's PR, or finds the one it already opened, and merges it with a merge commit. It sends `sha` = the candidate.
  - The writer reads the rule first. No PR required: the fast-forward is unchanged. PR required without strict checks: `Why.NO_BEHIND_RULE`, and the work is stuck.
  - A refusal because the branch moved or the PR's head is off the candidate gives `BRANCH_MOVED`, and the work goes round again. Any other refusal gives `GITHUB`, and the work is stuck. An unknown outcome is settled by reading the PR.
  - A new answer, `Put.MERGED`, carries the merge commit, its tree, and the candidate's tree. Release is stuck when the two trees differ (`TREE_MISMATCH_LINE`). Otherwise its done line names the merge commit, and deploy, Watch and report's re-read, and rollback all use it.

## Checks
- CI `make check` on PR #233: `all checks: passed`, with tests passed (18036 collected, 18033 passed).
- `make check`, run locally:
  - lint, format, and types passed (1387 files);
  - tests: 17802 collected, 16623 passed;
  - recorded failures 0; areas, words, secrets, pins, image pins, and exception text all passed.
- The local "failed: tests" is environmental only:
  - 1178 errors are all `SDS_TEST_DATABASE isn't set`; there is no local PostgreSQL. The baseline had 1174; the 4 new ones are the two new sample kinds in parametrized record tests.
  - `test_the_clean_tree_is_passed` needs a committed tree.
  - CI runs both.
- Of the new or changed rule tests and behaviour files, 43 tests are collected. Of those, 23 are in `tests/decide/test_rule_21.py`, `tests/orchestrator/decide/test_rule_6.py`, and `tests/release/test_rule_27.py`. GitHub is faked everywhere.
- `code-standards risk` gave `normal`. I ran `/code-review` and fixed these findings: a long line, a garbled docstring, and a merged PR with another head being accepted (it now needs head == candidate, with a test). One finding I declined; see Concerns.

## Concerns
- **Edits outside my areas, needed by the new required setting and the new entry:**
  - `tests/instance/start/{conftest,test_the_instances_settings,time_limits/test_rule_20}.py`, `tests/instance/{test_rule_2,test_expired_alert}.py` (W-591's area);
  - `src/sds/instance/{alarm,wiring,the_instances_settings}.py`;
  - `src/sds/watch_and_report/{read_again,revert}.py` (they use the merge commit);
  - `src/sds/record/{bodies,samples}.py`;
  - `src/sds/change_manager/page_text.py`: an `EXPIRED` text, which a test requires for every `CantAnswer`.
- **Reading the rule needs `GET .../protection`, so the GitHub App needs Administration: read.** Without it, or when only a ruleset protects the branch, the read is couldn't check, which is retried and then waits at Release and alerts. Rulesets aren't read. That is safe, but a member whose branch only a ruleset protects will wait until this is added.
- `decide_time_limit` now effectively has a minimum of 2 s, because the reminder must be at least 1 s and below it.
- The review suggested raising the expiry alert from the record on every pass. I kept it step-based: `EXPIRED` isn't a going-on kind, so the runner stops on it and the alarm always sees it, just as it sees a refusal. Raising it from the record would re-alert on finished work on every pass.
- The Change Manager page shows `Reminded` and `Expired` with its generic entry rows (`record_reply._entry`). I added no new page line.

## My calls
- `Orchestrator.decide_reminder_after` defaults to None, meaning no reminder. The instance always sets it, and other callers that build an orchestrator keep working.
- A reminder gives a WAITING step with `waits_for_the_client`, so the alarm's existing wait alert covers it. No new message is sent.
- Expiry alerts through a new `Condition.EXPIRED`, and the alert says only the work and the version's number.
- The station takes the PR's head from `round_branch(work, round)`, the one home of the branch's name.
- The PR title is `SDS: {round branch}`. A merged PR is taken as merged only when its head is the candidate.
- Watch and report and rollback read the merge commit through `release/merged.merge_commit`, and fall back to the candidate's commit.

## Rules followed
- 1, 7: expiry is never an approval; an answer after `Expired` is refused and recorded nowhere as an approval.
- 2: a wait past the reminder adds a record entry and the alarm's wait alert, and SDS never acts for the client.
- 8: the reminder time and Decide's limit are instance settings, not the client's.
- 31: `Expired` names the version's fingerprint; the stage checks it against the stored version.
- 5: expiry ends the work forward; nothing returns to Decide.
- 6: expired work gets a nothing-needed line at every stage (test in `test_rule_6.py`).
- 21: reminder and expiry are timed, made once, and safe to run again; couldn't check waits and alerts. The PR write is safe to ask again, finding a PR it already opened or one that already merged.
- 25: the module acts only on the round's branch and the member's repository; the new reads go under the prefix permit.
- 30: GitHub's replies (rule, list, PR, trees) are read strictly; anything odd is couldn't check.
- 9, 10, 16, 34: Verify is unchanged; the merge goes in only while the default branch is at the commit Verify saw.
- 27: the merge commit's tree must equal the candidate's, or the work is stuck and nothing is recorded as live.
- 36: rollback reverts the merge commit that went live.
- 11: `Reminded` and `Expired` are made by the instance.
- 28: only new entries are added; no row is changed.
- 18: no hosting credential is touched; deploy is unchanged.
- 23: the token is only in the Authorization header and is scrubbed from every reason (test).
- 24: not touched.
- 35: the stop's precedence over the conveyor is unchanged.

## Build qualities
1. One home each: the setting is in `limit_settings`, the branch name in `round_branch`, and the refusal scrub in `refused()`.
2. A rule, list, or tree read that fails is couldn't check, never "no rule".
3. Small parts: `expiry.py`, `branch_rule.py`, `pull_request_write.py`, `merged.py`.
4. The put's reply contract gains MERGED with trees, checked by `put_call` and its tests.
5. Each behaviour and its failure paths has a test, and the tests run.
6. Nothing dead: `failing_before._merged` was removed in favour of `merged.landed`.
7. Module docstrings were updated for the new behaviour.
8. `make check` covers lint, types, words, and exception text.

## Standards followed
- Code Brain 5: nothing logs a token or a request body; reasons are scrubbed.
- Code Brain 4: no new swallow; failures raise `CouldntCheck` or give an answer.
- Code Brain 3: no new logging.
- Infra Brain 2, 591/592/593: no secrets, env files, or BWS tokens added; the secrets check passed.
- Infra Brain 211: the PR targets `main`.
- Roads: Ruff lint and format, the `make check` gate, and behaviour tests with GitHub faked.
