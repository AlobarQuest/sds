Outcome: done

# Report: p2-s4-unknown-before-retry (W-556)

Branch `hq/p2-s4-unknown-before-retry`, from `origin/main` at `d452f9f`. It's step 4, Watch and report, built to
D-157 A and HQ's answer to my question (1(a) and 2(a), with the scope change dated 2026-12-12).

## What I built

1. **The retry accepts work waiting on a failed health read when the before answer is unknown.** The case lives
   in one place, `watch_and_report/health_after.py`:
   - `FailedHealth(failing_before, statement, retried)` has two properties, `rolls_back` and
     `waits_for_the_retry`.
   - `health_failed(given)` reads that round's failed health read from the record alone. It takes the latest try's
     reply, only when the module itself gave it. It reads that reply strictly, against the host and path its own
     `Called` asked (rule 30). It never reads exception text.

   `waiting.waits_for_the_wardens_retry(place, kept, past)` covers work waiting at Watch and report past its limit
   when three things hold: the latest reply where the work stands is the health read's, `health_failed` finds a
   failed read, and `waits_for_the_retry` is true (before is None, there's no statement, and it hasn't been retried
   yet). `retrying.refusal_to_retry(place, past, kept)` accepts that case.

   **Refusal choice:** I extended `NOT_STUCK_OR_WAITING`'s fixed text instead of adding a new `CantRetry`. The model
   gives a retry to none of the refused waiting cases: already failing, a statement, another commit, a read that
   couldn't check, or a second retry. One fixed refusal covers "nothing here for the Warden to retry", and the
   existing test of a Watch and report waiting retry keeps its meaning.

2. **The retry's entry and clock.**
   - `_Retry.made` names `place.replied.call_name`, which in this case is the health read's reply: `HEALTH`, or its
     try name if a later try failed.
   - `place._answers_what_it_names` now counts a `Replied` at the retry's stage, so Watch and report's limit
     restarts (D-146).
   - A second retry is refused in two ways. Within the restarted limit it gets `NOT_STUCK_OR_WAITING`. Past that
     limit it's refused too, because `retried` is now true.
   - In the race, the losing retry is found already done (`STORED`), and the record holds one `Retried`.

3. **The stage rolls back after that retry.** `revert.rolls_back` moved to `FailedHealth.rolls_back`, its one home.
   It's true when there's no statement and either before is False, or before is None and a `Retried` names a try of
   `HEALTH` at Watch and report in this round (`place.retried_here`).
   - `health_after` then takes the existing `reverted` path: revert, head read, deploy, running-commit read, hold.
     A refusal there is stuck, as D-158 and D-162 say.
   - The health read keeps its name and its kept reply, so the health address isn't asked again. The retry names no
     step of `revert.CHAIN`, so it renames nothing.
   - `HealthFailedError` now takes the `FailedHealth`. It keeps `.failing_before`, and for None with no statement
     its text says "the work waits for the Warden's retry, which asks for the rollback and the hold".

4. **The close's account.** In `stage_account._watch_and_report`, after the stuck case, `_left_live(failed)` places
   the case:
   - True gives "…it was already failing before the merge; no revert was written, and the release stays live".
   - None with no statement and no retry gives "…SDS couldn't say whether it was failing before the merge; no revert
     was written, and the release stays live".

   The branch lines follow, through `_branches`, which is now shared with the stuck account. Any other failed health
   read returns None and keeps the running-commit account: one whose rollback was asked, or a statement case. See
   Concerns.

5. **Docstrings.** I updated the text in `retrying.py`, `retry_the_work.py`, `waiting.py`,
   `watch_and_report/__init__.py`, `watch_and_report/stage.py`, `revert.py`, `health_after.py`, `place.py`
   (`Place.replied` and `limit_counts_from`), and `instance/web/wardens_paths.py`. Each names this retry where it
   names the others.

**Changes within HQ's scope amendment:**
- `RETRY_NAMES[WATCH_AND_REPORT]` is now `(Stuck, Replied, Stopped)`, and `Retried`'s docstring and the
  `RETRY_NAMES` comment say so.
- `Record.add`'s docstring says the same.
- `retried_check.py` has a new docstring and new `NAMES_NOTHING_TO_RETRY` text.
- `one_act.take` calls `may(place, kept, at)` at both call sites. The `may` functions in `cancel_my_work.py`,
  `close_the_work.py` and `lift_the_hold.py` take `_kept` and ignore it.

## Scope: files outside the handoff's original list

