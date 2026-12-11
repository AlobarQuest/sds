Outcome: done

# Report: the Warden's close of work waiting at Watch and report ends it there (step 4; D-152)

Worker W-520, branch `hq/p2-s4-watch-and-report-close-waiting`, from `origin/main` `57c0c73`.

## What I built

1. **The Warden may close work waiting at Watch and report** (`waiting.py`, `closing.py`).
   `is_waiting` is now true at Release or Watch and report (`WAITS_AT`). It still needs past the
   limit, and work that isn't stuck, finished, closed, cancelled, or stopped. `refusal_to_close` is
   unchanged. It calls `is_waiting`, so work past Watch and report's limit is closed with the
   `Closed` entry as today. Work there within its limit is still refused as
   `CantClose.DIDNT_COME_TO_THE_WARDEN`.
2. **The retry stays Release-only** (`retrying.py`). The new `waiting.is_waiting_at_release` is
   `is_waiting` plus the stage being Release, and `refusal_to_retry` reads it. A retry of work
   waiting at Watch and report is refused as `CantRetry.NOT_STUCK_OR_WAITING`, whose text already
   says "waiting at Release past its time limit".
3. **After the close, Watch and report reads nothing again.**
   - `Given` has a new field, `ended: bool = False`. `given_to_a_stage` sets it from `place.ended`,
     so the stage learns the work ended through its contract, not by reading the record.
   - `read_again.reads_again(given)` says whether there's a read: Release deployed in this round,
     and the work hasn't ended. It's the one home of that fact. `read_again` uses it, and so does
     the conveyor's `_needs_the_release_part`, so ended work's footprint isn't read either.
   - In `conveyor.step`, a call still out is asked again unless `_ended_read` holds: the work
     ended, it stands at Watch and report, and the call is the read (`is_a_read`). Then the step
     runs the stage. An unanswered delete is still asked again.
   - This covers both a close per item 1 and the D-150 close of work stopped at Watch and report.
     Both are `place.ended` at Watch and report.
4. **The round branches are still deleted** as built. `branches.py` is untouched: each delete is
   named before it's made, made only while the head is SDS's commit, otherwise left. A delete that
   couldn't check still raises by name after the close. `limits.py:51-52` keeps counting ended
   work at Watch and report, so that work stays past its limit as an alert. The Warden's stop is
   asked before anything in the step, so it holds the deletes.
5. **The work ends.**
   - The line names each branch, deleted or left, with no read part, and the next step answers
     `FINISHED`.
   - `stage.py` has a new fixed text, `ENDED_LINE`: "the work names no round branch to delete, and
     it ended, so the app Release deployed isn't read again". Ended work whose app Release deployed
     and that names no round branch gets it.
   - Ended work Release didn't deploy keeps `NOTHING_LINE`, which is still true for it.
   - The words check passes.
6. **No second line.** The stage adds its one line. The `Closed` entry's body is unchanged.
7. **Docstrings** follow the behaviour: `waiting.py` (the contract), `closing.py`, `retrying.py`,
   `close_the_work.py`, `conveyor.py`, `stage_contract.Given`, `watch_and_report/__init__.py`,
   `stage.py`, `read_again.py`.

## Tests

I wrote the tests first and saw them fail: 11 of the 15 conveyor tests, and the stage tests on an
import error. Then I wrote the code.

New, in `tests/orchestrator/close_waiting/`. The work there is deployed and waits at Watch and
report in two ways, parametrized: on another commit, with the next read still out; or on a read that
couldn't check in all of its tries.

- `test_rule_6.py`: the close is stored at Watch and report. The work finishes with one Watch and
  report line, `DONE`, naming the deleted branch. No read is added, and no second delete.
- `test_rule_21.py`:
  - After the close, no read is placed or asked again; the running-commit station gets nothing new.
  - Steps run again after the finish add nothing, and the work isn't past its limit.
  - A delete that couldn't check in its tries, then closed, still raises `CouldntCheckError` by
    name on each step, adds nothing, and stays past its limit.
- `test_rule_25.py`: after a D-150 close at Watch and report, the delete is recorded naming the one
  branch before GitHub is asked. A branch with a foreign head is left, and the line names that head.
- `test_rule_35.py`: work stopped at Watch and report, then closed (D-150).
  - The Warden's stop holds: `HELD`, nothing kept, no delete asked.
  - Once the stop is clear, the work finishes with the branch deleted and no read made.
