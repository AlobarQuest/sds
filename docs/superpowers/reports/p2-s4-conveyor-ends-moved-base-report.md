Outcome: done

# Report: the conveyor ends a dependency update whose base moved (D-124; piece 4b-2b-3)

Worker W-438. Branch `hq/p2-s4-conveyor-ends-moved-base`, from `origin/main` at `b948cf3`, with
`origin/main` merged (no new commits had landed).

## What I built

- **The fact** (`src/sds/orchestrator/kind_of_work.py`): `WhyTheWorkEnds`, an enum whose only member
  is `"the proposal is out of date"`, and `WHY_THE_WORK_ENDS = KindFact("why the work ends",
  Stage.VERIFY, WhyTheWorkEnds, frozenset({Outcome.FAILED}))`, added to `KIND_FACTS`. The stage
  contract's `_facts_problems` checks it through `kind_fact_problems` with no change there.
  `KindFact.values` is typed `FactValues`, and `said`/`read` take and give `FactValue`.
  `KindFact.problems` now names the outcomes in `only_when`, in `Outcome`'s definition order:
  "is said only when Verify failed", "is said only when Decide is done". The module docstring says
  there are three facts.
- **Verify says it** (`src/sds/verify/stage.py`): `_judged`'s failed `Returned` carries the fact
  when a result's `check` is `dependency_move.BASE_HOLDS_OLD` and its answer is `Answer.FAILED`,
  whatever the other results answered. The line text is unchanged.
- **The conveyor ends the work** (`src/sds/orchestrator/next_move.py`): in `_after_a_failure`,
  Verify with `place.line` holding the fact (read by `WHY_THE_WORK_ENDS.read`) gives
  `MoveTo(LAST, place.round, accounts_for=AFTER_VERIFY)`, where `AFTER_VERIFY` is
  `(Stage.RELEASE, Stage.WATCH_AND_REPORT)`, worked out from `ORDER` as `AFTER_DECIDE` is. No budget
  read, no `Stop`, no new round. `place.line` of `None`, or a fact said twice or with an unknown
  value, takes today's path.
- **Docstrings**: `next_move.py`'s module docstring and `_after_a_failure`'s; `verify/stage.py`'s;
  the "Gives out" sections of `src/sds/verify/__init__.py` and `src/sds/orchestrator/__init__.py`.
  `dependency_move.py`'s docstring says nothing about what follows a failed base check, so I left it.

## Tests and checks run

Tests were written and committed first (`f349547`, `789442f`), and failed before the code:
the three rule cases failed with `StageRaisedError`, and the other files failed to import the fact.

- `tests/orchestrator/verify/test_why_the_work_ends.py` (new, 14 tests): the fact's name and value
  are the model's words, it's in `KIND_FACTS`, Verify may say it on `failed`, `contract_problems`
  refuses it on `done` and on nothing needed, from each other stage, said twice, and with an unknown
  value; `DOOR`'s and `APPROVED_BY`'s problem text still names their own outcomes.
- `tests/orchestrator/test_next_move.py` (4 functions, 5 tests, added): the fact gives the `MoveTo` with budget left and
  with the budget used up; a Verify failure without it goes round again or stops as before; a fact
  said twice is today's path; a Make failure is unchanged whatever its line holds.