| File | Why |
|---|---|
| `src/sds/orchestrator/entries.py` | HQ 1(a). `RETRY_NAMES` at Watch and report gains `Replied`, and the comment and `Retried` docstring change. I left the `ValueError` text "…or the Release reply it retries" as it was: changing it would break three existing tests that pin it. |
| `src/sds/orchestrator/record.py` | HQ 1(a). `Record.add` docstring only. |
| `src/sds/record/retried_check.py` | HQ 1(a). Docstring and `NAMES_NOTHING_TO_RETRY` text. **Also one code change HQ didn't list:** a retry whose name is a stop's name (`names_a_stop`) now matches a `Stopped` only, and any other name matches only a `Stuck` or a `Replied`. Without it, adding `Replied` to Watch and report would let the record take a stop-named retry that matches a reply named "2". The existing test `test_a_retry_at_watch_and_report_naming_no_kept_stop_there_is_refused[a reply of its name]` would then fail. This change keeps what a stop's name means, as condition (2) requires. |
| `src/sds/orchestrator/one_act.py` | HQ 2(a). `may(place, kept, at)` at both call sites, plus the `Act` docstring. |
| `src/sds/orchestrator/cancel_my_work.py`, `close_the_work.py`, `lift_the_hold.py` | HQ 2(a). Their `may` takes `_kept` and ignores it; the docstrings say so. |
| `src/sds/watch_and_report/stage.py` | Docstring text only (item 5): it names the rollback after the retry. It sits in `src/sds/watch_and_report/`, which the handoff lists by directory. |
| `docs/superpowers/reports/p2-s4-unknown-before-retry-question-answered.md` | My question, renamed by HQ when it answered. It's committed as the repo's other `*-question-answered.md` files are. No unanswered question file is in the PR. |

No migration, no new entry kind, no `stage_contract.py` change, and no `closing.py` change: no test needed one.
Nothing under `identity_and_secrets` changed.

## Tests and checks

**Collected count:** 14788 at base `d452f9f` (`pytest --collect-only`, before any change). It's 14849 now, up 61:

- 38 in the new `tests/orchestrator/watch_and_report/unknown_before/`: `test_rule_6`, `test_rule_9`,
  `test_rule_11`, `test_rule_21`, `test_rule_23`, `test_rule_30`, `test_rule_35`, `test_rule_36`, and
  `test_who_may_retry`.
- 14 in the new `tests/watch_and_report/test_the_failed_health.py`: stage-level raise text, rollback after the
  retry, and the `FailedHealth` truth table.
- 9 in `tests/record/test_retried_check.py`: the record takes a Watch and report reply, refuses one in another
  round, and `names_a_stop_at` is unchanged (condition 2).

No test is skipped.

**Rule tests against the base.** I ran the new tests against unchanged `src/` before writing any code: 29 failed
and 36 passed.

- **Fail on an assertion (the act refused, or the account differs):** every rule test of the retry path and of the
  close account. That's rule 9 (after the retry, refused revert, refused deploy), rule 36 (held after the retry),
  rule 11, rule 21 (restarts the limit, asks nothing twice, second retry within and past the limit, the race),
  rule 23 (stuck after the retry), rule 35, and rule 6 (all three close accounts). The record tests of a Watch and
  report reply also fail on base, as do `test_who_may_retry`'s cases, which fail by the record refusing the hand-added
  `Retried`.
- **Fail by an exception, not an assertion:** `test_rule_21_a_retry_after_the_wardens_close_restarts_nothing` and
  `…after_a_stop_restarts_nothing`. On base the record refuses the hand-added `Retried` with
  `RefusedRetriedError`. They guard behavior this change makes possible.
- **Pass on base by design:** these pin the "before the retry" state the change must keep. They are
  `test_rule_9_before_the_retry_nothing_is_reverted_or_held`,
  `test_rule_21_unknown_before_work_waits_and_is_alerted_only_past_its_limit`,
  `test_rule_36_unknown_before_work_has_no_hold_before_the_retry`, both
  `test_rule_6_the_closed_work_ends_with_no_revert_and_no_read_again`, both `test_rule_23` refusal and close cases,
  and both `test_rule_30` cases.

**Existing tests changed, and why:**
- `tests/orchestrator/retry/test_retrying.py` and `tests/orchestrator/waiting/test_who_may_act.py`: they pin
  `NOT_STUCK_OR_WAITING`'s text, which item 1 extends. The `refusal_to_retry` calls also take the new `kept`
  argument, passed as `()`.
- `tests/orchestrator/retry/test_retry_the_work.py`: the monkeypatched `refusal_to_retry` lambda takes `kept`.
- `tests/record/test_retried.py`: `REFUSED` pins `NAMES_NOTHING_TO_RETRY`, whose text HQ allowed changing, and its
  docstring.
