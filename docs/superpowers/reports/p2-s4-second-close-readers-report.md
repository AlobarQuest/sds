Outcome: done

# Report: the record's readers show a second close (p2-s4-second-close-readers)

Branch `hq/p2-s4-second-close-readers`, based on `origin/main` at `dd6e086` (still the tip at the final merge).

## What I built

- `Place.closed_by_the_warden` (`src/sds/orchestrator/place.py`) is a new property. It's true when the Warden closed
  the work, by a first close (`closed`) or a second close (`closed_again`, D-153). The class docstring names it.
- `record_reply.py:_place` sets the wire's `closed` from that property. Before, it read `place.closed` alone, so work
  the client cancelled, SDS stopped at Watch and report, and the Warden then closed again read `"closed": false`.
- `closing.py:refusal_to_close` and `retrying.py:refusal_to_retry` now use the property instead of testing the two
  fields themselves. Their behavior is the same.
- Nothing else on the wire changed: no new field, and `cancelled`, `stopped`, `finished`, and the entry rows are as
  before. Change Manager's reading and pages needed no change. Its page test passes against the corrected reply.

## Tests and checks

- `tests/orchestrator/second_close/test_closed_by_the_warden.py` tests the property directly in three cases: no close
  (cancelled and stopped), a first close only, and a second close only. Each record is built with sds #167's `Ending`.
- `tests/instance/web/client_paths/reading/test_a_work_closed_again.py` covers work cancelled and work closed, each
  then stopped at Watch and report and closed a second time. The test reads it in two ways: through `reply_of` in
  memory, and through the read route on PostgreSQL. Both should say `closed` true and `stopped` false, and `cancelled`
  should be true only for the cancelled work.
- `tests/change_manager/test_pages.py::test_a_work_cancelled_stopped_and_closed_again_shows_closed`: the instance's
  reply for the cancelled-then-closed record goes through the page tests' fake instance (`instance.replies`), and the
  work's page shows `stopped false cancelled true closed true`.
- I took the `src/` change out to check that the new tests catch the bug. Then the Change Manager page test and the
  cancelled reply case fail, and the property tests fail because the property doesn't exist. The closed reply case
  passes without the change, as it should, since `closed` was already set for that work.
- Locally, the PostgreSQL read-route tests fail with `fe_sendauth`. They log in as the record's own roles, which this
  host doesn't allow (see the handoff). That affects
  `test_a_work_closed_again.py::test_the_read_route_says_a_work_closed_again_is_closed_and_not_stopped[closed|cancelled]`,
  and the existing read-route tests in the same way. CI is the proof for those.
- Other local results: second_close, close, retry, change_manager, and the reading tests that don't use PostgreSQL:
  1043 passed. For `make check`, see Proof.
- `code-standards risk`: `normal`, so vendor-review wasn't needed.
- `/code-review` (medium) found an import-order error (ruff I001) in `test_pages.py`, which I fixed. Its three nits are
  answered under Self-review.

## Existing tests changed

None. No existing test pinned `closed` false after a second close. `test_pages.py` gained one new test case and the
imports it needs. No existing case in that file changed.

## Files changed

- `src/sds/orchestrator/place.py`, `src/sds/orchestrator/closing.py`, `src/sds/orchestrator/retrying.py`,
  `src/sds/instance/web/record_reply.py`
- New: `tests/orchestrator/second_close/test_closed_by_the_warden.py`,
  `tests/instance/web/client_paths/reading/test_a_work_closed_again.py`
- Added to: `tests/change_manager/test_pages.py` (one test)
- This report

## Self-review

- The fact "the Warden closed this work" now has one home. The reply, closing, and retrying all read it from there.
- The review said the Change Manager test imports `Ending` from another area's conftest. That's how the handoff asked
  the records to be built ("through the samples or helpers sds #167 added"), and other test areas already import
  conftests this way (for example `client_paths/conftest.py` imports `tests.decide.conftest`). I kept it.
- The review said the page test computes the reply in the test. It does that through the real `reply_of` on a real
  record, so a regression in `record_reply._place` fails it, as the check without the `src/` change showed. The
  handoff asked for the fake-reply method.
