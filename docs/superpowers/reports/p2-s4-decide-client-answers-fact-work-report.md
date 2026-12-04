Outcome: done

# Report: the client answers work that came in because something happened, once Decide has asked (D-118, piece 3b)

Worker W-426. Branch `hq/p2-s4-decide-client-answers-fact-work`, PR
[AlobarQuest/sds#65](https://github.com/AlobarQuest/sds/pull/65), based on `origin/main` at `c08c4c5`.
Before the final push I merged `origin/main` at `8a35448` (#64, piece 2b), which merged with no
conflict.

## What I built

Each of HQ's choices is built as written.

1. **The path refuses an answer before Decide's call.** `CantAnswer.SOMETHING_HAPPENED` is replaced by
   `CantAnswer.NOT_ASKED` ("Decide hasn't asked the client to answer"). At the door "something happened",
   `refusal_to_answer` gives it unless the entries hold a `Called` in the answer's round for which
   `sds.orchestrator.place.asks_the_client_at_decide` is true. That function is reused; the check is in
   `answering._asked`. The path's `_answer_of` runs `standing_of` before `record.add`, so an early answer
   is refused by name and nothing is added. The door "someone asked" is unchanged. `version_to_answer`
   now checks only that the door can be read, and `door_refusal` is gone.
2. **One place holds the call check.** `standing_of` passes the entries before the answer to
   `refusal_to_answer`, which holds the check. The path's read before adding, its read after adding, and
   Decide's `_answer_to` all go through it. `add_an_answer.py` didn't need to change.
3. **A kept answer decides before coverage is read.** `DecideStage.run` reads the kept answer first at
   both doors. When there is one, `_judged` gives the line. That code was the request door's inline code,
   moved into a function and not copied. Approval gives done with `APPROVED_BY` the client. Refusal gives
   nothing needed, naming the version and its fingerprint. A fingerprint that isn't the stored version's
   raises `NotTheStoredVersionError`. The reader and `what_covers` aren't called.
4. **An answer with no call before it raises by name.** `AnsweredAtThisDoorError` is renamed
   `AnsweredWithNoCallError`, because the old name now misleads: an answer at this door is normal.
   `_answer_to` raises it when `standing_of` gives `NOT_ASKED`. Its message is "the client's answer to
   work that came in because something happened has no call before it".
5. **With no answer, nothing changes from #63:** coverage, then the call when nothing covers.

I updated the docstrings that went stale: `answering.py`'s module docstring (it said D-118 is open),
`stage.py`'s module docstring and the error's docstring, and `decide/__init__.py`. The docstring in
`intake/answers.py` names `CantAnswer` by class only, so it's still accurate and I left it.

## Tests and checks

- `make check` with `SDS_TEST_DATABASE` on `sds_test_hq_w_426` (local PostgreSQL 16) ended
  `all checks: passed`. Every check passed: lint, format, types, tests, areas, words, secrets, and secret
  files. `recorded failures: 0 failed`.
- **Collected tests:** 5,301 at `c08c4c5`, and 5,323 on this branch before the merge, so 22 are new.
  After merging `origin/main` at `8a35448`, which brings #64's tests, 5,417 were collected and all
  5,417 passed, locally and in CI.
- **Before the code:** I ran the new and changed tests first, and 23 failed. Four errors were the
  PostgreSQL tests, run without the variable at that point. All passed after the change.
- **Mutation 1:** I made `refusal_to_answer` accept an answer with no call (`if False:`). 10 tests
  failed, among them the path's refusal tests, the no-call case built by hand, and the stage's
  raise-by-name tests.
- **Mutation 2:** I made the stage read coverage before the kept answer, returning covered first. 5
  tests failed: `test_rule_7`'s reader that fails if read (both answers), the directive-after-the-call
  refusal test, `test_rule_31`'s client approval with a covering directive, and the answer before the
  stage runs with coverage. I restored both files from copies I'd made before the mutations. The
Decide tests and `make check` then passed. The mutations were run before the PostgreSQL path tests
were added.
- **CI:** passed on the merged code commit. The following section gives the run and its timing.
- `code-standards risk --repo .` gave `normal` on the first commit and again on the final code
  commit, so I didn't run `vendor-review`.
- `/code-review` (high) found no correctness bug and five nits. The following section says what I did
  with each.

### CI

Run [47371852352](https://github.com/AlobarQuest/sds/actions/runs/47371852352) ran on `e835b82`,
the final code commit, merged with `origin/main`, before this report's last edit. `make check` ended
`all checks: passed`, with `tests: passed (5417 tests collected, 5417 passed)` and
`recorded failures: 0 failed`. The tests check took about 4 min 7 s: the types line printed at
16:05:15 UTC, and the tests line at 16:09:22 UTC. The whole `make check` step took 4 min 19 s. An
earlier run, 47366674481, passed on the first code commit with 5,321 tests.

## Tests added or changed

- `tests/decide/test_the_door_something_happened.py` (new, the path at this door):
  - Before Decide's call, the answer is refused with `NOT_ASKED` and nothing is added.
  - After a call that doesn't ask the client at Decide in this round, it's refused the same way. The
    call is at Propose, in round 2, to the Warden, or to a model.
  - After Decide's call, approve and refuse are each stored.
  - A second, different answer is refused, and the first stands.
  - An `Answered` built into the record by hand before the call is refused by name, even with a call
    after it.
- `tests/decide/test_rule_21.py`: at this door, after Decide's call, the same answer sent again is
  stored and adds nothing.
- `tests/decide/test_the_door_something_happened_on_postgresql.py` (new): on the PostgreSQL record,
  an answer before Decide's call adds no row. After the call, the first answer is kept and a
  different one is refused.
- `tests/decide/conftest.py`: `called`, and the `happened` and `asked` fixtures, shared by the three
  files in the preceding items, and a `cant_answer` helper for them.
- `tests/decide/test_add_an_answer.py`: only the line-109 test changed. It asserts
  `CantAnswer.NOT_ASKED`, the no-call case, and is renamed `..._is_refused_before_decides_call`.
- `tests/orchestrator/decide/something_happened/`, through the conveyor:
  - `test_a_refusal.py` (new): the client's refusal after the call gives nothing needed with the
    fingerprint. The steps are ran, moved, finished, and finished, ending at Watch and report, and no
    stage after Decide is given the work (D-119).
  - `test_rule_6.py`: the client's approval after the call gives the client's done line and moves to
    Make.
  - `test_rule_7.py`: after the client's answer, a reader that fails if read is never called (both
    answers). A directive and a house rule that cover after the call don't override the refusal.
  - `test_rule_31.py`: the approval is recorded as the client's even when a directive covers by then.
  - `test_rule_21.py`: a step after the answer, run again, adds nothing twice.
  - `test_the_door.py`:
    - Line ~134: the answer before the stage runs still raises, now `AnsweredWithNoCallError`, and its
      message says "no call before it".
    - Line ~145: renamed `test_an_answer_at_this_door_after_the_call_is_the_clients_approval`. It now
      asserts the client's approval.
    - New: an answer kept before a call raises by name after the call.
    - New: an answer to another version raises `NotTheStoredVersionError`.
- `tests/orchestrator/decide/conftest.py`:
  - `Happening.to_the_call()` steps to Decide's call and checks it asks the client.
  - `Happening.answer()` sends the answer through the real path; it reuses `Deciding`.
  - `FailsIfReadAfterTheAnswer` is a reader that fails if read.
- The existing tests that cover a directive or house rule with no answer still give the machine's line
  (`test_rule_6.py`, `test_rule_31.py`), and they pass unchanged.

## Files changed

- `src/sds/decide/answering.py`, `src/sds/decide/stage.py`, `src/sds/decide/__init__.py` (docstring)
- `tests/decide/conftest.py`, `tests/decide/test_add_an_answer.py`, `tests/decide/test_rule_21.py`,
  `tests/decide/test_the_door_something_happened.py` (new), and
  `tests/decide/test_the_door_something_happened_on_postgresql.py` (new)
- `tests/orchestrator/decide/conftest.py`
- In `tests/orchestrator/decide/something_happened/`: `test_a_refusal.py` (new), `test_rule_6.py`,
  `test_rule_7.py`, `test_rule_21.py`, `test_rule_31.py`, and `test_the_door.py`
- This report

## Self-review and `/code-review`

The review's five nits, and what I did with each:

1. **An unreadable door gives `NOT_ASKED`.** `refusal_to_answer` tests `place.door is not
   Door.SOMEONE_ASKED`, so a door that can't be read (`None`) also requires the call. I kept it, because
   it fails closed: an unknown door can never let an answer through without a call. Both callers
   already turn an unreadable door into couldn't check first (`version_to_answer` and the stage's
   `_door`), so `refusal_to_answer` can't see it today. A new caller would get a refusal rather than
   couldn't check, so I'm noting it here. `CantAnswer` has no couldn't-check member, and adding one is
   outside this piece.
2. **The error's name.** Fixed: renamed to `AnsweredWithNoCallError`. The handoff allowed a rename.
3. **A test name said "couldn't check" while the test asserts `NotTheStoredVersionError`.** Fixed:
   renamed to `..._raises_by_name`.
4. **`cant_answer` was copied in two test files.** I first moved it into `tests/decide/conftest.py`
   and removed it from `test_add_an_answer.py`. Then I put `test_add_an_answer.py` back to its one
   pre-authorized change, because the handoff allows "that test only" there. So the helper has two
   copies: `test_add_an_answer.py`'s, and the conftest's that the new files use. Making that file
   import the shared one is a follow-up for HQ to authorize.
5. **An earlier report is stale.** `docs/superpowers/reports/p2-s4-decide-coverage-report.md` says work
   that came in because something happened has no proposal version for the client to answer. This
   piece makes that false. I didn't edit an earlier report; this report records the change.

### Small choices the model leaves open

- **Refusal order.** The existing refusals keep their order: not at Decide, stopped, cancelled,
  finished, not at Decide in this round, and decided. `NOT_ASKED` comes last. So covered work, whose
  Decide line is in and which had no call, is refused as `DECIDED`, not `NOT_ASKED`.
- **Which error wins.** An `Answered` in the round to a number with no stored version gives
  `CouldntCheckError` ("to no stored version") before the call check. This is the same as at the
  request door.
- **The kind check.** When a kept answer decides, the stage doesn't check that the version's kind is
  declared. The kind was checked before Decide's call, because coverage needs it. A kept answer with no
  call before it raises before any kind is read.
- **How the call is judged.** A call counts only in the answer's round and only before the answer in
  the record. A call added after an early answer doesn't make that answer count.

## Concerns

- **Changes to existing test files.** The handoff pre-authorized assertion changes in one test in
  `test_add_an_answer.py` and two in `test_the_door.py`. Only those changed among existing tests'
  assertions. I also did the following:
  - Renamed the ~145 test, and updated `test_the_door.py`'s module docstring, because both said the
    test raises.
  - Added new tests to existing rule files (`test_rule_6.py`, `test_rule_7.py`, `test_rule_21.py`,
    and `test_rule_31.py` under `something_happened/`, and `tests/decide/test_rule_21.py`). A rule's
    test has to be in its `test_rule_<n>.py`. I widened those files' module docstrings to say what the
    new tests prove.
  - Added `called`, `happened`, `asked`, and `cant_answer` to `tests/decide/conftest.py`, and
    `to_the_call`, `answer`, and `FailsIfReadAfterTheAnswer` to `tests/orchestrator/decide/conftest.py`.
- **"The real record".** I read the handoff's "with the real record as the existing tests use it" as
  the flow's record, which `test_add_an_answer.py` uses. To be sure, I added PostgreSQL cases too, in
  the same shape as `test_with_the_login_checker.py`.
- **The duplicate `cant_answer`.** It has two copies, because `test_add_an_answer.py` is limited to
  one change. Making it import the conftest's copy is a follow-up for HQ.
- **Stale prose outside this piece.** I searched `src/` for text that says the client can't answer at
  this door. There's none outside `src/sds/decide/`. The earlier build report
  `p2-s4-decide-coverage-report.md` still says it; this report is the correction.
- **`/tmp` files.** During the mutations I wrote backup copies and a check log directly in `/tmp`, not
  in a new directory. I removed each of them. Later logs went in a new `mktemp -d` directory, which I
  removed after use.
- **No standards gap.** The concerns this touches (error handling by name, and an outside arrival
  already checked by the path) are covered by the handoff's standards.

## Rules followed

- **1. No change without a decision.** Work at this door reaches Make only with Decide's done line,
  from a covering directive or house rule, or from the client's approval after the call. The tests are
  `test_rule_6.py` and `test_rule_31.py`.
- **2. SDS acts alone only where something covers the act.** This is unchanged from #63: when nothing
  covers and there's no answer, the stage calls the client, and the wait is an alert. The client's
  answer then decides. `test_rule_2.py` passes unchanged.
- **7. Only the client approves the client's work.** The client's approval is the only thing that
  approves uncovered work. A directive added after the call can't override the client's refusal, and
  can't stand in for their approval (`test_rule_7.py`, `test_rule_31.py`).
- **8. House rules.** A house rule that covers with no answer still gives the house rule's line, with
  no change. A house rule that covers after the client refused doesn't override the refusal
  (`test_rule_7.py`). Covering after the call is left out of this piece, as the handoff says.
- **31. An approval is proven, and the record says what kind it is.** The client's approval is recorded
  as `Approval.THE_CLIENT`. It's tied to the person the login token names and to the fingerprint
  computed from the stored version, and a mismatch raises `NotTheStoredVersionError`. A machine's
  approval is never recorded as the client's, and the client's is never recorded as a directive's
  (`test_rule_31.py`).
- **5. The flow runs one way.** A refusal ends the work. The conveyor accounts for each later stage
  and finishes, and nothing returns to Decide (`test_a_refusal.py`).
- **6. Every stage is accounted for.** Approval gives Decide's done line naming the client before Make.
  Refusal gives "nothing was needed" (`test_rule_6.py`, `test_a_refusal.py`).
- **21. Work never waits silently; a retry is safe.** The same answer sent again is stored and adds
  nothing. A Decide step after the answer, run again, adds no second line (`test_rule_21.py` and the
  path test). The wait on the call still alerts, unchanged.
- **30. Everything from outside is checked before it's used.** The answer is checked by the path
  (token, fields, version, fingerprint), and now also for Decide's call, before anything is added.
- **11. The record names who acted.** The `Answered` entry names the person the token checker names.
  The done line's `APPROVED_BY` says the client.
- **28. SDS only adds to the record.** An answer before the call is refused before the add, so it
  never uses up the version's key. Nothing is edited or removed.
- **12. An instance holds only its own client's secrets.** Doesn't apply: no secret is read or stored.
- **23. A secret never appears in a log or the record.** No refusal, error, or line repeats the token,
  the reason, or the work's name as it arrived. `NOT_ASKED` and the error message are fixed words.
  Test tokens are made at run time.
- **24. An exposed secret is dealt with at once.** Doesn't apply: there's no secret handling here.
- **35. The Warden's stop outranks everything.** Unchanged: a stop refuses the answer (`STOPPED`), and
  the conveyor's stop check runs before the stage. `test_rule_35.py` passes unchanged.

## Build qualities

1. **Every fact has one home.** The call check lives in `refusal_to_answer` through `_asked`, and it
   reuses `asks_the_client_at_decide`. Judging an answer is one function, `_judged`, for both doors.
   `cant_answer` is one copy.
2. **Couldn't check is never reported as fine.** An unreadable door, record, or reader is still
   couldn't check. An answer with no call raises by name; it's never an approval or a refusal.
3. **One part does one job.** `run` chooses the source of the decision. `_judged` judges an answer,
   `_by_what_covers` reads coverage, and `_answer_to` finds the kept answer.
4. **Parts talk through a stated contract.** The path and the stage share `standing_of`, and tests on
   both sides check it.
5. **Tests prove behavior, and they run.** There are 22 new collected tests, and two mutations each
   make tests fail.
6. **Nothing dead stays.** `door_refusal` and `CantAnswer.SOMETHING_HAPPENED` are removed.
7. **A document says what the code does.** I corrected the stale docstrings in `answering.py`,
   `stage.py`, and `decide/__init__.py`. The earlier report's stale text is under concerns.
8. **A standard that matters is checked by a machine.** `make check` runs lint, types, words, areas,
   and secrets, and it passed.

## Standards followed

- **Code Brain 4 (BLOCK): never silently swallow an exception.** No new `except`. Every refusal is
  returned by name (`NOT_ASKED`), and every error is raised by name (`AnsweredWithNoCallError`,
  `NotTheStoredVersionError`, `CouldntCheckError`).
- **Code Brain 5 (BLOCK): never log secrets.** No logging was added, and no message repeats the token,
  the reason, or the work's name as it arrived.
- **Code Brain 3 (BLOCK): structured JSON logs.** Doesn't apply: no logging was added.
- **Code Brain 8 (WARN): a generic answer to the caller.** The path's refusal is a fixed sentence from
  `CantAnswer`.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff lint and format and the type
  check pass in `make check`. Tests were written first and run in the gate, and nothing is skipped or
  marked.
