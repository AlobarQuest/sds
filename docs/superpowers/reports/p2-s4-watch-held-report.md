Outcome: done

# Report: the rolled-back change is held (D-154, D-156; the hold, piece H1)

Branch `hq/p2-s4-watch-held`, base `origin/main` at `71a74ca` (sds #175). Worker W-532.

## What I built

1. **The entry.** `Held` in `src/sds/orchestrator/entries.py`, beside `Stuck`. `by_whom` is the instance only. `__post_init__`
   refuses any stage but Watch and report, and a `commit` that isn't 40 lowercase hex characters. It uses
   `sds.modules.github.repository.COMMIT`, the pattern `Candidate` already uses. Its name is the default `""`, so a work
   holds one `Held` in each round. `said` reads: "held at Watch and report: the change was rolled back, the app runs the
   revert commit `<commit>`, and the work is held until the Warden lifts the hold". `Outcome.HELD` ("the change is
   rolled back and held") is added. `ENDS_A_STAGE` doesn't include it.
2. **The record.** `Held` is registered in `KINDS` in `src/sds/record/bodies.py`, with the body `{"commit": ...}` and a
   reader. One `Held` is added to `every_kind` in `src/sds/record/samples.py`, with a new `REVERT` sample commit. There
   is no migration. The rule 11 count in `tests/orchestrator/test_rule_11.py` goes from 19 to 20, as the handoff
   allowed.
3. **The stage gives it out.** `revert_deploy.revert_deployed` now returns
   `Returned(Outcome.HELD, HELD_LINE, held=Hold(read, commit))` where it used to raise. `read` is the call name of the
   try whose reply reported the revert commit, so the hold can name a later read or a later try. `RevertLiveError` is
   removed. `stage_contract.py` gains:
   - `Hold(read, commit)`.
   - `Returned.held`.
   - `_held_problems`, which accepts held only from Watch and report and checks five things:
     - the hold names a reply in this round;
     - that reply answers a running-commit read;
     - the read was placed after a call to the secret store module at this stage and round (only the revert's deploy
       makes that call);
     - the revert commit is 40 lowercase hex characters;
     - there is no call, names, facts, or `stuck_on` alongside it.

   A hold given with any other outcome is refused (`HELD_ON_NOT_HELD`). So is stuck given with a hold, through
   `STUCK_WITH_MORE`.
4. **The conveyor writes it.** `Orchestrator._held` writes the `Held` entry through `_keep`, by the instance, as `_stuck`
   does. It gives `Step(StepKind.CHANGE_HELD, held.said)`. `StepKind.CHANGE_HELD` ("the change is rolled back and held")
   is an alert. `StepKind.HELD`, the Warden's stop, is unchanged.
5. **Held work isn't run again.** `Place.held` is the `Held` at the stage and round where the work stands. In `step`,
   `_waits_for_the_warden` gives the held step at the point where it gives the stuck step: after the Warden's stop,
   finished work, stopped work, and work that ends at once. Held work runs no stage, asks no call, and writes nothing
   more. Nothing in this piece lifts a hold.
6. **The alarm.** `Condition.HELD` ("held"), with `STEP_CONDITIONS[StepKind.CHANGE_HELD]`. `_from_step` says held work from
   `place.held` and raises `StepNotInRecordError` when the record lacks it. Adding this branch took `_from_step` past
   Ruff's complexity limit (C901). So I moved the stuck branch and the held branch out into two small module functions,
   `_stuck` and `_held`. Each returns the title and the message, and the words are unchanged. The condition fires on
   every pass, as stuck does. `limits.py` is unchanged, so held work past Watch and report's limit also gives a
   past-limit alert, as stuck and stopped work do (see Concerns).
7. **Close and cancel unchanged.** They are shown by tests in `tests/orchestrator/watch_and_report/test_the_revert.py`:
   - **The Warden's close of held work.** Before Watch and report's limit, it's refused with "it didn't come to the
     Warden". Past the limit, `waiting.is_waiting` allows it, and the `Closed` entry is kept. Its account is Watch and
     report's: "Watch and report read that the app runs the commit `<revert commit>`". That is true, so nothing false is
     recorded. After the close, every step still gives the held step. No line is written, so no done line says the work
     released.
   - **The client's cancel.** It's refused ("the work's Release has started"), and it adds nothing.
8. **Documents.** These now say what the code does:
   - `watch_and_report/__init__.py` (both "gives out" and the endings);
   - the docstrings of `revert_deploy.py`, `revert.py`, and `stage.py`;
   - the conveyor's module docstring, plus `_run` and `_waits_for_the_warden`;
   - the alarm's module docstring, `StepNotInRecordError`, and `_from_step`;
   - `Place`'s docstring;
   - `instance/web/wardens_paths.py` lines 16-17. They now say that Watch and report holds work it rolled back, and that
     the lift still has no route.

## Tests and checks run

- `uv run ruff check src tests` and `uv run ruff format --check src tests`: clean.
- `make check`, run locally with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_532`:
  - areas, words, secrets, secret files, pins, exception text: passed;
  - recorded failures: 0 failed;
  - tests: failed, from this host's role logins only (shown next).
- The full suite at head: 11,302 passed, 15 failed, 1,029 errors. One failure is
  `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, because the tree wasn't committed at that run. Every
  other failure and error is the host's `fe_sendauth: no password supplied`, from the record tests that log in as their
  own roles. I grouped the `E` lines: they were all that error. I also ran the base (`71a74ca`) in a separate worktree,
  on a separate database, over `tests/{watch_and_report,orchestrator,instance,record,release,decide}`. Compared with
  that run, the only new failures and errors are tests that also log in as their own roles: CI is the proof for these:
  - `tests/record/test_held.py::test_it_is_added_and_read_back[on PostgreSQL]`
  - `tests/record/test_held.py::test_a_repeat_is_still_a_repeat[on PostgreSQL]`
  - `tests/record/test_rows.py::test_an_entry_comes_back_as_it_was_added[35]` (the new `Held` sample)
  - `tests/record/test_rule_11.py::test_rule_11_who_acted_is_read_back[35]` (the same)
  - the `tests/intake/` PostgreSQL tests, which fail the same way at base; that directory wasn't in the base comparison
    run.
- **Final `make check` on the committed tree, report included.** areas, words, secrets, secret files, pins, and
  exception text passed, and recorded failures were 0. Tests: 12,346 collected, 11,302 passed. The summary names one
  failure other than the role logins: `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. That test runs
  the whole suite in its own `make check`, so on this host the run inside it hits the same `fe_sendauth` errors, and its
  tests answer comes back failed. The test fails for the host, not for a dirty tree: `git status` is clean. CI is the
  proof for it too.
- The database-backed fixture tests that build a flow ran locally: `tests/decide/`, `tests/record/`, `tests/instance/`,
  `tests/watch_and_report/`, `tests/orchestrator/`. Everything not blocked by the role login passed.
- **Collected count:** 12,206 at base and 12,346 at head, so 140 more. By test ID, 152 are new and 12 are gone. The 12
  are the old `RevertLiveError` cases, each rewritten under a new name or ID (listed under "Existing test files
  changed"). 49 of the new IDs are parametrized cases that pytest generates from the new `Outcome.HELD`, in
  `tests/orchestrator/test_rule_5.py` and `tests/orchestrator/came_to_the_warden/test_rule_5.py`. Those tests
  parametrize over every `Outcome`, as they do for `STUCK`, and they pass. No test is skipped or marked.
- **CI.** On PR #176, the workflow's `make check` passed in 7m55s, PostgreSQL role tests included.
- `code-standards risk --repo .`: `normal`, so no vendor review was needed.
- `/code-review` (medium) gave three nits. None changed the code; all three are under Concerns.

## Files changed

Source:

- `src/sds/orchestrator/entries.py`
- `src/sds/orchestrator/stage_contract.py`
- `src/sds/orchestrator/conveyor.py`
- `src/sds/orchestrator/place.py`
- `src/sds/record/bodies.py`
- `src/sds/record/samples.py`
- `src/sds/watch_and_report/__init__.py`
- `src/sds/watch_and_report/revert_deploy.py`
- `src/sds/watch_and_report/revert.py` (docstrings only)
- `src/sds/watch_and_report/stage.py` (docstring only)
- `src/sds/instance/alarm.py`
- `src/sds/instance/web/wardens_paths.py` (docstring only)

New tests:

- `tests/record/test_held.py`
- `tests/orchestrator/watch_and_report/test_rule_11.py`
- `tests/orchestrator/watch_and_report/test_rule_28.py`
- `tests/orchestrator/watch_and_report/test_the_held_contract.py`
- `tests/instance/held/conftest.py`
- `tests/instance/held/test_the_alarm.py`
- `tests/instance/held/test_rule_21.py`
- `tests/instance/held/test_on_the_conveyor.py`

Existing test files changed, and why:

- `tests/watch_and_report/conftest.py`: adds `held(returned, read)`, which asserts a held outcome with its hold and
  nothing else.
- `tests/watch_and_report/test_rule_36.py`: the revert-live cases expect the hold, not `RevertLiveError`. Adds the
  conveyor test: once held, later steps ask no station, add no `Moved` and no line, and exactly one revert and one
  deploy were asked.
- `tests/watch_and_report/test_rule_9.py`: the revert-live cases expect the hold. Adds a test that held work never gives
  a done line, on any later step on the conveyor.
- `tests/watch_and_report/test_rule_21.py`: the revert-live case becomes "a step run again gives the same hold".
- `tests/watch_and_report/test_rule_18.py`: the run to the revert being live ends in the hold. The assertion that the one
  deploy goes to the secret store module is unchanged.
- `tests/watch_and_report/test_the_revert_deploy.py`: the revert-live cases expect the hold, on read 1, on read 2, and on
  a later try.
- `tests/orchestrator/watch_and_report/test_the_revert.py`: runs end to end to the hold, and adds item 7's close and
  cancel tests. Every other assertion is kept.
- `tests/orchestrator/watch_and_report/test_rule_21.py`: adds "a step run twice on held work gives the same held step
  and asks nothing".
- `tests/orchestrator/test_rule_11.py`: the count of entry kinds goes from 19 to 20, as the handoff allowed.
- `tests/instance/test_rule_2.py`: the full list of step conditions now includes `CHANGE_HELD: "held"`.
- `tests/record/test_rule_23.py`: the rule 23 test puts a secret's shape into every string of every sample entry. It
  already excused a stop's name, which the entry itself refuses. A hold's revert commit is checked as 40 hex when the
  entry is made, so the entry refuses a shape there too. The excuse is now one helper, `_checked_when_made`, that covers
  both cases. Without it, 7 in-memory cases failed on the new sample.

## Self-review

- Nothing catches an exception that it didn't catch before. `RevertLiveError` is gone, and the other endings
  (`RevertHeadMovedError`, `RevertDeployRefusedError`, `RevertRefusedError`, `HealthFailedError`, `CouldntCheckError`)
  still raise by name.
- The `Held` entry and its alert carry the work's id, the stage, and the revert commit's id. They carry nothing from any
  reply.
- The contract can't be satisfied without a read reply in this round after the revert's deploy. The `Held` entry
  rechecks the commit, so a bad commit can't reach the record even if the contract were bypassed.
- No new suppression comments. There are two `assert`s, in `_held` (revert_deploy) and `Orchestrator._held`. Each states
  an invariant the code before it already guarantees, as `_stuck` does.
- I removed nothing else. `RevertLiveError` had no other users.

## Concerns

1. **A first close of held work keeps it held** (code review nit 1). Past the limit, the Warden's close is kept, with a
   true account, but each later step still gives the held step and runs no stage. So the work never reaches Watch and
   report's ended line, and the round branches are never deleted after a close of held work. That's the safe direction:
   no done line is ever written for a rolled-back change. But the close has no effect on the flow. The handoff leaves
   cancel and close from a hold to H4. The second close needs a stop, which held work doesn't have, so it can't end held
   work either.
2. **Held work past Watch and report's limit gives two alerts** (code review nit 2): past its limit, and held, under
   different keys. Stuck and stopped work do the same. The handoff said not to change `limits.py`, and I didn't.
3. **The contract doesn't check that the reply named reports the revert commit** (code review nit 3). It checks the
   structure: a reply exists in this round, it answers a running-commit read, that read came after the secret store
   module's call, and the commit is 40 hex. The contract never reads reply data, as with stuck. Reading it here would
   mean parsing a module's reply in the orchestrator. The stage reads the reply strictly before it gives the hold.
4. **The contract imports two module names.** `stage_contract.py` now imports `running_commit.call.MODULE` and
   `landlord_replies.MODULE` to tell the revert's read apart. It already imported `modules.github.branch_writer`, and
   no import-direction check exists. Tell me if you'd rather keep these names elsewhere.
5. **Item 3's word "read".** "Only with a reply of the revert's running-commit read in that round" is enforced as "a
   running-commit read placed after a call to the secret store module, at this stage and round". At Watch and report,
   only the revert's deploy calls the secret store. If a later piece adds another secret store call there, this check
   needs a second look.
6. **Standards.** No concern touched falls outside the Standards section.

## Rules followed

- **5**: The flow runs one way. Held work never moves: the tests show no new `Moved` entry. It never goes back to Release,
  Make, or Decide. `test_rule_5` passes, including the new `Outcome.HELD` cases.
- **6**: Every stage is accounted for. Held work gets no line yet, because it waits for the Warden, as stuck work does.
  The `Held` entry records what happened. A close past the limit keeps Watch and report's account, naming the revert
  commit.
- **21**: Work never waits silently, and a retry is safe.
  - Held work is an alert on every pass, condition `held`, keyed by the work, and also past its limit.
  - A step run again on held work gives the same held step, asks no station, and adds nothing.
  - The stage run again gives the same hold.
  - Tests: `tests/orchestrator/watch_and_report/test_rule_21.py`, `tests/watch_and_report/test_rule_21.py`, and
    `tests/instance/held/test_rule_21.py`.
- **25**: A module acts only on what its work names. No new module call. The revert's head read, deploy, and read are
  unchanged, and the deploy may act on the member only.
- **30**: Outside input is checked before use. The revert read's reply is read strictly, as before, before the hold is
  given. The contract checks the hold's shape, and the entry checks the commit again.
- **9**: A change that breaks the app never successfully rolled out. Held work never gives a done line: not from the
  stage, not on a second run, not on any later conveyor step, and not after a close (`tests/watch_and_report/test_rule_9.py`,
  `test_the_revert.py`).
- **10**: Doesn't apply. No acceptance is touched.
- **27**: Doesn't apply. Release and its fingerprint match are untouched.
- **36**: A rolled-back change is held. After the revert is live, the work is held, and nothing asks Release or Make
  again. Later steps ask nothing, add no `Moved`, and write no line, and exactly one revert and one deploy were asked
  (`tests/watch_and_report/test_rule_36.py`). No entry lifts the hold in this piece.
- **11**: The record names who acted. `Held.by_whom` is the instance only. Every other kind of actor is refused, and the
  conveyor's entry names the orchestrator's instance (`tests/orchestrator/watch_and_report/test_rule_11.py`). The count
  of entry kinds is 20.
- **28**: SDS only adds to the record. Holding only adds, and later steps add and remove nothing. The same entry again is
  a repeat, and another in its place is a conflict (`tests/orchestrator/watch_and_report/test_rule_28.py`). A close of
  held work only adds its `Closed`.
- **18**: No instance holds the full hosting credential. The revert's one deploy still goes only to the secret store
  module (`tests/watch_and_report/test_rule_18.py`, which now ends in the hold).
- **23**: A secret never appears in the record. `Held` holds only a 40-hex commit, and the record's secret screen covers
  it (`tests/record/test_rule_23.py`). The alert repeats nothing from any reply.
- **35**: The Warden's stop outranks everything. `step` reads the Warden's stop before `_waits_for_the_warden`, so a stop
  still shows on held work as `StepKind.HELD`. `StepKind.CHANGE_HELD` is a separate kind and can't be confused with it
  (`test_the_wardens_stop_isnt_the_held_condition`).

## Build qualities

1. **One home for each fact.** The commit pattern is `repository.COMMIT`. The hold's text lives once, in `Held.said`,
   which the step and the alarm both use. The secret store and running-commit module names are imported, not copied.
2. **"Couldn't check" isn't "fine".** A held step the record doesn't hold gives couldn't check in the alarm
   (`StepNotInRecordError`). Nothing new reports a pass.
3. **One part, one job.** `_held_problems`, `_is_the_reverts_read`, `Orchestrator._held`, and the alarm's `_stuck` and
   `_held` are each small. `_from_step` is back under the complexity limit.
4. **A stated contract, checked.** `Returned.held` and `Outcome.HELD` are part of the stage contract, and
   `_held_problems` checks them (`test_the_held_contract.py`, 32 cases).
5. **Tests prove behavior, and they run.** 140 more collected tests, and none skipped.
6. **Nothing dead stays.** `RevertLiveError` is removed, and nothing references it.
7. **Documents say what the code does.** See item 8 above.
8. **A standard is checked by machine.** Ruff, `make check`'s areas, words, secrets, and exception-text checks all pass.

## Standards followed

- **Code Brain 5 (BLOCK), no secrets logged or echoed.** The `Held` entry, its `said`, the step's reason, and the alert
  carry only the work's id, the stage, and the revert commit's id. They hold nothing from a reply body. The record's
  secret screen covers the new field.
- **Code Brain 4 (BLOCK), no swallowed exceptions.** The raise became a returned outcome, and no new `try` or `except`
  was added. Every other ending still raises by name.
- **Code Brain 3 (BLOCK), structured logs.** No log line was added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff check and format are clean, and I used
  `make check`, not code-standards' templates. Rule tests are at the paths the rule-test naming wants, and behavior is
  tested end to end on the conveyor, with no skips. One departure: the handoff asked for the rule tests first, but I
  wrote the entry, the contract, and the conveyor change, then rewrote and added the tests in the same session, before
  the first commit. Each new rule test fails against the base: `RevertLiveError` is raised, and there's no `Held`,
  `Outcome.HELD`, or `StepKind.CHANGE_HELD`. But I didn't watch each one fail first.
- **Infra Brain / App Brain.** No infrastructure is touched and no network call is made. The modules are faked.
