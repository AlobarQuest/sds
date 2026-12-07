Outcome: done

# Report: the branch moved goes round again, the orchestrator's side (step 4, Release; piece 2a)

Worker W-476. Branch `hq/p2-s4-release-branch-moved-round`, base `0716c5e`. Handoff
`~/Projects/sds-hq/state/handoffs/p2-s4-release-branch-moved-round.md`, with its two scope
amendments (2026-12-06 ~23:15 UTC and ~04:50 UTC), which answered my two questions
(`p2-s4-release-branch-moved-round-question-answered.md`, committed beside this report).

## What I built

Each of HQ's six choices is built as written:

1. **The fixed fact** (`kind_of_work.py`). `WhyReleaseFailed` has one member,
   `THE_DEFAULT_BRANCH_MOVED = "the default branch moved"`. `WHY_RELEASE_FAILED = KindFact("why
   Release failed", Stage.RELEASE, WhyReleaseFailed, frozenset({Outcome.FAILED}))` is in `KIND_FACTS`
   and in the `FactValue` and `FactValues` aliases. It isn't a member of `WhyTheWorkEnds`. The
   module docstring says what the fact does. `stage_contract.py` is unchanged; tests show that its
   `kind_fact_problems` accepts the fact on a failed Release line and refuses it elsewhere.
2. **Where the work stands** (`place.py`). `Place.rebuilt_rounds: tuple[int, ...] = ()`, read in
   `where_it_stands` by `_rebuilt_rounds`: round r + 1 is rebuilt when a `Moved` entry exists in
   round r + 1 and Release's line in round r says the branch moved. One helper,
   `branch_moved(line)`, says whether a line is Release's, failed, and reads the fact as
   `THE_DEFAULT_BRANCH_MOVED`; `next_move` uses the same helper. A missing, unreadable, or twice-said
   fact counts as no rebuild. `Place`'s docstring says this.
3. **The move** (`next_move.py`). In `_after_a_failure`, a Release line for which `branch_moved` is
   true gives `MoveTo(Stage.MAKE, place.round + 1)`, with nothing accounted for and no question to
   the budget. Every other failed Release still raises `UnstatedCaseError("Release failed")`. The
   module docstring says this, and that the conveyor's model-call check at Make still applies.
4. **The round count** (`budget.py`). `refuses_a_round` compares
   `place.round - len(place.rebuilt_rounds)` with `attempts`; the message is unchanged. The
   `Budget` docstring says rebuilt rounds aren't counted.
5. **The rebuilt round's acceptance** (`accepting.py`). `CantAccept.A_REBUILT_ROUND`, with the text
   the handoff gives, is returned by `refusal_once_verified` after the ended checks and the
   `NOT_WAITING` check and before `NOT_THIS_ROUND`. `next_move` raises it through its existing
   `"Verify has its line, and ..."` message, and the add-an-acceptance path refuses the client's
   answer with it. The module docstring says the case is stated by the model and not built.
6. **Cancelling.** No code change; tests pin `CantCancel.RELEASE_STARTED` in a rebuilt round.

The scope amendments added two edits outside the first list:

- `src/sds/change_manager/page_text.py`: `"A_REBUILT_ROUND"` is in `CANT_ACCEPT_NOT_SHOWN`, and the
  docstring names the rebuilt round among what has no section (first amendment, option B).
- `tests/release/acceptance/conftest.py`: `CASES` has `CantAccept.A_REBUILT_ROUND: (_rebuilt, 2,
  Acceptance.ACCEPT)`. `_rebuilt` imports `release_fails_once_with_the_fact` from
  `tests/orchestrator/branch_moved/conftest.py`, so the stub has one home (second amendment,
  option A). The four test files that parametrize over `CASES` now judge the rebuilt round too.

## Tests and checks

| What ran | Result |
|---|---|
| `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_476 make check` on `80c4ff9` (after merging `origin/main`, a no-op: `main` is still `0716c5e`) | `all checks: passed`. Lint, format, and types passed (675 Python files); `tests: passed (9041 tests collected, 9041 passed ...)`; `recorded failures: 0 failed`; areas, words, secrets, secret files, and pins passed. |
| The same, rerun after this report is committed | Given in the PR description. |
| New tests first: `pytest tests/orchestrator/branch_moved tests/orchestrator/test_rule_5.py` before the code | Failed on import of `WHY_RELEASE_FAILED`, as expected. |
| The same after the code, with `tests/orchestrator/verify/test_why_the_work_ends.py` | 331 passed. |