- `tests/orchestrator/verify/test_a_dependency_update.py`: Verify's stage says the fact on a moved
  base (another version, not locked, the commit couldn't check, the commit failing too), and says
  none for a commit failing with the base as approved, a base that couldn't check with the commit
  failing, only the files check failing, and a version with no dependency. The pinned test is
  renamed `test_a_base_that_moved_ends_the_work_in_round_1`, with a docstring citing D-124: round 1
  ends with Verify `failed` holding the fact, Release and Watch and report `nothing was needed`, no
  Make in round 2, no move to Release, no `Stopped`, no `AcceptedByCheck`, and no step with an alert.
- Rule cases: `tests/orchestrator/verify/test_rule_5.py` (new file in an existing folder), and one
  case each added to `tests/orchestrator/verify/test_rule_6.py` and `test_rule_21.py`.
- `tests/orchestrator/verify/test_rule_27.py`: `update_to_round_2` fails round 1 with the commit at
  `1.5.0` and sets it back to `NEW` before round 2. Its docstring says so. The tests that call it are
  unchanged and pass.

`make check`, locally with `SDS_TEST_DATABASE` naming my own `sds_test_hq_w_438`, on the final
commit: `all checks: passed`, `tests: passed (6302 tests collected, 6302 passed ...)` (6,272 at
`b948cf3`), `recorded failures: 0 failed`, `areas: passed (434 files of code)`,
`words: passed (442 files)`.

CI on PR #76 (run `47485932117`, `make check` passed in 7m25s), from its log:
`tests: passed (6302 tests collected, 6302 passed ...)`, `recorded failures: 0 failed`,
`areas: passed (434 files of code)`, `words: passed (442 files)`, `all checks: passed`. That run is
on the commit before this report's CI lines were added; the change after it is to this report only.

`code-standards risk --repo .`: `normal`, so no vendor review was needed. `/code-review` (medium)
found no correctness bug and three nits. I applied two: a `FactValues` type alias so the enums are
listed once beside `FactValue`, and a test renamed to say what it proves. The third asked whether a
moved base must end the work when other checks also failed; the handoff says yes ("whatever the
other checks answered"), so no change.

## Files changed

- `src/sds/orchestrator/kind_of_work.py`, `src/sds/orchestrator/next_move.py`,
  `src/sds/verify/stage.py`
- Docstrings only: `src/sds/orchestrator/__init__.py`, `src/sds/verify/__init__.py`
- Tests: `tests/orchestrator/test_next_move.py`,
  `tests/orchestrator/verify/test_a_dependency_update.py`, `tests/orchestrator/verify/test_rule_6.py`,
  `tests/orchestrator/verify/test_rule_21.py`, `tests/orchestrator/verify/test_rule_27.py`
  (`update_to_round_2` and its import of `NEW` in place of `OLD`), and new
  `tests/orchestrator/verify/test_rule_5.py`, `tests/orchestrator/verify/test_why_the_work_ends.py`
- This report.

## Self-review

- The fact is read only through `KindFact.read`; no text is matched. The base check's name is
  `dependency_move.BASE_HOLDS_OLD`, never a copy.
- The end path adds lines through the conveyor's existing `_account_for`, so retries add only
  repeats (rule 21's test checks that a step again adds nothing).
- The `_after_a_failure` change sits before the budget read, so a used-up budget can't turn the end
  into a `Stop`.

### Small choices I made

- The problem text's words for each outcome: `done` → "is done", nothing needed → "needed nothing",
  `failed` → "failed", joined as "A, B, or C". `DOOR`'s three-outcome message reads "door is said
  only when Intake is done, needed nothing, or failed". It can't be reached through
  `contract_problems` (facts with a call are refused first), but `KindFact.problems` can give it.
- The enum is `WhyTheWorkEnds` and its member `THE_PROPOSAL_IS_OUT_OF_DATE`; the fact is
  `WHY_THE_WORK_ENDS`. `AFTER_VERIFY` is worked out from `ORDER`, beside `AFTER_DECIDE`.
- The rule 5 case is a new file under `tests/orchestrator/verify/`, since it needs the `updating`
  fixture there; the rule 6 and rule 21 cases went into the existing files in that folder.
- The `MoveTo`'s round is `place.round`, so the nothing-needed lines are in the round Verify failed.

## Concerns

- The `_account_for` lines say "nothing was needed, because Verify failed", which is true but
  doesn't say the work ended. The handoff keeps that text on purpose; the client sees the reason in
  Verify's fact.
- `tests/orchestrator/verify/test_rule_27.py`: besides `update_to_round_2`'s body and docstring, I
  changed the module's import list, importing `NEW` in place of `OLD`. The helper's new body sets
  the commit back to `NEW`, and `OLD` had no other use there, so Ruff refuses the unused import. This
  is outside "body and docstring only", and no test's assertion changed.
- The record stores a line's facts as generic name and value pairs (`src/sds/record/bodies.py`), so
  the new fact needs no migration. `origin/main` was fetched again before the final push and hadn't
  moved from `b948cf3`.
- No disagreement found between the handoff's rules and this repository's `CLAUDE.md` or code.

## Rules followed

- **1, 2, 7, 31 (Decide):** unchanged. The end needs no decision: it changes nothing, and Decide's
  approval facts are untouched.
- **8 (house rules):** not touched.
- **4 (one front door):** not touched.
- **5 (the flow runs one way):** the end moves forward to the last stage, never back to Make or
  Decide. `test_rule_5_a_base_that_moved_ends_by_moving_forward_to_the_last_stage`; the existing
  rule 5 table tests still pass (their places have no line, so today's path).
- **6 (every stage is accounted for):** Release and Watch and report each get a "nothing was
  needed" line, and Verify's failed line says why.
  `test_rule_6_a_base_that_moved_leaves_every_stage_with_a_line`.
- **21 (work never waits silently):** the ended work is finished, never past a limit, and a step
  again adds nothing. `test_rule_21_work_a_base_that_moved_ended_is_finished_and_not_waiting`.
- **25 (a module acts only on what its work names):** no call changes. Ending the work makes no
  module call; the rule 25 tests at Verify still pass.
- **30 (outside input is checked):** the lock file's versions are still compared exactly with the
  approved ones by `dependency_move`. The fact is SDS's own fixed words, and the contract refuses any
  other value.
- **9, 10:** nothing is accepted: the end adds no `AcceptedByCheck` (asserted end to end).
- **16:** unchanged; only the module's own reply is read.
- **27:** the end never reaches Release. `update_to_round_2` still reaches round 2, and the rule 27
  tests keep their assertions.
- **34:** the fact follows from the approved version's dependency and the base check, never from
  anything Make produces.
- **36:** no rollback is involved.
- **11:** the lines the end adds are by the instance, as the conveyor's other lines are; no new
  entry kind.
- **28:** the end only adds lines.
- **18:** no hosting credential is touched.
- **23:** Verify's line text is unchanged and the fact holds only fixed words: no name, version,
  or reason. `test_a_base_that_moved_gives_a_failed_line_that_says_the_proposal_is_out_of_date`
  asserts `line.facts == (WHY_THE_WORK_ENDS.said(...),)`, the fact alone, and that its value isn't in
  the line text. The existing rule 23 tests read line text and asks, and still pass.
- **24:** not touched.
- **35:** the stop switch is read before `_go_on`, as before, so the Warden's stop still holds the
  work before the end runs.

## Build qualities

1. **One home:** the fact's name and value live only in `kind_of_work.py`; the base check's name
   only in `dependency_move.py`; the later stages are worked out from `ORDER`.
2. **Couldn't check isn't fine:** a base check that couldn't check says no fact, and the round
   fails or raises as before.
3. **One part, one job:** `_why_the_work_ends` in Verify, `_out_of_date` in `next_move`, each a few
   lines.
4. **Stated contract, checked:** the fact goes through the stage contract's `_facts_problems`, and
   tests cover each refusal.
5. **Tests prove behavior and run:** 30 more tests, all collected and passing in `make check`.
6. **Nothing dead stays:** the pinned "until 4b-2b-3" test is replaced, not kept.
7. **Documents say what the code does:** the module and area docstrings are updated.
8. **Checked by a machine:** the contract refuses a misuse of the fact; `make check` runs the tests.

## Standards followed

- **Code Brain 4 (BLOCK), no swallowed exceptions:** no `try`/`except` added.
- **Code Brain 5 (BLOCK), no secrets in logs:** nothing is logged; the fact and lines hold fixed
  words only.
- **Code Brain 3 (BLOCK), structured logs:** not applicable; no logging added.
- **Code Brain 6 (WARN), no bare `print()`:** none added.
- **Code Brain 7 (WARN), log exceptions with context:** not applicable; no logging added.
- **Error handling (road `error-logging`):** the conveyor's refusal of an unstated case is
  unchanged; every other failure keeps today's path.
- **The estate's code standards:** small functions, no suppression comments, `/code-review` run,
  and `code-standards risk` gave `normal`.
