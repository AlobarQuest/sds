Outcome: done

# Report: a rebuild that finds nothing left to change ends the work (p2-s4-nothing-left-to-change, W-495)

Branch `hq/nothing-left-to-change`, from `origin/main` at `b1ded97`. `origin/main` was still at
`b1ded97` before the push, so the merge brought in nothing.

## What I built

- **The end:** `src/sds/orchestrator/next_move.py`, `_after_verify`. Its first check, before
  `_the_same_change` and `_sds_check_accepts`, is `_nothing_left_to_change(place, outcome)`, which
  is true when all three hold: `place.round in place.rebuilt_rounds`, the outcome is
  `Outcome.NOTHING_NEEDED`, and `place.made is Outcome.NOTHING_NEEDED`. It holds for both doors.
- **The move:** `MoveTo(LAST, place.round, accounts_for=AFTER_VERIFY, because=...)`. Release and
  Watch and report each get a "nothing was needed" line, with no further round, no alert, and no
  acceptance entry of any kind. No new entry kind, fact, `MoveTo` field, or `StepKind`.
- **The words:** one home, the module constant `ALREADY_LIVE`, filled in with the round. The lines
  read: "nothing was needed, because nothing was left to change in rebuilt round 2, so the change
  was already live".
- **Docstrings:** one paragraph for the end in `next_move.py`'s module docstring, and one sentence in
  `_after_verify`'s. In `accepting.py`, only the module docstring's last sentence is rewritten. It
  no longer says the model's sentence isn't built, and it says what the client's answer gets before
  the ending lines are written. `CantAccept.REBUILT_CHANGE_UNSAID` and its text are unchanged.

### Small choices the model left open

1. **An unread door is named before the end.** The new check runs before `_sds_check_accepts`, which
   was the check that raised `DOOR.unread` at Verify. Without a guard, a rebuilt round with nothing
   left to change and an unread door would have ended silently. So inside the end's branch, a door
   of None raises `UnstatedCaseError(DOOR.unread)`, as `_the_same_change` does. HQ's three
   conditions stay the predicate `_nothing_left_to_change`; the guard sits where the end is taken.
   Pinned by `test_a_rebuilt_round_whose_door_couldnt_be_read_is_refused_by_name`.
2. **The tests pin the end's words as a literal**, in `tests/orchestrator/nothing_left/conftest.py`
   (`already_live`), rather than importing `ALREADY_LIVE`. The handoff states the text the lines
   must say, so a rewording is a behavior change the tests catch. `test_next_move.py` imports that
   one test helper.
3. **Release refusing `NOTHING_MADE`** is pinned through the conveyor by joining the real
   `ReleaseStage()` in `tests/orchestrator/nothing_left/test_unchanged.py`. The conveyor raises
   `StageRaisedError` whose cause is `NotReleasableError` naming `NOTHING_MADE`.
4. **The client's answer** is sent through `add_an_acceptance` with `tests.decide.conftest`'s
   `KnowsOneToken`, as `same_change/test_the_conveyor.py` does.
5. **Make's rebuild isn't built**, so the scripted Make says "nothing was needed" and keeps no
   `Made`, as the handoff says.

## Choice 4: the client's answer in such a round

The add-an-acceptance path isn't changed. What it answers, through the conveyor
(`nothing_left/test_the_clients_answer.py`), for an accept and for a not-accept:

