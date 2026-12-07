Outcome: done

# Report: Release gives the branch moved out (step 4, Release; piece 2b)

Worker W-477. Branch `hq/p2-s4-release-gives-branch-moved`, base `fe8d012`. `origin/main` was
still `fe8d012` at the merge, so the merge brought nothing.

## What I built

- `src/sds/release/stage.py`: in `_after_the_write`, `Why.BRANCH_MOVED` returns
  `Returned(Outcome.FAILED, MOVED_LINE, facts=(WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED),))`.
  It has no call, no names, and no `stuck_on`. `MOVED_LINE` is a new `Final` with fixed text:
  "the default branch moved after Verify, so the work goes round again at Make". The fact comes
  from `sds.orchestrator.kind_of_work`, its one home.
- I removed the `BRANCH_MOVED` constant and its `NotBuiltError` use. `NotBuiltError` stays for
  `AFTER_THE_MERGE`.
- Every other answer behaves as at `fe8d012` (choice 3). The order of the checks in
  `_after_the_write` didn't change.
- A branch-moved refusal on an asked-again try gives the same failed line and is never asked again
  (choice 4). `tried.asked_again` asks again only for couldn't check, so no code change was needed
  for this.
- I updated the docstrings of `stage.py` (module and `_after_the_write`) and
  `src/sds/release/__init__.py` to say what the code does (choice 7). In both,
  "No answer here ends the stage" became "No answer here gives Release a done line", because a
  branch move now writes Release's line for the round.

## Tests and checks