- The review said other readers still test `place.closed`: `accepting.py:128`, `cancelling.py:59`,
  `retry_the_work.py:108`, `waiting.py`, and `limits.py:54` (which tests `closed_again` with its own logic). They're
  outside the files I was allowed to change. They're correct today, because a second close counts only when a cancel
  or close already counts. See Follow-ups. `change_manager/pages.py:158` reads Change Manager's own wire `closed`,
  which is now right.

## Concerns

None blocking. The handoff's Standards cover this change: one reply field, and no logs, secrets, or exceptions.

## Rules followed

- 5 (the flow runs one way): the change only reads the record. No stage or flow changes.
- 6 (every stage is accounted for): no stage line or account changes. The reply now shows the close that ended the
  work at Watch and report.
- 21 (work never waits silently; a retry is safe): `limits.py` is unchanged, and so is the refusal to retry closed
  work. The retry tests pass.
- 30 (outside input is checked): no new input. Change Manager's reader checks the wire's `closed` as a boolean, and
  that hasn't changed.
- 9 (a change that breaks the app never rolled out): no change to rollouts or rollbacks.
- 36 (a rolled-back change is held): doesn't apply. No rollback behavior is touched.
- 11 (the record names who acted): no entry or actor changes. The second close is still the Warden's entry.
- 28 (SDS only adds to the record): the change reads only. Nothing is written or edited.
- 19 (a member's app can't reach its instance): no new path.
- 23 (a secret never appears in the record or a log): the reply carries the same fields, and `closed` is a boolean.
- 26 (each part has only the access it needs): no access changes.
- 14 (instances differ only in settings and secrets): one code change for every instance, and no per-instance branch.
- 15 (an instance is created by one repeatable process): not touched.
- 33 (everything an instance runs is pinned): no dependency added. `pyproject.toml` and `uv.lock` are untouched.
- 35 (the Warden's stop outranks everything): not touched. The stop switch's tests in second_close pass.

## Build qualities

1. Every fact has one home: `Place.closed_by_the_warden`, used by the reply, closing, and retrying.
2. "Couldn't check" isn't "fine": no new check. The wire's three-valued fields are unchanged.
3. One part, one job: a one-line property, and a one-line change in each reader.
4. Parts talk through a stated contract: the wire's `closed` keeps its meaning (the Warden closed the work). A
   reply test and a page test check it.
5. Tests prove behavior and run: they fail without the fix (shown above). The PostgreSQL ones run in CI.
6. Nothing dead stays: the two-field tests in `closing` and `retrying` were replaced, not left alongside.
7. A document says what the code does: the `Place` docstring names the new property.
8. A standard that matters is checked by a machine: `make check` (ruff, words, areas, tests).

## Standards followed

- Code Brain 5 (never echo secrets): the reply carries only the fields it carried before.
- Code Brain 4 (never swallow an exception): no exception handling was added.
- Code Brain 3 (structured logs): no log line was added.
- `linting-formatting`, `ci-gate`, `testing-strategy`: ruff is clean, `make check` is green (see Proof), and the new
  tests test behavior rather than mocks.

## Proof

- PR: AlobarQuest/sds#168. CI run `48891025575` ("Check", `make check`) passed:
  `tests: passed (11545 tests collected, 11545 passed: ...)`, then `all checks: passed`. The new files ran there:
  `test_a_work_closed_again.py 4`, `test_closed_by_the_warden.py 3`, `test_pages.py 47`.
- Local `make check`: lint, format, types, areas, words, secrets, secret files, pins, and exception text all passed.
  Tests ended at `11545 tests collected, 10505 passed`. Of the 1040 that didn't pass, 1037 fail on the host's
  `fe_sendauth` (record tests that log in as their own roles). The other 3 follow from it: two `test_health.py`
  readiness tests get "couldn't check" because they can't read the migrations, and
  `test_make_check.py::test_the_clean_tree_is_passed` runs the same failing tests. CI passed all 11545.

## Follow-ups

- Other readers of `place.closed` (`accepting`, `cancelling`, `retry_the_work`, `waiting`), and `limits` with
  `closed_again`, could move to `closed_by_the_warden` or `ended`/`ends_at_once` where the meaning matches. Each one's
  meaning needs checking first: some mean "the first close" on purpose.
