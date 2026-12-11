Outcome: blocked

# Report: the stuck alarm says the stage once; a test name says what it now refuses (p2-s4-stuck-alarm-once)

Worker W-516. Branch `hq/p2-s4-stuck-alarm-once`, PR #157 (not merged). Based on `origin/main` `c06fb99`;
merging `origin/main` before the push found nothing new.

## What I built

1. **The stuck alarm's message** (`src/sds/instance/alarm.py`, the `Condition.STUCK` branch): it was
   `f"{work} is stuck at {stage}: {place.stuck.said}"` and is now `f"{work} is {place.stuck.said}"`.
   `Stuck.said` is now the one home of the text after the work's name, so the stage appears once:
   "work-a is stuck at Release; why is in the record, in the reply to the call merge". The title
   ("Work stuck at Release: work-a") doesn't change, and neither does `Stuck.said`.
2. **The test's name** (`tests/orchestrator/stuck/test_rule_28.py`):
   `test_rule_28_a_retry_naming_no_stuck_entry_is_refused_and_nothing_is_added` is now
   `test_rule_28_a_retry_naming_neither_a_stuck_entry_nor_a_release_reply_is_refused`. Its body
   doesn't change, and it still asserts that nothing is added. I dropped "and nothing is added" from
   the name because the full name would make the `def` line about 112 characters, and Ruff limits
   lines to 100. The file's docstring already says the refused retry adds nothing.
3. **The test that pins the message** (`tests/instance/stuck/test_the_alarm.py`): updated to the new
   text. `git grep 'is stuck at'` and `git grep 'why is in the record'` find no other test that pins
   the alarm's message. `tests/orchestrator/stuck/test_the_entry.py` pins `Stuck.said`, which didn't
   change.

## Proof

- CI: **no result.** The PR run `48768488123` (head `0df8d22`) has been `queued` since
  2026-12-11T10:57:33Z, and no runner has picked it up. The workflow runs on the self-hosted runner
  (`vars.CI_RUNNER`). Its last job, main's run `48765166365`, ended with `make check` **cancelled**
  at 10:37:19Z, which looks like the runner was lost mid-job. Since then no run in the repository
  has started. So the handoff's required CI run id and collected line aren't available yet. This is
  the only reason the outcome is blocked. The change itself is complete.
- Collected locally: `11105 tests collected in 1.00s`, equal to `c06fb99`'s count of 11,105.
- Local `make check`: lint, format, types, recorded failures (`0 failed`), areas, words, secrets,
  secret files, pins, and exception text **passed**. Tests **failed**, but only on PostgreSQL
  connections: every error and failure is `fe_sendauth: no password supplied` (see Concerns). Run
  without the database, the changed areas pass: `tests/instance` and `tests/orchestrator/stuck`
  had 826 passed, and their only errors and failures were the same database ones in the record and
  health tests.
- `code-standards risk --repo .`: `normal`. vendor-review isn't needed.
- `/code-review` (low): no findings.

## Files changed

- `src/sds/instance/alarm.py`: one line, the stuck alarm's message.
- `tests/instance/stuck/test_the_alarm.py`: the pinned message.
- `tests/orchestrator/stuck/test_rule_28.py`: one test's name.
- `docs/superpowers/reports/p2-s4-stuck-alarm-once-report.md`: this report.

## Self-review

- The `stage` variable is still used, for the title, so nothing is left dead.
- The message is still built only from the record (the stage and the call name). No reply text
  reaches it; `test_its_alert_copies_none_of_the_replys_words_or_the_steps` still passes.
- No other condition's message changed, and no behavior other than this text changed.
- Nothing lists the old test name: `recorded_failures.toml` and the other tests don't name it.

## Concerns

- **Blocked on CI's self-hosted runner.** See Proof. When the runner is back, run `48768488123` (or
  a re-run of it) is the proof to quote. My token can't list runners (HTTP 403), and fixing a runner
  is infrastructure work this handoff doesn't name, so I didn't touch it.
- **The handoff's local database setup doesn't work on this host.** `pg_hba` trusts only the
  `devon` role over TCP (`host all devon trust`). Every other role needs `scram-sha-256`. The record
  tests make their own login roles (`<db>_owner`, `<db>_running`) with no password, so on
  `localhost` they fail with `fe_sendauth: no password supplied`. The handoff says "no password is
  needed on this host", which is true only for `devon`. I didn't change the host's PostgreSQL
  setup. CI is the proof for the database tests. I created and dropped `sds_test_hq_w_516`, and no
  role or database under that name is left.
- `gh pr create` failed with GitHub GraphQL 504 errors, so I opened the PR through the REST API.

## Rules followed

- **5** (the flow runs one way): no flow change; only the alarm's text.
- **6** (every stage is accounted for): no change to what the record says about any stage.
- **21** (work never waits silently): stuck work is still raised as its own alert, with the same
  key, severity, and title. Only the message's wording changed.
- **30** (outside data is checked): no new input. The message reads only the record's stuck entry.
- **9, 10, 27, 36**: Release behavior is unchanged; these don't apply to an alert's text.
- **11** (the record names who acted): no record change.
- **28** (only adds to the record): no record change. The renamed rule 28 test still proves that a
  retry naming neither a stuck entry nor a Release reply is refused and adds nothing.
- **18** (no full hosting credential): nothing touches the landlord or a credential.
- **23** (secrets stay out): the message holds only the work's name, the stage, and the call name.
  No reply text and no secret reaches it.
- **35** (the Warden's stop outranks everything): unchanged; no acting path changed.

## Build qualities

1. **One home**: `Stuck.said` is now the one home of the text after the work's name. The alarm no
   longer repeats the stage itself.
2. **Couldn't check isn't fine**: a stuck step the record doesn't hold still gives couldn't check
   (`test_a_stuck_step_the_record_doesnt_hold_gives_couldnt_check`).
3. **One part, one job**: unchanged.
4. **Stated contract, checked**: the pinned-message test checks the alarm's text.
5. **Tests prove behavior and run**: the updated test pins the new text, and the count is still
   11,105.
6. **Nothing dead**: `stage` is still used for the title.
7. **A document says what the code does**: the test's name now says what the test proves.
8. **Machine-checked standards**: `make check`'s static checks pass, and CI covers the rest.

## Standards followed

- **Code Brain 5** (never log or echo secrets): the alarm's message holds no reply text and no
  secret.
- **Code Brain 4** (never silently swallow an exception): no handler changed.
- **Code Brain 3** (structured JSON logs): no log line added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: Ruff lint and format and the type
  check pass. The CI gate runs on the PR. The existing test that pins the changed text was updated,
  and no test was skipped or marked.
