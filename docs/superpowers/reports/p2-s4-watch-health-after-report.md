Outcome: done

# Report: Watch and report reads the app's health address after the set time (D-154, piece 3)

Branch `hq/p2-s4-watch-health-after`, based on `origin/main` at `e8429bd` (still current at the final push).

## What I built

1. **`watch_and_report/health_after.py`** is new. `health_after(given, part)` asks the health module through
   `watch_and_report/calls.py` `asked`. The call is named `HEALTH` ("the health of the member's app after the
   release"), so it's distinct from every other call name in the round. Its ask is `health.ask(health_host,
   health_path)`, and its `may_act_on` and `may_delete` are both `()`. It reads the reply strictly with
   `health.call.read_reply`, as `release/health_before.py` does.
   - **Passed** gives the fixed part `HEALTHY` ("the app answers its health check"). `stage.py` joins it with
     the other parts using `"; "`.
   - **Couldn't check** is asked again under `this_round.TRIES`. After the last try it raises
     `CouldntCheckError` with this read's own `WHAT` and `TRIES_USED`. A reply that can't be read raises
     `CouldntCheckError` with the call module's fixed reason.
   - **Failed** raises the new `HealthFailedError`. Its typed fields are `work`, `round`, and `failing_before`,
     which holds the value `release.failing_before.failing_before_the_merge` gives for the round, kept as is
     (`True`, `False`, or `None`). Its text says the app failed after the release, says from that value
     whether it was already failing, wasn't, or couldn't be checked, and says the rollback isn't built yet.
     Nothing branches on the value.
   - A person's reply raises `NotByTheModuleError`, and an acted-on reply raises `ActedOnError`, both through
     `calls.asked`.
   - `is_the_health_read(call)` is the one home of "this is the stage's health read".
2. **`stage.py`** calls `health_after` only after `read_again` returns its done part, so the health read is
   never asked before the running-commit read passes. Work with no read keeps today's lines and today's
   `NOTHING_LINE` and `ENDED_LINE`: `DoesntDeploy`, ended work, and work Release didn't deploy.
3. **`read_again.py`**: the check that the Release part is `Deploys` became `deploys(given)`. It is now the one
   home of that check, used by both reads.
4. **The conveyor.** `_ended_read` now drops a running-commit read or a health read that is still out when the
   work ended. I added the predicate `is_the_health_read` rather than widening `is_a_read`, because
   `stage_account.py` (outside my stop points) uses `is_a_read` to read running-commit replies, and `_read_waits`
   must not hold the health read back. `_needs_the_release_part` is unchanged, because its gate (`reads_again`
   and `deletes_answered`) already covers the health read. I updated the conveyor docstrings and `Given`'s
   docstring in `stage_contract.py`.
5. **Documents.** I updated `watch_and_report/__init__.py`, the `stage.py` and `read_again.py` docstrings,
   `modules/health/__init__.py`, `modules/health/reader.py`, `release/failing_before.py` (it no longer says
   "nothing calls it yet"), and `release/__init__.py`.

## Tests and checks run

- New tests: 39, all collected. The collected count went from 12,064 to 12,103.
  - `tests/watch_and_report/test_the_health_after.py` (19): the health call follows a confirmed commit and is
    never asked before; passed gives the done line with the health part; failed holds `True`, `False`, and
    `None`, built from the record's Release entries (a failed, passed, and couldn't-check health read before
    the write that merged); a couldn't check gives the next try's name and, after the last try,
    `CouldntCheckError` with this read's names; a person's, an unreadable, and an acted-on reply each raise;
    `DoesntDeploy`, not deployed, ended, and release-failed work give no health call and today's lines.
  - `test_rule_9.py` (new, 5).
  - `test_rule_21.py` (+3), `test_rule_23.py` (+2), `test_rule_25.py` (+2), and `test_rule_30.py` (+4, one of
    them parametrized) in `tests/watch_and_report/`.
  - On the conveyor:
    - `tests/orchestrator/watch_and_report/test_the_health_read.py` (3): end to end to the done line with the
      health call answered; no wait of its own; failed raises, adds nothing, and alerts past the limit.
    - `tests/orchestrator/close_waiting/test_the_health_read.py` (1): a health read still out at the close is
      dropped. I checked that this test fails with the `_ended_read` change removed.
- `uv run pytest tests/watch_and_report tests/orchestrator tests/release tests/modules/health`: all pass. The one
  local error there is a PostgreSQL role login (see below).
- The full suite with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_529` gave 11,063
  passed, 15 failed, and 1,025 errors.
  - Every error and 14 of the failures are `fe_sendauth: no password supplied`: a test logging in as its own
    run role, which this host's `pg_hba` refuses. They are in `tests/record/` (including `test_engine.py`,
    `test_migrations.py`, `test_rule_29.py`, and `reading/`), `tests/instance/web/` (including `test_health.py`
    and `client_paths/`), and `tests/decide/`.
  - The 15th failure is `test_make_check.py::test_the_clean_tree_is_passed`. It runs a nested `make check` on a
    whole copy, and that copy's database tests hit the same `fe_sendauth` refusal; its diff is only
    `{'tests': 'failed'}`. With the report committed and the tree clean, it still fails for that reason alone.
