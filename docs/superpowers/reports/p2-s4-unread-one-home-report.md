Outcome: done

# Report: one home for "a stage's fact couldn't be read" (sds #102 follow-up 4; step 4)

Branch `hq/p2-s4-unread-one-home`, from `origin/main` at `dccba83`. PR: AlobarQuest/sds#106 (not merged).

## What I built

- `KindFact.unread`, a read-only property in `src/sds/orchestrator/kind_of_work.py`, gives
  `f"{self.stage.value}'s {self.name} couldn't be read"`. So `DOOR.unread == "Intake's door couldn't be read"` and
  `APPROVED_BY.unread == "Decide's approved by couldn't be read"`.
- The eight sites in the handoff use it, each keeping its own type:
  - `src/sds/orchestrator/accepting.py`: `CouldntRead(DOOR.unread)` and the plain string `APPROVED_BY.unread`.
  - `src/sds/orchestrator/cancelling.py`: `CouldntRead(APPROVED_BY.unread)` and `CouldntRead(DOOR.unread)`.
  - `src/sds/orchestrator/next_move.py`: `UnstatedCaseError(DOOR.unread)`.
  - `src/sds/decide/answering.py`: `CouldntRead(DOOR.unread)`.
  - `src/sds/decide/stage.py`: `CouldntCheckError(given.work, DOOR.unread)`. "where the work stands couldn't be read"
    is unchanged (choice 4).
  - `src/sds/release/stage.py`: `DOOR_UNREAD` removed with no alias; `NotAcceptedError(given.work, DOOR.unread)`.
- `tests/release/test_rule_10.py`: the import of `DOOR_UNREAD` became `DOOR` (beside `Door`), and its one use became
  `DOOR.unread` (choice 3). The asserted text is unchanged.
- No other site in `src/` builds either text by hand: `grep -rn "couldn't be read" src/` after the change shows only the
  property and unrelated texts (records, credentials, members, "where the work stands").

## Tests and checks

- Test first: `tests/orchestrator/test_kind_fact_unread.py` (5 tests: one per `KIND_FACTS` member, and the two literal
  texts) failed red before the property existed (5 failed), then passed.
- `make check` locally, with `SDS_TEST_DATABASE` on my own `sds_test_hq_w_468`: lint, format, and types passed;
  `tests: passed (8670 tests collected, 8670 passed)`; `recorded failures: 0 failed`; `areas`, `words`, `secrets`, and
  `secret files` passed; `all checks: passed`.
- Collected-test count: 8,665 before, 8,670 after. Per changed test file:
  - `tests/orchestrator/test_kind_fact_unread.py`: 0 before (new), 5 after.
  - `tests/release/test_rule_10.py`: 13 before, 13 after.
- CI: see the "CI" section at the end.
- Mutation: I changed `unread` to drop the `'s` (`"{stage} {name} couldn't be read"`) and ran the whole suite. 8 tests
  failed, then I restored the file:
  - `tests/orchestrator/test_kind_fact_unread.py`: all 5.
  - `tests/orchestrator/accepting/test_accepting.py::test_with_the_door_and_the_approval_unread_the_door_is_named_in_both`
    (pins the literal door text).
  - `tests/release/acceptance/test_records_sds_cant_judge.py::test_a_record_sds_cant_judge_is_couldnt_check_and_adds_nothing[approval unread]`
    (pins the literal approved-by text).
  - `tests/checks/test_make_check.py::test_the_clean_tree_is_passed` (runs `make check` on a copy of the tree).
- `code-standards risk --repo .`: `normal`, so no vendor review was run.
- `/code-review` on `main...HEAD`: no findings.

## Files changed

- `src/sds/orchestrator/kind_of_work.py`
- `src/sds/orchestrator/accepting.py`
- `src/sds/orchestrator/cancelling.py`
- `src/sds/orchestrator/next_move.py`
- `src/sds/decide/answering.py`
- `src/sds/decide/stage.py`
- `src/sds/release/stage.py`
- `tests/release/test_rule_10.py` (choice 3 only)
- `tests/orchestrator/test_kind_fact_unread.py` (new)
- This report.

