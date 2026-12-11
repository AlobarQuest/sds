Outcome: done

# Report: the Warden's retry of waiting work restarts Release's time limit (step 4; D-146 A)

Worker W-506, branch `hq/p2-s4-d146-clock`, base `origin/main` `3708be9` (unchanged at merge time).

## What I built

- `src/sds/orchestrator/place.py`: `_answers_a_stuck` is replaced by `_answers_what_it_names`, which stays in
  `place.py`. A `Retried` counts for the clock when, before it in the record (positions, not times) and at its stage,
  round and call name, there is a `Stuck` (D-135), or a `Replied` whose stage is Release (D-146). Everything else in
  `_limit_counts_from` is unchanged: the end cut at the first stop or the close, `retried_here` at the arrival's stage
  and round, and the later of the arrival and the last counting retry. `Place`'s docstring for `limit_counts_from`
  now names D-146 and the `Replied` at Release. `_stuck`, `Place.replied`, `waiting.py`, `retrying.py`, the acts'
  code, and the record are unchanged.
- `tests/orchestrator/waiting/test_the_clock.py`: the test that pinned the old behaviour is flipped, and the module
  docstring says D-146 A. New tests, all written before the code (two failed before the change; see Tests):
  - a retry of waiting work restarts the limit: `limit_counts_from` is the retry's time, `past_limit` at the retry's
    time and at a full limit after it is `None`, and one second later it's past, since the retry. The work stays at
    Release.
  - the last of two counting retries of waiting work is where the limit counts from;
  - a retry of waiting work after a stop restarts nothing; after a close, nothing;
  - a retry naming a `Replied` at another stage (Verify) restarts nothing (entries given directly);
  - a `Replied` of the call name that comes after the retry doesn't make it count (entries given directly).
- `tests/orchestrator/retry/test_the_clock.py::test_a_retry_naming_no_stuck_entry_before_it_restarts_nothing`
  passed unchanged: no Release `Replied` of `SECOND_CALL` comes before its retry. I didn't rename or edit it.

### Scope amendment (asked in `p2-s4-d146-clock-question.md`, answered A by HQ)

Under D-146, the first retry restarts the limit. A second send of a waiting-work retry within that limit is now
refused as `CantRetry.NOT_STUCK_OR_WAITING` and adds nothing to the record. A second send of a stuck-work retry is
already refused the same way. HQ approved these three edits, and I made no others:

1. `tests/orchestrator/waiting/test_the_acts.py`: `test_a_retry_sent_again_with_no_new_reply_adds_nothing_more` is
   renamed `test_a_retry_sent_again_within_the_restarted_limit_is_refused_and_adds_nothing`. The second send asserts
   `Refusal.CANT_RETRY` with `NOT_STUCK_OR_WAITING`, and that the record is unchanged.
2. `tests/orchestrator/waiting/test_on_release.py::test_a_retry_after_the_tries_were_used_gives_release_fresh_tries`:
   the second `retry(flow)` asserts the same refusal and an unchanged record. Nothing else in the test changed.
3. `src/sds/orchestrator/retry_the_work.py`: only the module docstring sentence changed. It now says that a retry of
   waiting work sent again within the limit the first one restarted is refused as not stuck or waiting, and the
   record adds nothing (rule 21). The code didn't change.

## Tests and checks run

- Before the change, the new clock tests ran 2 failed, 4 passed: the restart test and the two-retries test, as
  expected. After it, all pass.
- Whole in-memory suite (without `SDS_TEST_DATABASE`, `test_make_check.py` deselected while the tree was dirty): all
  pass except two tests. HQ then authorized edits to those two, and both pass.
- PostgreSQL on devop: I created `sds_test_hq_w506`, as HQ said. The fixtures make their own `LOGIN` roles with no
  password, and this host's `pg_hba` asks those roles for a password. So every PostgreSQL test errored with
  `fe_sendauth: no password supplied`, or gave couldn't check through it (the health tests). I looked at the
  failures and none had another cause. I didn't change the host's Postgres configuration. CI runs these tests; see
  Proof. Afterwards I dropped the database.
- `ruff check`, `ruff format --check`: pass.
- `make check` locally: every check passed except tests, which answered couldn't check, because the PostgreSQL
  tests have no working login on this host (above). `recorded failures: 0 failed`. CI's run is the proof.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't required and I didn't run it.