- `test_who_may_act.py`:
  - Waiting work at Watch and report may be closed.
  - Within its limit, the close is refused by name (`CantClose.DIDNT_COME_TO_THE_WARDEN`).
  - A retry of it is refused by name (`CantRetry.NOT_STUCK_OR_WAITING`), with no `Retried` added.

New stage-level tests, in `tests/watch_and_report/test_rule_6.py`:

- Ended deployed work gives only the delete call and a line naming the branch. No read, and no
  Release part needed.
- Ended deployed work with no branch gets `ENDED_LINE`, not `NOTHING_LINE`.
- Ended work Release didn't deploy, with no branch, keeps `NOTHING_LINE`.

The retry at Release is still pinned by the existing `waiting/` and `retry/` tests. They're
unchanged and pass.

### Existing tests changed, and why

- `tests/orchestrator/waiting/test_who_may_act.py`:
  - `test_work_past_its_limit_at_another_stage_is_refused_both_acts` pinned "waiting is Release
    only" for the close, so it now leaves out Watch and report as well as Release.
  - Two tests are added there in its place: at Watch and report past the limit, the close is
    allowed and the retry is refused; within the limit, both are refused.
  - The module docstring now says what the file proves.
- `tests/watch_and_report/conftest.py`: `AtWatch` has a new `ended` field, passed to `Given`.
  Only the fixture changed.
- `tests/watch_and_report/test_rule_6.py`: three tests added, and the docstring now names them.

No other existing test needed a change. These pass unchanged: `close/test_closing_stuck_work.py`,
`test_closing.py`, and `close/test_closing_stopped_work.py`. Its Watch and report case
(`test_work_stopped_at_watch_and_report_is_closed_and_the_stage_runs_again`) uses work that isn't
deployed, so it made no read before either.

## Checks run

- `uv run pytest tests/orchestrator tests/watch_and_report`: 2,321 passed. One error, from the host:
  `cancel/test_with_the_login_checker.py::test_a_cancel_is_stored_in_the_postgresql_record`
  (`fe_sendauth`, as the handoff expects).
- Collected count: 11,265, which is 11,246 plus 19 new: 15 in `close_waiting/`, 3 stage-level, and
  in `waiting/test_who_may_act.py` 2 new minus 1 parametrized case dropped.