| Door | Before the end is written (Verify's line in round 2, unread) | After the end is written |
|---|---|---|
| Someone asked | Refused, `CANT_ACCEPT`: `REBUILT_CHANGE_UNSAID` | Refused, `CANT_ACCEPT`: `FINISHED` |
| Something happened | Refused, `CANT_ACCEPT`: `NOT_ASKED_FOR` | Refused, `CANT_ACCEPT`: `NOT_ASKED_FOR` |

Each refusal adds nothing to the record, and the work still ends with the already-live lines. So
through the path, a client can't put an answer in such a round. A record that holds one anyway
(written directly) still ends with the already-live text, for `NotAccepted` and for `Accepted`
(`test_next_move.py`).

## Choice 6: prose checked

Each stays true after this piece; none changed.

- `src/sds/modules/github/same_change.py` line 19: "a rebuild with nothing left to change isn't this
  comparison's case". It still isn't: the end is judged in `next_move`, and the comparison is never
  asked for such a round.
- `src/sds/verify/__init__.py`: "nothing was needed when Make made nothing". Unchanged behavior.
- `src/sds/release/stage.py` docstring: "Release reached with nothing made ... refused by name". Still
  true: Release is still reached with nothing made in round 1 and in a round after a failed Verify
  for work something happened to start, and refuses it (pinned in `test_unchanged.py`). In a rebuilt
  round with nothing left, Release isn't reached.
- `src/sds/orchestrator/conveyor.py`: not changed, as HQ read; `_go_on` takes the forward `MoveTo`
  with `because` for both doors.

## Tests and checks

Tests were written before the code. The conveyor and `next_move` tests for the end failed on
`b1ded97`'s code (7 unit and 6 conveyor failures), and the unchanged tests passed before and after.

- `tests/orchestrator/nothing_left/` (new):
  - `test_rule_6.py`: Release and Watch and report each say the change was already live and name
    the round, for both doors, in round 2 and in round 3; every stage of round 2 has one line.
  - `test_rule_10.py`: rounds 1 and 2 hold their door's acceptance (`Accepted`, then
    `AcceptedAsTheSameChange`; or `AcceptedByCheck` twice); the ending round holds none of
    `Accepted`, `AcceptedByCheck`, or `AcceptedAsTheSameChange`.
  - `test_rule_21.py`: no step raises an alert; round 2 never waits.
  - `test_the_conveyor.py`: the work finishes in that round with no round after it; Release and
    Watch and report don't run in it.
  - `test_unchanged.py`: nothing made in round 1, and in round 2 after a failed Verify (not rebuilt):
    work someone asked for waits for the client; work something happened to start goes to Release
    with `AcceptedByCheck`, and the real Release refuses it as `NOTHING_MADE`.
  - `test_the_clients_answer.py`: choice 4, in the preceding section.
- `tests/orchestrator/test_next_move.py`: the end for each door; the end names round 3; `made` None
  in a rebuilt round doesn't end (asked-for work is refused as `REBUILT_CHANGE_UNSAID`, other work
  goes to Release accepted by check); nothing made in a round that isn't rebuilt goes on as before;
  Verify done after Make needed nothing in a rebuilt round doesn't end; a `NotAccepted` or an
  `Accepted` in such a round still ends with the already-live text; an unread door is refused by
  name.

### Mutations (each caught)

Run against a saved copy of `next_move.py` in a new `/tmp` directory, restored after each.

| Mutation | Failing tests |
|---|---|
| The new check placed after `_sds_check_accepts` | 9, for example `test_a_rebuilt_round_with_nothing_left_to_change_ends_the_work[SOMETHING_HAPPENED]` and the conveyor tests for work something happened to start |
| The `rebuilt_rounds` condition dropped | 8, for example `test_nothing_made_in_a_round_that_is_not_rebuilt_goes_on_as_before` and every test in `test_unchanged.py` |
| The `made` condition dropped | 1: `test_a_rebuilt_round_with_no_make_line_does_not_end_as_before` |
| The outcome condition dropped (added on my own) | 1: `test_verify_done_after_make_needed_nothing_in_a_rebuilt_round_does_not_end` |

The `made` and outcome mutations are each caught by one unit test only. On the conveyor, Make always
has a line, and Verify's line after Make's "nothing was needed" is scripted, so the conveyor can't
reach those two cases more directly.

### `make check`

Locally, on the final tree with this report, against `sds_test_hq_w_495`: `all checks: passed`.
`lint`, `format`, `types`, `areas`, `words`, `secrets`, `secret files`, and `pins` passed;
`recorded failures: 0 failed`. Tests: 9,652 collected, 9,652 passed (9,607 at `b1ded97`, so 45
added: 36 in `nothing_left/` and 9 in `test_next_move.py`).

In CI, on PR #132 at `65c6db7`: `all checks: passed`, `recorded failures: 0 failed`, and tests
9,652 collected, 9,652 passed. The tests check took about 6 minutes 25 seconds (05:32:25 to 05:38:50
UTC, after `types`); the whole `make check` step took 6 minutes 42 seconds.

### Reviews

- `code-standards risk`: `normal`, so `vendor-review` wasn't run.
- `/code-review` (medium) gave three nits:
  1. The end is judged before the client's answer, so an answer on the record is not used. Not
     changed: that's HQ's choice 4, and the answer can't reach the record through the path (see the
     choice 4 table).
  2. The predicate also raised for an unread door. Fixed: `_nothing_left_to_change` is a plain
     predicate, and the door is named in `_after_verify` where the end is taken.
  3. The tests re-type the end's words. Kept on purpose (small choice 2).

