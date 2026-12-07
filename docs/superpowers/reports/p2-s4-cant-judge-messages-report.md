Outcome: done

# Report: one home for the messages of records SDS can't judge

Handoff: `p2-s4-cant-judge-messages` (step 4, Verify and Release; sds #109 follow-up 2; build quality 1).
Branch `hq/p2-s4-cant-judge-messages`, base `8cde54c`, worker W-483.

## What I built

- `src/sds/orchestrator/accepting.py`: two homes beside `HOLDS_A_CANDIDATE`:
  - `no_done_line_at_decide(stage)`: gives "`<stage>` was reached without a done line at Decide".
  - `A_CANDIDATE_AND_NOTHING_CHECKED`: "Make made a candidate and Verify checked nothing".
  - `case_sds_cant_judge` returns them. Its behavior and message text are unchanged; the f-string
    moved into the function verbatim.
- `tests/orchestrator/accepting/conftest.py`: `MESSAGES` reads both from `src/` (the first for
  `Stage.VERIFY`), as it reads `APPROVED_BY.unread`. Keys are unchanged.

The module docstring stays as it is: no sentence in it became wrong.

## Small choices I made

- Names: `no_done_line_at_decide` and `A_CANDIDATE_AND_NOTHING_CHECKED`. Each word is the model's:
  Decide, Make, and Verify are stage names; "done line" is rule 6's term; "candidate" is rules 27
  and 34's, and the glossary's own definition of "statement" uses it. "Candidate" and "done line"
  have no rows of their own in the glossary table, and both already appear in this module
  (`HOLDS_A_CANDIDATE`, the messages). Neither name holds a word from the "don't use" list, and the
  words check passes.
- Each home has a one-line explanation (a comment on the constant, a docstring on the function),
  matching the comments on `VERIFIED` and `HOLDS_A_CANDIDATE`.

## Tests and checks run

- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_483 uv run pytest -q tests/orchestrator`:
  1944 passed.
- `make check` (with the same database), after merging `origin/main` and committing this report:
  see "Final check" below.
- No test assertion changed. No new test: both mutations are caught by existing tests.

### Mutations

1. (a) `case_sds_cant_judge` returns `A_CANDIDATE_AND_NOTHING_CHECKED` where it returned
   `no_done_line_at_decide(place.stage)`: 13 failed, among them
   `tests/orchestrator/accepting/test_accepting.py::test_next_move_names_a_case_before_an_unread_door[no done line at Decide]`
   and the `tests/orchestrator/test_next_move.py::test_a_change_that_nothing_decided_is_refused_by_name`
   cases (for example `[Stage.VERIFY-Outcome.DONE-None]`).
2. (b) It returns `no_done_line_at_decide(place.stage)` for Verify's "nothing was needed" case: 3
   failed:
   `tests/orchestrator/accepting/test_accepting.py::test_next_move_names_a_case_before_an_unread_door[a candidate and nothing checked]`,
   `tests/orchestrator/test_next_move.py::test_a_candidate_that_verify_did_not_check_is_refused_by_name`,
   and `tests/orchestrator/test_rule_10.py::test_rule_10_other_work_whose_candidate_verify_did_not_check_is_refused`.

Each mutation was applied to the file, tested, and reverted from a copy in a new `/tmp` directory;
the final diff holds neither.

### Final check

`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_483 make check`, after merging `origin/main`
(already at `8cde54c`) with this report committed: exit 0, `tests: passed (9214 tests collected, 9214
passed: ...)` (base: 9,214; no test added), and `all checks: passed`. No timing-only failure
occurred, so no rerun was needed.

PR #121's CI, run 47811756636 on `28d54db`: success, `tests: passed (9214 tests collected, 9214
passed`, and `all checks: passed`. The commit after it changes only this report.

## Files changed

- `src/sds/orchestrator/accepting.py`
- `tests/orchestrator/accepting/conftest.py`
- `docs/superpowers/reports/p2-s4-cant-judge-messages-report.md` (this report)

## Self-review

- `/code-review` (low) on `main...HEAD`, run as a fork: it returned `(none)` and reported no finding.
- `code-standards risk --repo .`: `normal`, so no vendor review.
- The text `case_sds_cant_judge` returns is identical character for character: the f-string and the
  literal moved without edits, and the tests that match the fragments in `test_rule_10.py` and
  `test_next_move.py` pass unchanged.

## Concerns

- The full texts now appear only in `accepting.py` (the two homes and the module docstring's prose);
  `test_rule_10.py:364` and `test_next_move.py:104` match the fragment "Verify checked nothing", as the
  handoff left them.

Otherwise none. No rule and no standard disagreed, and no stop point was reached.

## Rules followed

- 5 (the flow runs one way): no flow changes; doesn't apply beyond that.
- 6 (every stage is accounted for): the "no done line at Decide" refusal that guards it is
  unchanged in behavior and text.
- 9 (a change that breaks the app never rolled out): doesn't apply; no rollout or rollback code.
- 10 (two acceptances): the couldn't-check cases at the acceptance wait keep their exact
  behavior; `test_rule_10.py` passes unchanged.
- 11 (the record names who acted): doesn't apply; no record entry changes.
- 16 (SDS checks a step done by hand): doesn't apply.
- 18 (no instance holds the full hosting credential): doesn't apply.
- 21 (work never waits silently): doesn't apply; no time limits change.
- 23 (a secret goes from the store to the thing that uses it): no secret is read or written.
- 27 (Release puts live the exact candidate): doesn't apply.
- 28 (SDS only adds to the record): no record writes.
- 30 (outside input is checked): no new input from outside SDS.
- 34 (Make can't change what Verify checks): doesn't apply.
- 35 (the Warden's stop outranks everything): doesn't apply.
- 36 (a rolled-back change is held): doesn't apply.

## Build qualities

1. Every fact has one home: the two messages now live once in `accepting.py`; the tests read them.
2. Couldn't check is never fine: `case_sds_cant_judge` still yields couldn't check for these cases.
3. One part, one job: each home is one constant or one one-line function.
4. Parts talk through a stated contract: `MESSAGES` reads the public names that `src/` exports.
5. Tests prove behavior and run: both mutations fail named tests.
6. Nothing dead stays: the two test literals are gone; nothing unused is added.
7. A document says what the code does: each home's comment states its case; the module docstring
   stays correct.
8. A standard checked by a machine: `make check` (words, areas, lint, types, tests) passes.

## Standards followed

- Code Brain 4 (never swallow an exception): no exception handling is added.
- Code Brain 5 (never log secrets): no logging is added.
- Code Brain 3 (structured JSON logs): no log line is added.
- `linting-formatting`, `ci-gate`, `testing-strategy`: Ruff and the type check pass in `make check`,
  CI runs the same `make check`, and existing behavior tests cover the change.
