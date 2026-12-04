Outcome: done

# Report: the client answers work that came in because something happened, once Decide has asked (D-118, piece 3b)

Worker W-426. Branch `hq/p2-s4-decide-client-answers-fact-work`, PR
[AlobarQuest/sds#65](https://github.com/AlobarQuest/sds/pull/65), based on `origin/main` at `c08c4c5`.
`origin/main` hadn't moved by the final push.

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
- **Collected tests:** 5,301 at `c08c4c5`, 5,321 after.
- **Before the code:** I ran the new and changed tests first, and 23 failed. Four errors were the
  PostgreSQL tests, run without the variable at that point. All passed after the change.
- **Mutation 1:** I made `refusal_to_answer` accept an answer with no call (`if False:`). 10 tests
  failed, among them the path's refusal tests, the no-call case built by hand, and the stage's
  raise-by-name tests.
- **Mutation 2:** I made the stage read coverage before the kept answer, returning covered first. 5
  tests failed: `test_rule_7`'s reader that fails if read (both answers), the directive-after-the-call
  refusal test, `test_rule_31`'s client approval with a covering directive, and the answer before the
  stage runs with coverage. I restored both files and checked that `git diff` was empty.
- **CI:** on run 47366674481, on the code commit, `make check` ended `all checks: passed`, with
  `tests: passed (5321 tests collected, 5321 passed)` and `recorded failures: 0 failed`. The following
  section gives the timing.
- `code-standards risk --repo .` gave `normal`, so I didn't run `vendor-review`.
- `/code-review` (high) found no correctness bug and five nits. The following section says what I did
  with each.

### CI

Run [47366674481](https://github.com/AlobarQuest/sds/actions/runs/47366674481) ran on the code
commit, before this report was added. It passed, and its tests check took about 6 min 37 s: the
types line printed at 15:37:04 UTC, and the tests line at 15:43:41 UTC. The whole `make check` step
took 6 min 56 s.

## Tests added or changed

- `tests/decide/test_the_door_something_happened.py` (new, the path at this door):
  - Before Decide's call, the answer is refused with `NOT_ASKED` and nothing is added.
  - After a call that doesn't ask the client at Decide in this round, it's refused the same way. The
    call is at Propose, in round 2, to the Warden, or to a model.
  - After Decide's call, approve and refuse are each stored.
  - The same answer sent again adds nothing (rule 21).
  - A second, different answer is refused, and the first stands.
  - An `Answered` built into the record by hand before the call is refused by name, even with a call
    after it.
- `tests/decide/test_add_an_answer.py`: the line-109 test now asserts `CantAnswer.NOT_ASKED`, the
  no-call case, and is renamed `..._is_refused_before_decides_call`. Its `cant_answer` helper moved to
  `tests/decide/conftest.py`, so both files share one copy. That's an import change in this file, and
  no other assertion changed.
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
- `tests/decide/conftest.py` (the shared `cant_answer`), `tests/decide/test_add_an_answer.py`, and
  `tests/decide/test_the_door_something_happened.py` (new)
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
4. **`cant_answer` was copied in two test files.** Fixed: one copy, in `tests/decide/conftest.py`.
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

- **Files beyond the handoff's list.** The handoff named `tests/decide/` "fixtures" and the one test
  at line ~109. I also changed `tests/decide/conftest.py` (I added `cant_answer`) and removed the local
  `cant_answer` definition from `test_add_an_answer.py`, after the review found it copied. No assertion
  outside the named ones changed.
- **Test names and docstrings.** The handoff pre-authorized the assertions at lines ~134 and ~145. I
  also renamed the ~145 test and updated `test_the_door.py`'s module docstring, because the old ones
  said the test raises.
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
5. **Tests prove behavior, and they run.** There are 20 new collected tests, and two mutations each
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