- **The handoff's database-backed fixture tests** (`tests/decide/`, `tests/record/reading/`,
  `tests/instance/web/client_paths/`): I ran them locally, and all 351 error at setup with `fe_sendauth` on the
  role login. This host can't prove them, so CI is the proof for those. My change touches none of their code.
- Final `make check` (report committed, clean tree): lint, format, types, areas, words, secrets, secret
  files, pins, exception text, and recorded failures (0 failed) pass. `tests` fails with 12,103 collected and
  11,063 passed; every failure and error is the database role login described above. The first run caught
  the word "carry" in docstrings and a test name, and I reworded all of them. CI is the proof for `tests`.
- `code-standards risk`: `normal`, so no vendor review was run.
- `/code-review` (medium) gave two nits and nothing important.
  1. A failed health reply is re-read on every step, so a transient 503 keeps the work at Watch and report
     until it's alerted. The handoff asks for exactly this: failed waits and alerts, and the Warden's retry is
     out of scope. No change.
  2. Asked for a test of a health read still out at the end. It exists (`close_waiting/test_the_health_read.py`).
     No change.
- I dropped my test database `sds_test_hq_w_529` and deleted `/tmp/w529`.

## Files changed

Source:
- `src/sds/watch_and_report/health_after.py` (new)
- `src/sds/watch_and_report/stage.py`, `read_again.py`, `__init__.py`
- `src/sds/orchestrator/conveyor.py` (`_ended_read` and docstrings)
- `src/sds/orchestrator/stage_contract.py` (docstring only)
- `src/sds/modules/health/__init__.py` and `reader.py`, `src/sds/release/failing_before.py`, and
  `src/sds/release/__init__.py` (docstrings only)

Tests, new:
- `tests/watch_and_report/test_the_health_after.py`
- `tests/watch_and_report/test_rule_9.py`
- `tests/orchestrator/watch_and_report/test_the_health_read.py`
- `tests/orchestrator/close_waiting/test_the_health_read.py`

