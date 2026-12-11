Outcome: done

# Report: Watch and report joined to the conveyor (step 4; D-148, D-149; piece B)

Worker W-518, branch `hq/p2-s4-watch-and-report-join`, from `origin/main` `add43e4`.

## What I built

1. **Every ending reaches the stage** (`orchestrator/next_move.py`). `AFTER_PROPOSE`,
   `AFTER_DECIDE` and `AFTER_VERIFY` now stop before Watch and report
   (`ORDER[i + 1 : ORDER.index(LAST)]`). Each ending's `MoveTo(LAST, …)` writes "nothing was
   needed" lines only for the stages in between. The work then arrives at Watch and report with no
   line there, so `Place.finished` is false and the stage runs. Its own line names each round branch
   it deleted or left (work that reached Make), or gives `NOTHING_LINE` (a refusal at Decide, or
   Propose's version limit). The module docstring and `MoveTo`'s docstring now say this.
2. **The conveyor runs the stage** (`orchestrator/conveyor.py`). A new `_needs_the_release_part`
   reads the footprint Release part:
   - at Release, as before;
   - at Watch and report, when `deployed_in_round` says Release deployed in this round.

   It then passes the part to the stage through the same `_release_part` path, with the same
   refusals. The stage's line, calls and replies go through `_line`, `_place_call` and `_ask`, as
   at Release. Couldn't check after the tries raises (`StageRaisedError` caused by
   `CouldntCheckError`) and adds nothing. Another commit asks a new numbered read. In both cases the
   work stays at Watch and report, and `past_limit` raises it once its time limit passes. It is never
   reported as fine.
   - **The "isn't joined" refusal:** I kept the general refusal for a stage missing from `stages`.
     Existing tests that this piece may not change depend on it, for example "Decide isn't joined"
     in `tests/orchestrator/test_conveyor.py`. Watch and report no longer meets it once its stage is
     joined. The one test that pinned "Watch and report isn't joined" had deleted the stage. It now
     joins the stage and expects the stage to run. This is my reading of handoff item 2; see
     Concerns.
3. **The timed wait** (D-149):
   - **The setting:** `src/sds/watch_and_report/wait.py` declares `WAIT`, a `WholeNumber` named
     `watch_and_report_wait`, in seconds. It runs from 1 to 86 400 (a day), and zero is allowed
     (zero reads at once). It is registered in `THE_INSTANCES_SETTINGS`, so the start read refuses
     a missing or bad value by name.
   - **Where it meets the time limit:** `check_wait(wait, limit)` refuses, by the setting's name, a
     value the setting doesn't allow or a wait that isn't below Watch and report's time limit.
     `Orchestrator.__post_init__` calls it with `limits.of(Stage.WATCH_AND_REPORT)`, as
     `check_size_limit` is called. `Orchestrator` gains a required `wait: int`, with no default
     (rule 20).
   - **How the wait reaches the stage: the conveyor doesn't run the read before it's due.** The
     stage stays pure, and `Given` gets no clock. When the stage at Watch and report gives back its
     read (`read_again.is_a_read`, its only call to the running-commit module) and
     `now < place.arrived_at + wait`, the step returns `WAITING` (`READ_WAITS`). That step places no
     call, adds nothing, and isn't an alert. Running the step again gives the same answer. The
     branch deletes don't wait.
4. **One home for "Release deployed this work"** (`src/sds/release/deployed.py`).
   `deployed_in_round(entries, work, round)` is true only when a `Called` to the running-commit
   module at Release in that round comes before Release's done line in that round. `read_again.py`
   uses it, `_deployed` is gone, and the conveyor uses it too (build quality 1).