- `/code-review` (medium) gave three findings:
  1. (important) A repeated waiting-work retry is now refused, not stored. That's the change HQ approved as A (rule
     21's "no harm" holds, since the record adds nothing), so I left it.
  2. (nit) The answered question file is committed. The repo keeps `*-question-answered.md` files under
     `docs/superpowers/reports/`, so I kept it.
  3. (nit) The predicate counts any earlier Release `Replied` of the retry's call name, not only the latest. That's
     choice 1 as HQ wrote it. The only path that writes a `Retried` is the retry act, and it names the latest
     reply's call (`Place.replied`), so I added nothing.

## Files changed

- `src/sds/orchestrator/place.py`
- `src/sds/orchestrator/retry_the_work.py` (docstring sentence; scope amendment)
- `tests/orchestrator/waiting/test_the_clock.py`
- `tests/orchestrator/waiting/test_the_acts.py` (scope amendment)
- `tests/orchestrator/waiting/test_on_release.py` (scope amendment)
- `docs/superpowers/reports/p2-s4-d146-clock-question-answered.md`, this report

## Self-review

The change is a single predicate: the clock now counts a retry that answers a reply at Release as well as one that
answers a stuck entry. The new tests check the time the limit counts from, and `past_limit` through the
orchestrator, at the boundaries. They cover the stop and close cut-offs and the two refused shapes. Stuck work's
behaviour is unchanged; `tests/orchestrator/retry/test_the_clock.py` passes as it was.

## Concerns

- The PostgreSQL tests can't run on devop as set up: the fixture roles have no password, and `pg_hba` asks for one
  on `localhost`. HQ may want to fix that host's setup for later workers. CI is the proof for those tests here.
- Code review finding 3: if some later path ever writes a `Retried` naming an older Release reply, it would restart
  the limit. Today only the retry act writes one.

## Rules followed

- 5 (the flow runs one way): a retry leaves the work at Release, and nothing moves backwards.
- 6 (every stage accounted for): no stage's line changes.
- 21 (work never waits silently; a retry is always safe): the limit still runs after a retry, from the retry, so the
  work is raised again a full limit later. A repeated retry adds nothing to the record (scope amendment).
- 30 (outside input checked): no new input. The retry's call name is still read from the record.
- 9, 10, 27, 36: not touched, since nothing is recorded as live and nothing is rolled back or accepted here.
- 11 (the record names who acted): unchanged. Retries name the Warden.
- 28 (only adds): nothing edits or removes a row. A repeated retry adds nothing.
- 18, 19, 23, 26, 14, 15, 33: no credential, secret, access, instance setting, or pin is touched.
- 35 (the Warden's stop outranks everything): a retry after a stop restarts nothing (tested).

## Build qualities

1. One home: the predicate lives only in `place.py`, and `_answers_a_stuck` is gone, not copied.
2. Couldn't check isn't fine: no check's answers changed.
3. One part, one job: a single small predicate.
4. Contract: `Place.limit_counts_from`'s docstring states it, and the tests check it.
5. Tests prove behaviour and run: the new tests failed first and pass now, with times checked at the boundaries.
6. Nothing dead: `_answers_a_stuck` is removed.
7. Documents match the code: the `place.py` docstrings, `retry_the_work.py`'s sentence, and the clock test's module
   docstring are updated.
8. Checked by machine: covered by the test suite in `make check` and CI.

## Standards followed

- Code Brain 5: nothing logs or echoes a secret, and no log line was added.
- Code Brain 4: no exception is caught.
- Code Brain 3: no log line was added.
- Code Brain 8: the change adds no answer text. The refusal tests compare enum values, not exception text.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: ruff clean, `make check` and CI gate the change, and
  the tests check behaviour.

## Proof

- CI run `48675617058` on `ddadf6b` (the head before this report's Proof edit): success.
  `tests: passed (10634 tests collected, 10634 passed`, above 10,629. `recorded failures: 0 failed`,
  `all checks: passed`. The only change on the final head after this is this report's text; its CI run is on PR #146.
- PR: https://github.com/AlobarQuest/sds/pull/146 (not merged).