The collected count went from 8,977 to 9,041 (64 more): the new tests in
`tests/orchestrator/branch_moved/`, the new rule 5 test, and one more parametrized case in each of
the four files that read the shared `CASES`. The timing-only test the handoff names didn't fail.

### Mutations

Each mutation was applied to the committed tree, run against `tests/orchestrator`, `tests/release`,
and `tests/change_manager`, and reverted with `git checkout`:

| Choice | Mutation | Caught by |
|---|---|---|
| 3 | The branch-move branch calls `_next_round(place, budget, ())`, so it asks the budget | `test_the_move.py::test_a_branch_move_goes_round_again_whatever_the_budget` (its `attempts=1` cases) and `test_the_count.py::test_one_attempt_a_branch_move_and_then_a_failed_verify_stops` |
| 4 | `refuses_a_round` compares `place.round` again | `test_the_count.py::test_two_attempts_two_branch_moves_and_one_failed_round_go_round_again` |
| 5 | The `A_REBUILT_ROUND` check is removed | Five tests in `test_acceptance.py` (refusal, order, `next_move`, conveyor, add-an-acceptance path) and `test_rule_5.py::test_rule_5_a_branch_move_goes_round_again_to_make_and_never_to_decide` |

The mutation runs had one error that also appears on the unmutated tree without a database:
`tests/orchestrator/cancel/test_with_the_login_checker.py::test_a_cancel_is_stored_in_the_postgresql_record`
needs `SDS_TEST_DATABASE`. It passes in `make check` with the variable set.

## Files changed

- `src/sds/orchestrator/kind_of_work.py`, `place.py`, `next_move.py`, `budget.py`, `accepting.py`
- `src/sds/change_manager/page_text.py` (first scope amendment)
- `tests/orchestrator/branch_moved/`: `conftest.py`, `test_the_move.py`, `test_the_count.py`,
  `test_where_it_stands.py`, `test_acceptance.py`, `test_the_conveyor.py`, `test_cancelling.py`,
  `test_the_contract.py` (all new)
- `tests/orchestrator/test_rule_5.py`: one new test
- `tests/orchestrator/verify/test_why_the_work_ends.py`: line 60's unpack names `DOOR` and
  `APPROVED_BY`, with the import widened to hold them; the assertions are unchanged
- `tests/release/acceptance/conftest.py`: one `CASES` entry and its setup (second scope amendment)
- `docs/superpowers/reports/`: this report and the answered questions

## Self-review

`code-standards risk --repo .` gave `normal`, so no vendor review ran. `/code-review` (medium, on
`main...HEAD`) gave four findings. None led to a code change; each is either HQ's choice or out of
scope:

1. *Important: repeated branch moves loop with no bound.* True: a rebuilt round is never counted, so
   a default branch that keeps moving keeps the work going round. The handoff leaves "any bound on
   repeated branch moves" out on purpose. In practice, asked-for work is refused at Verify in the
   first rebuilt round (choice 5), which is an alert. Only work something happened to start can go
   round again. See Concerns.
2. *Important: asked-for work in a rebuilt round can't be accepted.* By design (choice 5): the
   same-change comparison isn't built. The conveyor's step is `REFUSED`, which is an alert
   (`Step.alert`), so it isn't silent. A test checks this.
3. *Nit: `A_REBUILT_ROUND` comes before `NOT_THIS_ROUND` and before `case_sds_cant_judge`.* The
   handoff places it before `NOT_THIS_ROUND`. A test pins that order.
4. *Nit: `_rebuilt_rounds` accepts any `Moved` in round r + 1, not only one to Make.* Choice 2 says
   "round r + 1 exists among the `Moved` entries". The conveyor starts a round only by its move to
   Make, and the record takes moves only from the instance. The scan is linear in entries per round;
   rounds are few.

## Concerns

- **No bound on repeated branch moves.** Work something happened to start, accepted by SDS's check,
  can go round again as often as the default branch moves between Verify and Release, with no stop
  and no alert. The handoff leaves this out on purpose; it's worth a backlog item beside the alarm.