## Files changed

- `src/sds/orchestrator/next_move.py`
- `src/sds/orchestrator/accepting.py` (module docstring only)
- `tests/orchestrator/test_next_move.py`
- `tests/orchestrator/nothing_left/` (new): `conftest.py`, `test_rule_6.py`, `test_rule_10.py`,
  `test_rule_21.py`, `test_the_conveyor.py`, `test_unchanged.py`, `test_the_clients_answer.py`
- `docs/superpowers/reports/p2-s4-nothing-left-to-change-report.md` (this report)

## Self-review

- The change is one branch in `_after_verify` and one predicate; no other module changed.
- The end comes after `case_sds_cant_judge`, so Verify's "nothing was needed" after Make's done line
  is still refused by name, and "no `Made`" isn't derived a second way.
- `made` of None in a rebuilt round behaves as before, pinned for both doors.
- No test outside the ones I own changed an assertion; the existing `REBUILT_CHANGE_UNSAID` tests all
  pass unchanged.

## Concerns

- **The unread-door guard** (small choice 1) is a refusal HQ's three conditions didn't list. Without
  it, an unread door would end the work silently, so I took it as part of "refused by name". If HQ
  meant the end to take no door at all, the guard is three lines to drop.
- **The `made` and outcome conditions are guarded by unit tests only** (see the mutations section).
- No standard was needed that the handoff didn't cover.

## Rules followed

- **5 (the flow runs one way):** the end moves forward to Watch and report and finishes; nothing goes
  back to Decide or to another round (`test_the_conveyor.py`).
- **6 (every stage is accounted for):** Make and Verify have their "nothing was needed" lines; Release
  and Watch and report each get one, saying why (`test_rule_6.py`).
- **9 (a change that breaks the app never rolled out):** nothing is released in the ending round, so
  nothing new can break; no rollback path is touched.
- **10 (two acceptances):** the ending round adds no acceptance of either door's kind, and the rounds
  before keep their own (`test_rule_10.py`). The client isn't asked, since nothing in the round is a
  result to accept.
- **11 (the record names who acted):** the ending lines are the instance's, written by the conveyor's
  existing `_account_for`.
- **16 (SDS checks a step done by hand):** not applicable; no step is done by hand here.
- **18 (no instance holds the full hosting credential):** not applicable; no credential is touched.
- **21 (work never waits silently):** the ending round never waits and raises no alert, because it
  ends at once (`test_rule_21.py`). Every step is safe to run again, since the lines come before the
  move and repeats aren't added (existing `_account_for`).
- **23 (a secret never appears in the record):** the end's words are fixed text and a round number;
  the test token is built at run time.
- **27 (Release puts live the exact candidate Verify checked):** Release isn't reached in the ending
  round; where it is reached with nothing made, it still refuses (`test_unchanged.py`).
- **28 (SDS only adds to the record):** the end adds lines; it edits and removes nothing.
- **30 (outside input is checked):** no outside input is read; the client's answer goes through the
  unchanged add-an-acceptance path, which refuses it.
- **34 (Make can't change what Verify checks):** not applicable; Make isn't changed.
- **35 (the Warden's stop outranks everything):** the conveyor asks the stop before every step, as
  before; nothing here bypasses it.
- **36 (a rolled-back change is held):** not applicable; nothing is rolled back.

## Build qualities

1. **One home:** the end's words are `ALREADY_LIVE` in `next_move.py`; the three conditions live in
   `_nothing_left_to_change`.
2. **Couldn't check is never fine:** an unread door is refused by name, never ended silently.
3. **One part, one job:** one small predicate and one branch.
4. **A stated contract:** the move uses the existing `MoveTo` contract that the conveyor already
   takes; no new field.
5. **Tests prove behavior and run:** 6 new test files plus unit tests, and four mutations each
   caught.
6. **Nothing dead stays:** nothing added is unused; the `accepting.py` sentence that said the end
   wasn't built is gone.
7. **A document says what the code does:** both module docstrings describe the end; the three prose
   files in choice 6 were checked.
8. **A standard checked by a machine:** not applicable; no new standard.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** no exception is caught; the unread door
  raises `UnstatedCaseError` by name.
- **Code Brain 5 (never log secrets):** nothing is logged; the end's text holds no commit, path, or
  reply text.
- **Code Brain 3 (structured JSON logs):** not applicable; no logging added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff, the format check, and
  Pyright pass; tests were written first and run in `make check`.