- `tests/record/test_retried_check.py`: docstring only, plus the new tests above.
- `tests/orchestrator/close_waiting/test_who_may_act.py`: docstring only. It said "the Warden's retry stays
  Release's", which is no longer true.
- `tests/orchestrator/watch_and_report/conftest.py`: `Watching` gains `statement` for each `Made`, so the conveyor
  tests can build a candidate with a statement. The unused `candidate` import went.

**Local runs:**
- The changed areas without PostgreSQL pass: `tests/orchestrator/watch_and_report`, `tests/watch_and_report`,
  `tests/orchestrator/retry`, `waiting`, `close_waiting`, `stuck_at_watch`, and the record's retried tests (682
  passed).
- I ran `tests/orchestrator`, `tests/record`, `tests/watch_and_report` and `tests/instance` with
  `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_556`: 4601 passed. Every remaining failure and
  error is `fe_sendauth: no password supplied`, from the tests that log in as their own roles. That's the host's
  `pg_hba`, not this change, and CI is the proof for those. They are `tests/record/test_rows.py`, `test_rule_11`,
  `test_rule_23`, `test_rule_26`, `test_rule_28`, `test_rule_29`, `test_migrations.py`, `test_engine.py`, and the
  PostgreSQL halves of `tests/record/test_retried.py`. They also include `tests/instance/web/client_paths/*`,
  `wardens_paths/*`, `test_health.py`, and the `*_on_the_record` / `*postgresql*` tests in `tests/orchestrator`.
- `make check`'s other steps all pass when run alone: lint, format, types, areas, words, secrets, secret files,
  pins, and exception text.
- The final `make check` result is at the end of this report.
- `code-standards risk --repo .` gives `normal`, so `vendor-review` wasn't needed.
- `/code-review` (high) gave three findings:
  - A line over 100 columns in `tests/record/test_retried.py`. Fixed.
  - A nit: the retry names `place.replied` while the check reads the health read's latest try. Fixed:
    `waits_for_the_wardens_retry` also requires the latest reply where the work stands to be the health read's, and
    `test_work_whose_latest_reply_isnt_the_health_reads_waits_for_no_retry` shows it.
  - A nit: `_left_live` infers "no revert was written" from `failing_before is True` and doesn't read the record.
    Not changed: `FailedHealth.rolls_back` is false for True, so the stage never asks for the rollback. Both read
    the same `FailedHealth`, so a change to the rollback rule changes both together.

## Self-review

- **One home.** The case is `FailedHealth`, and reading it from the record is `health_failed`. "Names the health
  read" is `names_the_health_read`. The stage, the retry's check, and the close's account all use them; nothing is
  copied. `revert.rolls_back` is gone, so no code is left dead.
- **The act's check reads the same entries the act adds from** (2(a)), so there's no second read and no extra
  couldn't-check path.
- **Couldn't check is never "fine".** A health reply that isn't the module's, can't be read, or is about another
  address gives no case, so the retry is refused; rule 30's test shows it. `failing_before` None stays None.
- **No branch on exception text.** The exception text check passes.

## Concerns

1. **A close of a candidate with a statement keeps the running-commit account.** This is False or None before, with
   a statement: D-154 addition 3's case, a later piece. Item 4 says "one helper places the case, and refuses by name
   a case it can't place". I didn't make `_left_live` raise for this case. A raise inside `Act.made` escapes `take`,
   so the Warden couldn't close work the stage already can't move. The close is accepted today, so I kept today's
   account (`test_the_close_of_unknown_before_work_with_a_statement_keeps_the_running_commits_account`). An account
   for that case belongs with addition 3. If HQ wants the close refused or raised there, it's a one-line change in
   `_left_live`.
2. **`Retried.__post_init__`'s `ValueError` text** still says "…or the Release reply it retries", though a reply at
   Watch and report now counts too. Three existing tests pin it, and HQ's scope named only the docstring and the
   comment. It's worth correcting in a later text pass.
3. **The record now takes a `Retried` naming any kept reply at Watch and report,** as HQ chose. Only the Warden's act
   narrows it to the failed health read. `place._answers_what_it_names` counts any `Replied` of the retry's name, so
   a `Retried` written by something other than the act, naming another reply, would restart the limit. Today only
   the act writes `Retried`. `FailedHealth.retried` counts health-read names only, so such an entry would restart
   the limit but never ask for the rollback.
4. **`FailedHealth.retried` counts every retry in the round that names the health read**, including one kept with
   no effect after a stop. That matters only if stopped, non-ended work at Watch and report could run the stage
   again. Today it can't: the only way out of such a stop is a close, and closed work reads nothing again.

## Rules followed