## Self-review

- The diff on each site is the one expression; no surrounding line changed.
- `release/stage.py` still uses `Final` and `DOOR` (other constants and `place.door`), so no import went dead. Lint and
  types passed.
- No import cycle: every site already imported `DOOR` or `APPROVED_BY` from `kind_of_work`.
- `tests/release/test_rule_10.py`'s door case compares against `DOOR.unread`, so it doesn't catch a change to the text by
  itself; the literal pins and the new test do, as the mutation shows.
- Small choice the model leaves open: the new test file sits at `tests/orchestrator/test_kind_fact_unread.py`, since no
  test file is dedicated to `KindFact` (the handoff's fallback). Its parametrized test is named by each fact's name.

## Concerns

- `docs/superpowers/reports/p2-s4-release-merge-report.md` line 16 names `DOOR_UNREAD`, which no longer exists. It is a
  past build report, a record of that change, so I left it as written. It is outside the files I own.
- Locally the `tests` check needs `SDS_TEST_DATABASE`; I made `sds_test_hq_w_468` on the local server. It stays in
  place for HQ to drop if wanted.

## Rules followed

- 1, 2, 7, 8, 31 (Decide): no change to who approves or what covers an act; only the text of a couldn't-read answer moved
  to one home. The text is unchanged.
- 5 (one-way flow): no change to which stage runs next; `next_move` still refuses an unread door by name.
- 6 (every stage accounted for): no change to stage lines.
- 9, 16, 27, 34, 36 (Verify, Release): no change to checks, candidates, fingerprints, or holds.
- 10 (two acceptances): Release and accepting still refuse when the door or the approval can't be read; the refusal
  texts are the same, proven by the pins in `test_accepting.py` and `test_records_sds_cant_judge.py`.
- 11 (who acted), 28 (add only): no record writes changed.
- 18, 23, 24: no credential or secret touched; the text names a fact, never a value.
- 21 (never waits silently): no change to time limits or retries.
- 30 (check what arrives): no change to reading or checking outside input.
- 35 (the Warden's stop): untouched.
- No rule test was written or changed: this change touches no rule's behavior. The one edited rule-test line
  (`tests/release/test_rule_10.py`) is choice 3's import rename; its assertion is unchanged.

## Build qualities

1. Every fact has one home: this change's purpose. The text lives on `KindFact.unread`; the eight copies are gone.
2. Couldn't check isn't reported as fine: each site keeps its couldn't-read type (`CouldntRead`, `CouldntCheckError`,
   `UnstatedCaseError`, `NotAcceptedError`, or the reason string).
3. One part does one job: `unread` is a three-line property.
4. Stated contract checked: `test_kind_fact_unread.py` checks the property's text for every fact.
5. Tests prove behavior and run: 5 new tests run in `make check`; the mutation shows they and the existing pins catch a
   change.
6. Nothing dead stays: `DOOR_UNREAD` removed with no alias.
7. Docs say what the code does: `unread` has a docstring; no module docstring named the hand-built text.
8. Checked by a machine: covered by the tests check in `make check`.

## Standards followed

- Code Brain 4 (BLOCK, no silent swallow): no `except` changed.
- Code Brain 5 (BLOCK, no secrets in logs): the text names a stage and a fact, never a value.
- Code Brain 3 (BLOCK, structured logs): no log line added.
- `linting-formatting`: Ruff lint and format passed. `ci-gate`: `make check` passed locally; CI result at the end.
  `testing-strategy`: test written first and seen red; behavior tested through the public property.

## CI

Run 47671210111 on `bfa0215` (merged with `origin/main` at `dccba83`, which is still `main`'s head): `make check` job
passed in 9m14s. The log shows `tests: passed (8670 tests collected, 8670 passed ...)`, `recorded failures: 0 failed`,
`areas`, `words`, `secrets`, and `secret files` passed, and `all checks: passed`. The CI log doesn't print the tests
check's own time; the `make check` step, which runs every check, took 8m33s (16:09:20Z to 16:17:53Z UTC).