- Tests written first. `uv run pytest tests/release` failed on the missing `MOVED_LINE` before the
  code change, and passes after it (238 passed).
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_477 make check` gave
  `all checks: passed` with **9,047 tests collected, 9,047 passed** (base 9,041). The count changed
  as follows: `RAISES` lost the branch-moved case in two parametrized tests (−2), the named rule 23
  test was added (+1), and `tests/release/branch_moved/` has 7 new tests (+7).
- The PR's CI (`make check`, run 47760001732) passed: `all checks: passed`, 9,047 tests collected.
- No timing-only failure of `test_a_long_line_is_read_in_a_few_seconds` occurred, and no recorded
  failure appeared (`recorded failures: 0 failed`).
- `code-standards risk --repo .` returned `normal`, so I didn't run `vendor-review`.
- `/code-review` (medium) found no correctness bugs and returned three nits. I fixed two of them:
  the conveyor test's docstring now says the flow's Make is scripted, and the rule 21 retry test
  checks that there's no Release line in any later round and no `Stuck` entry. I kept the third
  nit's line text; see the self-review.

### Mutations

I made each mutation in `stage.py`, ran `tests/release`, and restored the file from a `/tmp` copy.
`git status` was clean afterward.

| Mutation | Tests that caught it |
|---|---|
| Choice 1: the line without the fact (`Returned(Outcome.FAILED, MOVED_LINE)`) | `test_the_write_reply.py::test_a_moved_default_branch_gives_a_failed_line_with_the_fact_alone`, `asking_again/test_asking_again.py::test_a_refusal_is_never_asked_again`, `branch_moved/test_the_conveyor.py::test_the_refusal_writes_one_failed_line_with_the_fact`, and the later-try conveyor test (the conveyor refused the step as "Release failed") |
| Choice 1: the reply's reason in the line (`f"{MOVED_LINE}: {answer.reason}"`) | `test_rule_23.py::test_rule_23_the_branch_moved_line_and_fact_hold_none_of_the_writes_reason`, `test_the_write_reply.py::test_a_moved_default_branch_gives_a_failed_line_with_the_fact_alone`, `branch_moved/test_the_conveyor.py::test_the_refusal_writes_one_failed_line_with_the_fact` |
| Choice 4: ask a branch-moved refusal again (`asked_again(... or answer.why is Why.BRANCH_MOVED)`) | `asking_again/test_asking_again.py::test_a_refusal_is_never_asked_again`, `test_the_write_reply.py::test_a_moved_default_branch_gives_a_failed_line_with_the_fact_alone`, `branch_moved/test_the_conveyor.py::test_the_refusal_writes_one_failed_line_with_the_fact` |

## Files changed

- `src/sds/release/stage.py`
- `src/sds/release/__init__.py` (docstring only)
- `tests/release/test_the_write_reply.py`: the named test, now
  `test_a_moved_default_branch_gives_a_failed_line_with_the_fact_alone`. I dropped the
  `BRANCH_MOVED` import, and reworded the module docstring's first sentence to match.
- `tests/release/test_rule_23.py`: removed the `"refused: BRANCH_MOVED"` case from `RAISES`, and
  added `test_rule_23_the_branch_moved_line_and_fact_hold_none_of_the_writes_reason`.
- `tests/release/asking_again/test_asking_again.py`: `test_a_refusal_is_never_asked_again` now
  checks for `Outcome.FAILED`, the fact, and no call after one try.
- New `tests/release/branch_moved/test_the_conveyor.py`, with four tests:
  - one failed line in round 1, with the fact, by the instance, with no alert and no `Stuck`;
  - the move to Make in round 2, with `rebuilt_rounds == (2,)`, no alert, and one call;
  - a refusal on a later try, with the same line, no further try, and a move to Make round 2;
  - rule 23: no kept entry holds `MARKER`.
- New `tests/release/branch_moved/test_the_contract.py`: `contract_problems` is empty for the real
  stage's `Returned` (choice 5).
- New `tests/release/branch_moved/test_rule_21.py`: the same `Given` gives an equal `Returned`.
  After the line is written, the steps are moved and then ran (scripted Make, round 2). There's one
  Release line, only in round 1, no `Stuck`, and one call placed.
- This report.

## Self-review and small choices

- **The line's name and text.** I named the constant `MOVED_LINE`, next to `STUCK_LINE`. Its text
  follows the model's words ("goes round again", "Make"). `/code-review` suggested trimming it to
  the event alone, since routing lives in `next_move`. I kept it: the model states that the work
  goes round again at Make, and `stage.py`'s other lines also say what follows.
- **The rule 23 test's second reason.** `put_call.read_reply` never passes the writer's `reason`
  (`MARKER`) through: a refusal is read back with `reason=why.value`. So a `MARKER`-only assertion
  can't fail. I added `Why.BRANCH_MOVED.value` (the reason the reply is read with) to the strings
  the line and the fact must not hold. That's the assertion that makes the rule 23 test catch
  mutation 2. Rule 23's handoff wording names `MARKER`, which is still asserted.
- **Where the later-try test lives.** I put the later-try refusal test (choice 4, after a couldn't
  check) in `tests/release/branch_moved/test_the_conveyor.py`, not in `test_asking_again.py`,
  because the handoff limits that file to the named test.
- **How far the conveyor runs.** The conveyor tests run up to the move to Make in round 2. The rule
  21 test takes one more step, which runs the flow's scripted Make. Make's real rebuild isn't
  joined (D-99), so no test asserts what Make does.
- **The alarm.** No test calls `instance/alarm.py`. The tests show that neither the step that
  writes the line (`RAN`) nor the move (`MOVED`) has `step.alert` set.

## Concerns

- The docstring of `tests/orchestrator/branch_moved/conftest.py` (from piece 2a) still says
  "Release's stage doesn't say it yet, so its lines are built by hand here". After this piece,
  that's no longer true. The file is outside my scope, so I left it; HQ may want a follow-up
  (build quality 7).
- The `Make` station in the conveyor fixture is scripted, so the round-2 run isn't the real rebuild
  (D-99, left out on purpose).
- No concern came up that the handoff's standards don't cover.

## Rules followed

- **5 (the flow runs one way):** the failed line sends the work forward to Make in round + 1, never
  back to Decide. The conveyor test asserts the next visit is `(Stage.MAKE, 2)`.
- **6 (every stage is accounted for):** Release writes its own line for round 1, which is failed and
  carries the fact. No stage is skipped. 2a's move accounts for nothing, and the line is Release's
  own record.
- **21 (work never waits silently; a retry is safe):** running Release again on the same record
  gives an equal `Returned`. The step after the line is the move, so no second line is written and
  the write isn't asked again (`test_rule_21.py`). The work doesn't wait: it moves to Make.
- **25 (a module acts only on what its work names):** no new call is made. The write's call is
  unchanged (`may_act_on=(member,)`, `may_delete=()`).
- **30 (what arrives from outside is checked):** the reply is still read strictly by `_read` before
  `_after_the_write` sees it. Only a reply the module itself gave, about this candidate and base,
  reaches the branch-moved case.
- **9 (a change that breaks the app never rolled out):** nothing is merged on this answer, so
  nothing rolls out.
- **10 (two acceptances):** unchanged. `_check_accepted` runs before the write. 2a owns the
  rebuilt round's acceptance.
- **16 (SDS checks a step done by hand):** unchanged. A reply a person gave raises
  `NotByTheModuleError` before the branch-moved case.
- **27 (Release puts live the candidate Verify checked):** unchanged. The write asks to move the
  branch only from the base Verify saw, and a refusal puts nothing live.
- **34 (Make can't change what Verify checks):** doesn't apply. Make isn't touched.
- **36 (a rolled-back change is held):** doesn't apply. Nothing is rolled back.
- **11 (the record names who acted):** the line is the instance's, which the conveyor test
  asserts (`line.by == flow.instance`).
- **28 (SDS only adds to the record):** the conveyor adds one line. Nothing is edited or removed.
- **18 (no instance holds the full hosting credential):** doesn't apply. No credential is touched.
- **23 (a secret never appears in a log or the record):** the line is fixed text and the fact is a
  fixed value. Neither holds the reply's data, its reason, or GitHub's words. The two rule 23 tests
  (stage and record) check this.
- **35 (the Warden's stop outranks everything):** unchanged. This piece doesn't touch the stop or
  how the conveyor reads it.

## Build qualities

1. **One home:** the fact comes from `WHY_RELEASE_FAILED.said(...)` in `kind_of_work`, with no copy.
   The line is one `Final`.
2. **Couldn't check isn't fine:** the last try's couldn't check still raises `CouldntCheckError`.
   A branch move is a failed answer, not a pass.
3. **One part, one job:** `_after_the_write` gained two lines in place of one.
4. **A stated contract, checked:** `test_the_contract.py` runs `contract_problems` on the real
   stage's `Returned`, and the result is empty.
5. **Tests prove behavior and run:** 9,047 collected, all passed. Three mutations are each caught by
   named tests.
6. **Nothing dead stays:** `BRANCH_MOVED` and its `NotBuiltError` use are gone. `NotBuiltError`
   still serves `AFTER_THE_MERGE`.
7. **Documents say what the code does:** the docstrings of `release/__init__.py` and `stage.py` are
   updated. One stale docstring outside my scope is listed under concerns.
8. **A standard that matters is checked by a machine:** `make check` ran lint, format, types, tests,
   areas, words, secrets, secret files, and pins. All passed.

## Standards followed

- **Code Brain 4 (BLOCK), never swallow an exception:** every other answer still raises by name.
  The branch-moved answer returns a stated outcome. Nothing is caught and dropped.
- **Code Brain 5 (BLOCK), never log or echo secrets:** no GitHub words or reply data reach the line
  or the fact. The rule 23 tests check both the stage and the record.
- **Code Brain 3 (BLOCK), structured JSON logs:** doesn't apply. No log line was added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format passed,
  `make check` passed, and the tests were written before the code and checked by mutation.