- **Asked-for work stops at Verify in a rebuilt round.** It's raised as a refused step, an alert,
  until the same-change comparison is built. The Change Manager page shows no acceptance section for
  it (first scope amendment).
- **Two questions.** My first reading of the handoff missed that `page_text.py` and the shared
  `CASES` in `tests/release/acceptance/conftest.py` each list every `CantAccept` member. Both were
  answered by scope amendments.
- **Release's stage.** Piece 2b has to make `release/stage.py` give the fact out; until then only a
  scripted Release reaches this code.
- The handoff's Standards cover every concern this change touches.

## Rules followed

- **5 (the flow runs one way).** A branch move goes to Make in the next round, never to Decide.
  `test_rule_5.py::test_rule_5_a_branch_move_goes_round_again_to_make_and_never_to_decide` runs it
  on the conveyor. The parametrized rule 5 tests are unchanged and pass: their places hold no line,
  so Release still raises.
- **6 (every stage is accounted for).** The rebuilt round starts at Make and runs every stage after
  it; Release's round 1 failed line is its record. `test_the_conveyor.py` checks that no "nothing
  was needed" line is written by the move.
- **21 (work never waits silently; a retry is safe).** A rebuilt round that can't be accepted is a
  `REFUSED` step with an alert, and a second step adds nothing
  (`test_on_the_conveyor_the_step_is_refused_with_an_alert_and_adds_nothing_again`).
- **25 (a module acts only on what its work names).** No module call changes; doesn't apply.
- **30 (outside input is checked).** The fact is read only through its `KindFact` contract; a
  missing, unreadable, or twice-said value is no branch move.
- **9 (a breaking change never rolled out).** Not affected: the rebuilt round goes through Verify
  again.
- **10 (two acceptances for asked-for work).** The client's round 1 acceptance isn't carried into a
  rebuilt round, and a rebuilt round's acceptance is refused by name until the comparison is built.
  Work something happened to start is accepted by SDS's check, as before (tested).
- **16 (SDS checks a step done by hand).** Doesn't apply.
- **27 (Release puts live the candidate Verify checked).** The rebuilt candidate is checked by
  Verify again before Release can run.
- **34 (Make can't change what Verify checks).** Doesn't apply; Make is unchanged.
- **36 (a rolled-back change is held).** Doesn't apply.
- **11 (the record names who acted).** Every entry is written by the instance, as before.
- **28 (SDS only adds to the record).** `rebuilt_rounds` is read from the record; nothing is edited.
- **37 (a model's work has a budget).** Rebuilt rounds aren't counted against `attempts`, and failed
  ones are counted once (`test_the_count.py`). The model-call check at Make still applies.
- **18 (no instance holds the hosting credential).** Doesn't apply.
- **23 (a secret goes from the store to its user).** The fact and the refusal hold only fixed text.
- **35 (the Warden's stop outranks everything).** Unchanged: the conveyor reads the stop before any
  move.

## Build qualities

1. **One home.** `branch_moved` is the one reading of the fact, used by `place.py` and
   `next_move.py`. The Release stub has one home, `tests/orchestrator/branch_moved/conftest.py`.
2. **Couldn't check isn't fine.** An unread fact is no branch move, so the failed Release stays a
   refused, unstated case.
3. **Small parts.** Each change is a few lines in the module that owns it.
4. **Stated contract.** The fact's contract is `KindFact`, checked by `contract_problems`
   (`test_the_contract.py`).
5. **Tests prove behavior.** Every test runs, and each mutation in the preceding table fails one.
6. **Nothing dead.** No unused code was added.
7. **Documents match code.** Docstrings updated in `kind_of_work.py`, `place.py`, `next_move.py`,
   `budget.py`, `accepting.py`, and `page_text.py`.
8. **Machine-checked standards.** No new standard.

## Standards followed

- **Code Brain 4 (BLOCK): never swallow an exception.** Every refusal is returned or raised by name:
  `A_REBUILT_ROUND`, and `UnstatedCaseError` for any other failed Release.
- **Code Brain 5 (BLOCK): no secrets or outside text in a fact or refusal.** The fact's value and the
  refusal's text are fixed strings.
- **Code Brain 3 (BLOCK): structured logs.** No log line added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`.** Ruff lint, format, and types pass in
  `make check`. Tests were written before the code.