Existing test files I changed, and why:
- `tests/watch_and_report/conftest.py`: added `PASSED`, `FAILED`, and `COULDNT` answers, `health_reply`,
  `health_due`, `AtWatch.before` (Release's health read before the merge and the write that merged), and a
  `healths` argument on `station` that answers passed by default. Nothing an existing test relies on changed.
- `tests/orchestrator/watch_and_report/conftest.py`: `Watching` gained a health station (`healths`, passed
  once empty, no reply for `None`) and `healths_asked()`. Without a health station, deployed work could no
  longer reach its done line.
- `tests/watch_and_report/test_the_read_again.py`: two tests read the running-commit read as the last call. It's
  now second to last, because the health read follows it.
- `tests/orchestrator/watch_and_report/test_rule_21.py`: the done-line test steps through the health call too,
  and its line ends with the health part.
- `tests/orchestrator/watch_and_report/test_rule_6.py`: the deployed done line ends with the health part.
- `tests/watch_and_report/test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py`: health
  read rule tests added, and the docstrings of 23, 25, and 30 widened.

## Self-review

- The health read is reached only through `stage.py` after `read_again` returns a string. That string comes
  only after the merged commit is reported, so the order holds by construction, and a test proves it.
- `HealthFailedError` keeps `failing_before` as `bool | None`. Its text is built from that value; nothing
  branches on its text.
- A failed health read raises out of the stage (`StageRaisedError`) and adds no entry. That is how a
  couldn't-check read leaves the work waiting today, so the work waits at Watch and report and is alerted past
  its limit. No stuck or stopped entry was needed.

## Concerns

- **`may_act_on`.** The handoff says the call's `may_act_on` "names only the health address". The stage
  contract requires `may_act_on` to be a subset of what the work names (`Given.named()`), and the health address
  isn't among those names. So I followed `release/health_before.py` and `read_again` and used `()`: the call may
  act on nothing, and only its ask names the address (rule 25). The permit is the reader's
  (`get_permit_for(host, path)`); no station is wired yet.
- **No retry after a failed health read.** Work whose app failed after the release waits at Watch and report
  until it's alerted, and today only a close reaches it (D-152). That is as the handoff scopes it. The rollback
  piece decides what follows.
- **Local proof is incomplete.** The database-backed tests can't pass on this host (`fe_sendauth`), so CI is the
  proof for them.

## Rules followed

- **5 (the flow runs one way):** nothing moves back. A failed health read raises at Watch and report, and no
  stage is re-entered.
- **6 (every stage is accounted for):** a passed read adds its part to the done line. Work with no read keeps
  `NOTHING_LINE` or `ENDED_LINE`, and the tests prove those lines are unchanged.
- **9 (a change that breaks the app never successfully rolled out):** a failed health read never gives a done
  line, and neither does a read that couldn't be checked (`test_rule_9.py`). The rollback itself is a later
  piece.
- **11 (the record names who acted):** the call is the instance's, as `_place_call` records it. A reply counts
  only when the module itself gave it (`NotByTheModuleError` otherwise).
- **21 (work never waits silently):**
  - A step run twice gives the same health call, and a failed read run twice raises the same error and asks
    nothing new.
  - A couldn't check is asked again up to `TRIES` tries, then raised.
  - Failed and couldn't check both leave the work waiting at Watch and report, alerted past its limit (proved
    on the conveyor).
- **23 (no secret in the record):** the call carries no credential, and the reply body is never kept. Neither
  the line part nor the error text names the host or path, and an unread reply isn't repeated in an error
  (`test_rule_23.py`).
- **25 (a module acts only on what its work names):** the call names only the health address in its ask, may
  act on nothing, and deletes nothing. A reply that acted on anything is refused (`test_rule_25.py`).
- **28 (SDS only adds to the record):** the code adds only calls through the conveyor, and edits or removes
  nothing.
- **30 (everything from outside is checked):** the reply is read strictly. Another host, another path, an
  unreadable reply, and a person's reply are each refused (`test_rule_30.py`).
- **35 (the Warden's stop outranks everything):** unchanged. The conveyor asks the stop before running the
  stage, so the health read is held like any other call.
- **36 (a rolled-back change is held):** doesn't apply; the rollback and the hold are later pieces. Nothing is
  rolled back here.

## Build qualities

1. **One home:**
   - Whether the app was failing before the merge is read only from `failing_before_the_merge`.
   - Whether a call is the health read is `is_the_health_read`.
   - The `Deploys` check is `read_again.deploys`.
2. **Couldn't check is never "fine":** a couldn't check raises after the tries, never gives a done line, and
   `failing_before=None` stays `None`, not `False`.
3. **One part, one job:** the health read is its own file (about 100 lines).
4. **A stated contract, checked:** every call passes `contract_problems` (the existing contract tests run every
   call through it, the health call included). The call name is unique in the round.
5. **Tests prove behavior, and they run:** 39 new tests run, none skipped. The close test fails without the
   conveyor change.
6. **Nothing dead stays:** the old `Deploys` check in `read_again` was replaced by `deploys`, not copied.
7. **Documents say what the code does:** the docstrings named in item 3 and the conveyor's and
   `stage_contract`'s docstrings are updated, and "a later piece" text is removed where this piece built it.
8. **A machine checks the standards:** `make check` runs the words, exception-text, areas, and secrets checks.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** no credential is in the call, no reply body is kept, and no
  error names a reply body or the app's address (proved in `test_rule_23.py`).
- **Code Brain 4 (never silently swallow an exception):** failed and couldn't check raise by name. The new code
  catches nothing.
- **Code Brain 3 (structured JSON logs):** no log line was added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** ruff check and format are clean, the change
  goes through `make check` and the PR's CI, and the behavior is tested at the stage and on the conveyor.