- `make check` locally: lint, types, areas, words, secrets, secret files, pins, and exception text
  passed. Tests failed only on the host's PostgreSQL login (`fe_sendauth`): 1,011 errors and 14
  failures across `tests/record/`, `tests/instance/web/`, `tests/intake/`, `tests/decide/`, and one
  `tests/orchestrator/cancel/` test that logs in. Also failing:
  `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, which runs the suite inside
  itself and hits the same logins. None of these touch the changed code. CI is the proof.
- `code-standards risk --repo .`: `normal`, so no vendor review is needed.
- `/code-review` (medium) gave four findings:
  - **Taken.** The ended text was given to all ended work with no branch, including work Release
    never deployed. Narrowed to deployed work, with a test.
  - **Not taken (nit).** The retry refusal text for Watch and report doesn't hint at the close.
    The handoff asks only for a refusal by name, and the text is accurate. Left as is.
  - **Not taken (nit).** `src/sds/instance/web/wardens_paths.py` docstring still lists only
    Release waiting for `POST /closes`. It's outside this handoff's allowed files, so it's listed
    under follow-ups. The `place.py` docstring it also named speaks only of the retry, which is
    still Release's, so it's accurate.
  - **Pre-existing.** Ended work at Watch and report counts against its limit until the stage's
    line. That's intended: rule 21's alert for a delete that couldn't check (`limits.py`).

## Self-review

- One home for "is there a read here": `reads_again`, used by the stage and the conveyor.
  `is_waiting` stays the one waiting predicate. `is_waiting_at_release` builds on it, with no copy.
- The stage still reads only its `Given`. The conveyor decides only whether to ask an unanswered
  call again, and it uses `place.ended`, which it already holds.
- Nothing catches an exception. The delete's couldn't check is raised as before.
- No new entry kind, field on an entry, or migration. `Given.ended` is a field of the stage
  contract, not of the record.

## Concerns

- **What "waiting at Watch and report" covers.** It's read as `waiting.py` reads it for Release:
  past the stage's limit and nothing else (not stuck, finished, closed, cancelled, or stopped). So
  the Warden may also close work past Watch and report's limit because a round branch's delete
  couldn't check after the tries, not only because of the read (D-149). That close is harmless:
  - the deletes still run;
  - a delete that still couldn't check still raises and stays past its limit;
  - `test_rule_21_a_delete_that_couldnt_check_still_raises_after_the_close_and_alerts` proves it.

  Telling the cases apart would mean reading the record's replies in `closing.py`, which reads only
  `Place` and `PastLimit` by its contract. If HQ wants the close limited to the read's cases, that's
  a follow-up.
- **`ENDED_LINE` is close to unreachable through the conveyor.** Release deploys only after a merge
  of a `Made` commit, so deployed work always names a round branch. The text guards the stage's own
  contract, and the stage-level test proves it.
- **The ended read covers a cancel too.** `Given.ended` is a cancel or a close. A cancel stops
  counting once Release starts, so in practice only a close reaches a deployed read. D-152 names
  the close, and the code reads `place.ended` rather than `place.closed`, since D-151 treats the
  two the same.

## Follow-ups

- `src/sds/instance/web/wardens_paths.py` module docstring: `POST /closes` should also name work
  waiting at Watch and report (D-152) and stopped work at Make or later (D-150). It's outside this
  handoff's allowed files.
- The `Closed` entry's text (#160 follow-up 3), as the handoff says.

## Rules followed

- **5** (the flow runs one way): a close at Watch and report ends the work there. Nothing moves
  back.
- **6** (every stage is accounted for): Watch and report adds its one line, naming each branch. The
  stage gets no second line. Proven by `close_waiting/test_rule_6.py` and
  `watch_and_report/test_rule_6.py`.
- **9** (a broken change can be rolled back; the Warden chooses): the close is one of the Warden's
  choices for work whose app reports another commit. No rollback is built here.
- **10** (two acceptances): not touched. The change is after Release.
- **11** (the record names who acted): the `Closed` entry names the Warden, as before. The stage's
  line is by the instance.
- **18** (no instance holds the full hosting credential): not touched. No landlord call.
- **21** (never waits silently; a retry is safe):
  - a delete that couldn't check still raises and stays past its limit as an alert;
  - steps run again after the close add nothing;
  - a still-out read isn't asked again, so nothing waits on it;
  - proven by `close_waiting/test_rule_21.py`.
- **23** (a secret never reaches a line): the new text is fixed. The line holds only branch names
  and heads, as before.
- **25** (a module acts only on what its work names; a delete says what it deletes first): the
  delete is recorded, naming the one branch, before GitHub is asked. Proven by
  `close_waiting/test_rule_25.py`.
- **27** (Release puts live the candidate Verify checked): not touched.
- **28** (SDS only adds to the record): the close and the stage's line are added. Nothing is edited
  or removed.
- **30** (outside input is checked): the close's arrival is checked by the existing path. Replies
  to the delete are read strictly as before.
- **35** (the Warden's stop outranks everything): the stop holds the deletes of closed work at Watch
  and report. Proven by `close_waiting/test_rule_35.py`.
- **36** (a rolled-back change is held): not touched. Nothing rolls back.

## Build qualities

1. **One home for each fact.** "Is there a read" is `reads_again`. "Waiting" is `is_waiting`, and
   `is_waiting_at_release` builds on it. `WAITS_AT` names the stages once.
2. **Couldn't check is never fine.** A delete that couldn't check raises after the close. A read
   that couldn't check is no longer asked once the work ended, but it never counts as passed: the
   line has no read part.
3. **One part, one job.** The stage decides what to say. The conveyor decides whether to ask a call
   that's still out. The predicates decide who may act.
4. **Stated contract, checked.** The ended fact reaches the stage through `Given.ended`, and
   `contract_problems` still checks what comes back.
5. **Tests prove behaviour and run.** 19 new tests, written first and seen failing.
6. **Nothing dead.** `deployed_in_round` left `conveyor.py`'s imports, since `reads_again` holds
   it.
7. **Documents say what the code does.** Every docstring named above was updated. The one stale
   doc outside scope is a follow-up.
8. **Machine-checked standards.** `make check` covers words, format, types, areas, and the rule
   test names.

## Standards followed

- **Code Brain 5** (never log secrets): no log line is added. Lines hold only fixed text, branch
  names, and commits.
- **Code Brain 4** (never swallow an exception): nothing new catches. `CouldntCheckError` is raised
  as before.
- **Code Brain 3** (structured JSON logs): no log line is added.
- **Roads** `linting-formatting`, `ci-gate`, `testing-strategy`: `make check` (Ruff, types, words,
  areas, tests) and CI. Each rule's test is written first and named `test_rule_<n>_...`.

## Proof

- CI run: `48824815822` (PR #161): success, `all checks: passed`.
- Collected: `11265 tests collected, 11265 passed`.