5. **The rest of #158's follow-ups.**
   - Follow-up 1: `Retried` refuses any stage but Release (`entries.py:446`, "the Warden retries
     only at Release"). No change was needed.
   - Follow-up 3: `Given.round_branches()`'s docstring now says the branches have no cap of their
     own and are bounded by rule 37's rounds, since the record holds one `Made` a round.

Docs updated to say what the code does: `watch_and_report/__init__.py` (it is joined now),
`read_again.py`, `Given.release_part`, `release/__init__.py`, `the_instances_settings.py`, and the
conveyor's module and `Orchestrator` docstrings.

## Tests and checks run

New tests (each rule's file follows the `test_rule_<n>.py::test_rule_<n>_…` form):

- **Every ending** (`tests/orchestrator/watch_and_report/test_rule_6.py`). Release done with a
  deploy, Release done with no deploy, not accepted, out of date, nothing left, a refusal at
  Decide, and the version limit: each ends with exactly one Watch and report line, by the instance
  and written by the stage, and the work finishes. The endings that reached Make name their branch.
  A two-round case names one branch left (with its head) and one deleted.
- **The wait** (`tests/orchestrator/watch_and_report/test_rule_21.py`):
  - the branch delete doesn't wait;
  - before the wait is over there is no read, no entry and no alert, `past_limit` is None, and a
    second step does no harm;
  - once the wait is over, the read is asked, the merged commit gives the done line, and the work
    finishes;
  - a wait of zero reads at once;
  - another commit keeps the work at Watch and report, and it is past its limit after the limit;
  - couldn't check after the tries raises by name, twice, adding nothing, and is past its limit.
- **The setting and the limit:**
  - `tests/instance/start/wait/test_rule_20.py`: missing, out of range, not a whole number, and
    text are refused by name at the start read; 0 and a day read.
  - `tests/orchestrator/watch_and_report/test_rule_20.py`: the orchestrator refuses values the
    setting doesn't allow, by name.
  - `tests/orchestrator/watch_and_report/test_rule_32.py`: a wait at or over Watch and report's
    limit is refused by name; a wait below it builds.
- **The helper** (`tests/release/test_deployed.py`): a read after Release's done line isn't a
  deploy, and neither are no read, no done line, a failed line, another round, another module,
  another stage, or another work. `tests/watch_and_report/test_the_deploy_it_reads_for.py`: the
  stage makes no read for a read recorded after the done line.
- **The Warden's stop** (`tests/orchestrator/watch_and_report/test_rule_35.py`): the stop holds
  Watch and report before the delete and before the read, adding nothing. Once it's clear, the work
  finishes.
- **Rule 25** (`tests/orchestrator/watch_and_report/test_rule_25.py`): the delete's `Called` names
  the one branch in `may_act_on` and `may_delete` before the GitHub station is asked.
- **The release part at Watch and report**
  (`tests/orchestrator/watch_and_report/test_the_release_part.py`): it is never read for work Release
  didn't deploy, it is read for the work's own member when Release did, and with no reader joined
  the step is refused by name and adds nothing.

**Test-first:** I wrote the code before these tests, not after them, which breaks the handoff's
order. To make up for it, I ran the new conveyor tests against `add43e4`'s `src` in a scratch copy.
9 of the 12 in `test_rule_6.py`, `test_rule_25.py` and `test_rule_35.py` failed there. The 3 that
passed (no deploy, a branch left, rule 25) held already once a test joined the stage, because
Release's done line already moved to Watch and report with no lines. The setting, wait and helper
tests import modules that didn't exist before, so they couldn't run there.

Checks:

- `make check`: see `## Proof`.
- `uv run --project ~/Developer/code-standards code-standards risk --repo .`: `normal`, so
  vendor-review wasn't needed.
- `/code-review` (medium) on `origin/main...HEAD`: 3 findings. One wording fix in `wait.py`'s
  docstring was applied; the other two are under Concerns.
- **Local PostgreSQL:** the tests that log in as their own roles fail with `fe_sendauth: no password
  supplied` on this host, as the handoff expects (for example `tests/instance/web/test_health.py`,
  `tests/record/test_migrations.py`, `tests/record/test_rule_29.py`, `tests/record/test_engine.py`,
  and the web paths' PostgreSQL fixtures). CI is the proof for those.

## Existing tests changed, and why

These pinned the old "nothing was needed" line that `accounts_for` wrote at Watch and report, or the
FINISHED that came straight after it. Each now expects the stage's own line: Watch and report's own
stage, joined with `join_watch_and_report()`, or the shared flow's scripted stage where the work
holds a `Made` and no GitHub station is joined.

- `tests/orchestrator/test_rule_6.py`: `AFTER_DECIDE` no longer holds Watch and report. The Decide
  case joins the stage and expects its `NOTHING_LINE`. The retry's cut moves by one entry, for the
  stage's line.
- `tests/orchestrator/test_rule_5.py`: Decide's `accounts_for` is `ORDER[… : -1]`.
- `tests/orchestrator/test_next_move.py`: four `MoveTo` expectations without Watch and report in
  `accounts_for`.
- `tests/orchestrator/test_cancelling.py`: one more step, Watch and report's, before the work is
  finished.
- `tests/orchestrator/propose/fact/test_rule_6.py`: `AFTER_PROPOSE` ends before Watch and report,
  and the stage's `NOTHING_LINE` is expected.
- `tests/orchestrator/decide/test_rule_6.py`, `decide/test_a_refusal.py` and
  `decide/something_happened/test_a_refusal.py`: the stage is joined. The steps are
  RAN, MOVED, RAN, FINISHED, and Watch and report's line is `NOTHING_LINE`. One docstring now says
  so.
- `tests/orchestrator/not_accepted/conftest.py` (its `flow` joins the stage, and a `WATCHED` line is
  added), `not_accepted/test_rule_5.py`, `not_accepted/test_rule_6.py` and
  `not_accepted/test_rule_10.py`: Watch and report's line is the stage's. The lines before the move
  are one fewer, and the steps are MOVED, RAN, FINISHED.
- `tests/orchestrator/nothing_left/conftest.py` (`nothing_left_in` joins the stage),
  `nothing_left/test_rule_6.py`, `nothing_left/test_the_clients_answer.py` and
  `nothing_left/test_the_conveyor.py`: the last of these is renamed from
  `test_release_and_watch_and_report_do_not_run_in_that_round` to
  `test_release_does_not_run_in_that_round_and_watch_and_report_does`, since the stage now runs.
- `tests/orchestrator/same_change/test_the_conveyor.py`,
  `tests/orchestrator/verify/test_a_dependency_update.py` and `tests/orchestrator/verify/test_rule_6.py`:
  these works hold a `Made` and no GitHub station, so the scripted stage's DONE line is expected.
  The out-of-date ending with real branch deletes is covered by the new `test_rule_6.py`. The unused
  `LATER` in `same_change/test_the_conveyor.py` was removed.
- `tests/change_manager/acceptance/test_rule_10.py` (`…_doesnt_accept_with_a_reason_and_the_work_ends`):
  joins the stage and expects its `NOTHING_LINE` at Watch and report, as the `not_accepted` tests
  do.
- `tests/instance/web/client_paths/acceptance/test_rule_10.py`
  (`test_rule_10_not_accepting_through_the_route_ends_the_work`): joins the stage and expects its
  `NOTHING_LINE`. It needs PostgreSQL logins, so it couldn't run on this host; CI run 48797436440
  found it, and it is fixed in the next commit.
- `tests/release/after_the_merge/conftest.py` and `after_the_merge/test_on_the_conveyor.py`: the
  conftest joins the stage instead of deleting it. The test that pinned "Watch and report isn't
  joined" is renamed to `…_then_watch_and_report_runs`, and expects the branch delete call and no
  second footprint read.

Changed because of the new setting or the new required `wait` (handoff item 3), not the `LAST`
line:

- `tests/orchestrator/conftest.py`:
  - `Flow` gains `wait = 0` and `join_watch_and_report()`, which joins Watch and report's own stage
    next to the scripted ones.
  - `ScriptedStation.script` and `ScriptedStop.script` gain type annotations, so a typed helper can
    script "no reply yet" and a stop.
- `tests/instance/conftest.py` and `tests/record/test_the_conveyor_on_the_record.py`: `wait=0` where
  they build an `Orchestrator`.
- `tests/instance/start/conftest.py`: a made-up value for the new setting.
- `tests/instance/start/test_the_instances_settings.py`: the tuple holds `WAIT`, and the count is 13.
  `test_good_settings_read_and_name_all_twelve` is renamed `…_all_thirteen`.

## Files changed

Source:

- `src/sds/orchestrator/next_move.py`
- `src/sds/orchestrator/conveyor.py`
- `src/sds/orchestrator/stage_contract.py` (docstrings only)
- `src/sds/release/deployed.py` (new)
- `src/sds/release/__init__.py`
- `src/sds/watch_and_report/wait.py` (new)
- `src/sds/watch_and_report/read_again.py`
- `src/sds/watch_and_report/__init__.py`
- `src/sds/instance/the_instances_settings.py`

Tests: as listed above. Not touched: migrations, `pyproject.toml`, `uv.lock`, `README.md`,
`CLAUDE.md`, the workflow, the `Makefile`, `word_exceptions.toml` and `PROJECT.md`.

## Self-review

- **Purity:** the stage stays a function of `Given`. The time is read only by the conveyor, from
  `now` and `place.arrived_at`.
- **Couldn't check:** never caught. It raises out of the step with nothing added, the work stays at
  Watch and report, and `past_limit` raises it as an alert after the limit.
- **Secrets and outside text:** no reply text beyond the branch, commit and head ids reaches a line.
  The new reasons (`READ_WAITS`, `NO_RELEASE_PARTS`) are fixed text.
- **Exception text:** nothing branches on an exception's text. The tests match on types; the
  setting's refusals are matched by `pytest.raises(…, match=WAIT.name)`, as the size limit's are.

## Concerns

- **"Remove the 'isn't joined' refusal."** Taken literally, deleting `conveyor.py`'s generic
  refusal would break tests that the handoff says not to change (for example "Decide isn't joined").
  I read the item as "Watch and report no longer gets that refusal", because its stage is joined.
  Nothing in `src` builds the stages mapping, so "joined" means the conveyor's handling (the part,
  the wait) plus a caller that passes the stage. If HQ wants the conveyor to always supply
  `WatchAndReportStage` itself, that's a small change for a later piece.
- **Reads after another commit aren't spaced** (from `/code-review`). The wait counts only from the
  arrival, so after a read reports another commit, each later numbered read is asked on the next
  step, as Release does (D-142, D-144). D-149 states one wait before the read again. Spacing later
  reads would be a new decision. Follow-up for HQ.
- **A footprint part that can't be read also blocks the branch deletes** (from `/code-review`). For
  work Release deployed, the conveyor reads the part before running the stage. If the read is
  refused, the step adds nothing, and the deletes wait with the read until the part reads or the
  limit raises the work. This matches Release's handling. Reading the part only when the stage is
  about to read would need the conveyor to know the stage's order. Left as is.
- **A wait just below the limit** leaves little time for the read and its tries. Only "below the
  limit" is checked, as the handoff asked, and the docstring now says so.
- **The setting's ceiling (a day)** is my choice. The binding bound is Watch and report's time
  limit, checked where they meet.
- **Rule tests before code:** not done in that order; see Tests above.

## Follow-ups for piece C

- **The Warden's close, a client's cancel, and stopped work.** None of these reaches Watch and
  report yet:
  - `Place.closed` / `cancelled` / `stopped` answer the step first (`conveyor.step`), so a closed or
    stopped work's round branches are never deleted.
  - `Stop.accounts_for` (budget exhausted) writes lines only for the stages it names, and never
    moves to Watch and report.
  - Piece C needs a path that moves those works to Watch and report (with "nothing was needed"
    lines for the stages between, a close included) and lets its stage run after a close or stop,
    while the Warden's stop (rule 35) still holds it.
- **The client's cancel at Watch and report:** `refusal_to_cancel` answers RELEASE_STARTED for work
  standing there before its line, and FINISHED after it.
- **The time limits** are still a factory argument (`TimeLimits`). When they become settings, move
  `check_wait`'s limit check into the start read's cross-setting checks.
- **The read cadence** after another commit (Concerns).

## Rules followed

- **5:** The flow still runs one way. Every ending moves forward to Watch and report, and nothing
  returns to Decide. `tests/orchestrator/test_rule_5.py` still passes with the narrower
  `accounts_for`.
- **6:** Every stage is accounted for. The stages between the ending and Watch and report get
  "nothing was needed", and Watch and report gets its own line: branches named, or "nothing was
  needed" with its reason. Tested for all seven endings.
- **9:** Not touched. Rollback isn't built (house rule 3), and the stage never reports a failed
  read as fine.
- **11:** Every line and call is by the instance. Replies are by the module actor.
- **20:** `watch_and_report_wait` has no default and is read at the instance's start. Missing, out
  of range and wrong-typed values refuse, naming it.
- **21:** Watch and report has its time limit. A wait under it is a non-alert `WAITING` with
  nothing added. Another commit, or couldn't check after the tries, stays at Watch and report and is
  past its limit as an alert. Each step can be run again without harm (tested).
- **23:** No secret moves. Reasons are fixed text, and lines hold only branch, commit and head ids.
- **25:** The delete's call names the one branch it may act on and delete, in the record before
  the module is asked (tested on the conveyor).
- **28:** Only `record.add`. No entry is edited or removed.
- **30:** Replies are read strictly by the stage's existing reads (#158). The footprint part is
  checked for the work's own member before use.
- **32:** The setting narrows (1 to a day, or zero). A wait not below Watch and report's limit is
  refused by name.
- **35:** The Warden's stop is asked before every Watch and report step and holds it (tested).
- **36:** Not touched. No rollback or hold is built.

## Build qualities

1. **One home per fact:** "Release deployed this round" lives only in
   `release/deployed.py:deployed_in_round`, which both the conveyor and `read_again` use. The wait
   has one home, `wait.py:WAIT`.
2. **Couldn't check is never "fine":** couldn't check after the tries raises and keeps the work at
   Watch and report. A refused footprint read is a refused step, never a line.
3. **One part, one job:** `wait.py` declares and checks the setting, `deployed.py` answers one
   question, and `_needs_the_release_part` and `_read_waits` are each a few lines.
4. **Stated contracts, checked:** the stage still goes through `contract_problems`. `check_wait`
   checks the setting's contract with the time limits at construction.
5. **Tests prove behavior and run:** see Tests. The new conveyor tests fail on the old code where
   they can be run.
6. **Nothing dead stays:** `_deployed` is removed, and so is the unused `LATER` in one test.
7. **Docs say what the code does:** the docstrings for `next_move`, the conveyor, `Given`,
   `round_branches`, `watch_and_report` and `release` were updated.
8. **Checked by a machine:** the setting's limits are checked at the start read and at
   construction. No new standard needed a check.

## Standards followed

- **Code Brain 5 (BLOCK; no secrets, credentials or bodies in logs or lines):** no reply text
  reaches a line beyond the branch, commit and head ids. The new step reasons are fixed text.
- **Code Brain 4 (BLOCK; never swallow an exception):** no new `except`. Couldn't check raises
  through `StageRaisedError`, and the footprint read's errors keep the existing refused-step path,
  which names the type.
- **Code Brain 3 (BLOCK; structured JSON logs):** no log lines added.
- **`linting-formatting`:** `ruff check` and `ruff format` are clean, and no suppression comments
  were added.
- **`ci-gate`:** `make check` is the gate (see Proof).
- **`testing-strategy`:** behavior tests on the conveyor with in-memory stations, plus unit tests
  for the helper and the setting. No network, and no real credentials.

## Proof

- **CI run 48798645750 (pull request #159), `make check`:**
  `tests: passed (11196 tests collected, 11196 passed` and `all checks: passed`.
- **The earlier CI run 48797436440 failed** on one PostgreSQL-only test that pinned the old line
  (`tests/instance/web/client_paths/acceptance/test_rule_10.py`), which this host can't run. It is
  fixed and listed under "Existing tests changed".
- **The collected count** went from 11146 at `add43e4` to 11196, which is +50. The new tests add
  51:
  - `tests/orchestrator/watch_and_report/`: 33 (`test_rule_6.py` 9, `test_rule_21.py` 6,
    `test_rule_20.py` 9, `test_rule_32.py` 3, `test_the_release_part.py` 3, `test_rule_35.py` 2,
    `test_rule_25.py` 1);
  - `tests/instance/start/wait/test_rule_20.py`: 7;
  - `tests/release/test_deployed.py`: 10;
  - `tests/watch_and_report/test_the_deploy_it_reads_for.py`: 1.

  One parameter is gone. `tests/orchestrator/test_rule_6.py::test_rule_6_a_retry_after_some_later_lines_were_added_adds_each_once`
  is parametrized over `range(len(AFTER_DECIDE) + 1)`, and `AFTER_DECIDE` no longer holds Watch and
  report, so it runs 4 cases, not 5. The three renamed tests keep the count the same.
- **Local `make check`:** lint, format, types, words, areas, exception text, pins and both secrets
  checks pass. The tests fail locally only on PostgreSQL role logins (`fe_sendauth`), as the
  handoff expects. The two `tests/instance/web/test_health.py` cases that fail here also fail on
  `origin/main` on this host.