- **5 (one-way flow):** nothing returns to an earlier stage. The retry and the rollback stay at Watch and report in
  the same round.
- **6 (every stage accounted for):** the close of a failed health read with no rollback is one `Closed` whose account
  says the check failed, what SDS could say of before, that no revert was written, that the release stays live, and
  each branch. The stage adds only its ended-work branch line, one line in all (`test_rule_6`).
- **21 (no silent wait; safe to run twice):**
  - Before the retry the work waits with no entry and is alerted only past the limit.
  - The retry restarts the limit (D-146).
  - A step run again with the rollback out asks nothing twice.
  - A second retry is refused within or past the restarted limit; in a race, the loser is found already done.
  - Retries after a close or a stop restart nothing (`test_rule_21`).
- **25 (a module acts only on what the work names):** the rollback after the retry is the existing `reverted` path,
  which may act on the work's member alone and deletes nothing. The health read acts on nothing.
- **30 (outside data checked):** `health_failed` reads the health reply strictly, against its own call's host and
  path, and only the module's own reply. A reply about another address gives no case, and the retry is refused
  (`test_rule_30`).
- **9 (a breaking change never rolled out):** before the retry nothing is reverted. After it, the revert is written,
  deployed, and checked, and the work is held. Refusals are stuck as D-158 and D-162 say. The health address is read
  once in all (`test_rule_9`).
- **10, 27 (two acceptances; the candidate Verify checked):** not touched. This works after Release.
- **36 (a rolled-back change is held):** after the retry the rollback ends in `Held`, and the work stays held
  (`test_rule_36`).
- **11 (the record names who acted):** the `Retried` names the Warden the checker names (`test_rule_11`).
- **28 (add only):** the change only adds entries: `Retried`, then the rollback's calls, replies and `Held`. Nothing
  is edited or removed.
- **18 (no instance holds the full hosting credential):** the revert's deploy goes through the existing secret-store
  module call to the landlord. Nothing new touches a credential.
- **23 (secrets stay out of the record and logs):** no account, refusal, error, or stuck entry carries the health
  reply's address, its reason, or GitHub's words (`test_rule_23`). The new texts are fixed words.
- **35 (the Warden's stop outranks everything):** under the stop, after the retry, the rollback isn't asked and
  nothing is added. Once the stop is clear the work goes on to the hold (`test_rule_35`).

## Build qualities

1. **One home:** `FailedHealth`, `health_failed`, `names_the_health_read`, `waits_for_the_wardens_retry`, and
   `RETRY_NAMES`. `rolls_back` moved rather than being copied.
2. **Couldn't check isn't fine:** an unreadable or foreign health reply gives no case, and None before stays None.
3. **One part, one job:** each new helper is a few lines. `refusal_to_retry` stays under the complexity limit.
4. **Stated contract, checked:** `Act.may`'s new signature is typed, and pyright checks every act.
5. **Tests prove behavior and run:** 61 new tests, none skipped. The rule tests fail on the base as listed.
6. **Nothing dead:** `revert.rolls_back` and the unused test import were removed.
7. **Documents say what the code does:** every module docstring that names the Warden's retries now names this one.
8. **Checked by machine:** no new standard; the existing checks pass.

## Standards followed

- **Code Brain 5 (no secrets or full bodies echoed):** no new line, account, refusal or error text carries a reply's,
  GitHub's or the landlord's text. `test_rule_23` checks the address, the health reason, and GitHub's words.
- **Code Brain 4 (never swallow an exception):** the one new `except ValueError` in `health_failed` turns an
  unreadable ask into "no case", which means refused, with a "Not swallowed" comment as the repo does elsewhere. A
  case the account can't place is the deliberate fall-back in Concern 1, not a swallowed error.
- **Code Brain 3 (structured logs):** no log line was added.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and pyright pass. `make check` is
  the gate. The tests are behavior tests on the conveyor and at the stage, with no mocks beyond the repo's scripted
  stations.
- **Not covered by the handoff's standards:** none.

## Final `make check`

I ran `make check` after committing this report and merging `origin/main`, which had no new commits, with
`SDS_TEST_DATABASE` pointing at my own test database. It ended with `all checks: failed: tests`.

- Lint, format, types, areas, words, secrets, secret files, pins, and exception text all passed. The recorded
  failures list reports `0 failed`.
- I kept only the tail of the output. The last errors in it are `fe_sendauth: no password supplied`, from the record
  tests that log in as their own roles.
- In the full run of `tests/orchestrator`, `tests/record`, `tests/watch_and_report` and `tests/instance` above,
  every failure and error was that host error, apart from the four in `test_retried.py` that I then fixed.
- On this host `make check` can't pass, so CI is the proof for the tests step.
