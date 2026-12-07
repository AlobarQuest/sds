Outcome: done

# Report: the branch moved, two follow-ups from sds #115 (p2-s4-branch-moved-followups, W-478)

Branch `hq/p2-s4-branch-moved-followups`, from `origin/main` at `2641ea9`. `origin/main` was still at
`2641ea9` before the push, so the merge brought in nothing.

## What I built

- **Choice 1:** `src/sds/release/stage.py:71`, `MOVED_LINE` is `"the default branch moved after
  Verify"`. Release's line states only what Release found; where the work goes next stays the
  orchestrator's decision. The name and both uses are unchanged.
- **Choice 2:** `tests/orchestrator/branch_moved/conftest.py`, the module docstring says the lines are
  built by hand because these tests exercise the orchestrator's side (the move, the count, the
  acceptance, and the contract) apart from Release's stage, and that on the conveyor a scripted
  Release says it. It names no PR or piece.
- **Test:** `tests/release/branch_moved/test_the_conveyor.py::test_the_refusal_writes_one_failed_line_with_the_fact`
  gains one assertion: the written Release line holds neither `Make` nor `round`.
- Choice 3: nothing else changed.

## Tests and checks

- Test first: with the new assertion and the old text, the test failed
  (`1 failed, 3 passed`, `AssertionError` at `test_the_conveyor.py:33`).
- After the change: `tests/release` and `tests/orchestrator/branch_moved` gave `295 passed`.
- Mutation: the old text in `MOVED_LINE` is caught by the new assertion. The test-first run is that
  mutation: the assertion and the old text together failed, as recorded in the preceding item.
- `make check`: see the following section.
- `code-standards risk --repo .`: `normal`, so no vendor review was needed.
- `/code-review` (low, `main...HEAD`): no findings.

### make check

Run as `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_478 make check`, with the report
committed and the tree clean. Results:

- lint, format, and types: passed (678 Python files).
- `tests: passed (9047 tests collected, 9047 passed)`. The count matches the base's 9,047, because
  the change adds an assertion, not a test.
- areas, words, secrets, secret files, and pins: passed. Recorded failures: none.
- `all checks: passed`.

A first run without `SDS_TEST_DATABASE` set gave `tests: couldn't check` (PostgreSQL tests errored in
setup); I created `sds_test_hq_w_478` and reran. No timing-only failure occurred.

In the PR's CI (sds #116, run 47767255936 on the PR's first push): `make check` passed in 7m4s, with
`tests: passed (9047 tests collected, 9047 passed)` and `all checks: passed`. The commit that adds
this paragraph changes only the report.

## Files changed

- `src/sds/release/stage.py` (`MOVED_LINE` only)
- `tests/orchestrator/branch_moved/conftest.py` (module docstring only)
- `tests/release/branch_moved/test_the_conveyor.py` (one assertion and its comment)
- `docs/superpowers/reports/p2-s4-branch-moved-followups-report.md` (this report)

## Self-review

- No existing assertion changed: the tests compare against the constant.
- The assertion checks the line as written to the record, not the constant, so it guards what the
  stage writes.
- Release's module docstrings (`release/stage.py:30`, `release/__init__.py:13`) describe what happens
  across the flow and stay as they are, per choice 3.

Small choices I made:

- I added the assertion to the existing test, not a new file, with a one-line comment saying why.

## Concerns

None. No recorded failure appeared, no word was refused, and no file outside the handoff's list
changed.

## Rules followed

- **5 (the flow runs one way):** unchanged; the line no longer states the route, which stays with
  `sds.orchestrator.next_move`.
- **6 (every stage is accounted for):** Release still writes its failed line with the fact
  `THE_DEFAULT_BRANCH_MOVED`; only the text is shorter.
- **21 (work never waits silently):** no time limit or retry path changed.
- **25 (a module acts only on what its work names):** no module call changed.
- **30 (outside input is checked):** the reply's checking is unchanged.
- **9, 10, 16, 27, 34, 36 (Verify and Release acceptance, fingerprints, holds):** not touched by a
  line's text; they don't apply to this change.
- **11 (the record names who acted):** the test still asserts `line.by == flow.instance`.
- **28 (SDS only adds to the record):** no write path changed.
- **18 (no full hosting credential):** not touched.
- **23 (a secret never appears in the record):** the line is a constant with no data from GitHub's
  reply; `test_rule_23_no_entry_release_adds_holds_the_writes_reason` still passes.
- **35 (the Warden's stop outranks everything):** not touched.

## Build qualities

1. **Every fact has one home:** the fix itself. Release's line no longer repeats where the work goes
   next, whose home is `sds.orchestrator.next_move`.
2. **"Couldn't check" isn't "fine":** no check changed.
3. **One part, one job:** unchanged.
4. **Contracts are checked:** the stage contract and its tests are unchanged and pass.
5. **Tests prove behavior, and they run:** the new assertion failed on the old text and passes now.
6. **Nothing dead stays:** nothing became dead.
7. **A document says what the code does:** the conftest's docstring no longer claims Release's stage
   doesn't say it yet.
8. **A standard that matters is checked by a machine:** `make check` runs.

## Standards followed

- **Code Brain 4 (never swallow an exception):** no handler changed.
- **Code Brain 5 (never log secrets or request bodies):** the line holds no data from GitHub's reply.
- **Code Brain 3 (structured JSON logs):** no log line added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff and the full test suite run in
  `make check`; the change was written test first.
