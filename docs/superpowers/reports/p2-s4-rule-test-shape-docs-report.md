Outcome: done

# Report: the documents state a rule test's name at any depth

PR: https://github.com/AlobarQuest/sds/pull/33 (branch `hq/p2-s4-rule-test-shape-docs`, base `main` at `d693502`). Not merged.

## What I built

`RULE_TEST` at the base takes nested areas (`tests/(?P<area>\w+)/(?:\w+/)*test_rule_...`), so sds #32 is merged and no question
was needed. The three documents named in the handoff now give a rule test's name as
`tests/<area>/<any sub-directories>/test_rule_<n>.py::test_rule_<n>_<what it proves>`, in the wording of the
`recorded_failures.py` module docstring:

1. `README.md`, "Recorded failures": the sentence that states the shape now gives the nested shape, followed by "The area is the
   first directory under `tests/`, and there may be no sub-directories."
2. `CLAUDE.md`: the bullet "A rule's test is named ..." gives the nested shape, "where the area is the first directory under
   `tests/`, and there may be no sub-directories."
3. `src/sds/checks/recorded_failures.toml`: line 4 of the header comment only. No `[[failure]]` entry changed.

## Tests and checks

- `make check` with `SDS_TEST_DATABASE` set to my own database (`sds_test_hq_w_389`, local PostgreSQL): `all checks: passed`.
  3518 tests collected, 3517 passed. The collected count matches `main`'s CI run on `d693502` (run 46778353317: 3518 collected,
  3517 passed). Recorded failures: 1, `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`
  (step 4, The orchestrator), the only one.
- `code-standards risk --repo .`: `normal`.
- `/code-review` (low), run twice: on the working diff, then on PR 33. Each forked run returned `(none)`, with no findings and no
  further output, so the record holds that return, not a fuller review.
- CI on the documents commit `fcea3ce`: run 46780452774, success; `all checks: passed`, 3518 tests collected, 3517 passed.  CI on
  the report commit `84dc2e4`: run 46782412965, success. `make check` rerun locally on `84dc2e4`: `all checks: passed`, 3518
  collected. This report's last edit, which adds these lines, gets its own run in the PR's checks.

## Files changed

- `README.md`
- `CLAUDE.md`
- `src/sds/checks/recorded_failures.toml` (comment only)
- `docs/superpowers/reports/p2-s4-rule-test-shape-docs-report.md` (this report)

## Self-review

- Each change is limited to the sentence that states the shape. In `README.md`, the shape's placeholder makes the line longer, so
  the following sentence starts on a new line; I didn't reflow the rest of the paragraph.
- The wording matches the docstring and `RULE_TEST`: area is the first directory under `tests/`, sub-directories are optional. The
  docstring's note that each sub-directory is a name of ASCII word characters isn't repeated in the documents; the docstring and
  the check's own refusal message carry it.
- The TOML comment is a sample entry, so it carries only the shape, not the "may be no sub-directories" clause; the README, which
  the comment's first line points to, states it.

## Concerns

None.

## Follow-ups

- A search for `test_rule_<n>` outside `tests/` and the reports finds the shape only in the three documents, the module docstring,
  and the check's refusal message in `recorded_failures.py` (line 62), which already give the nested shape. No other document
  states it.

## Rules followed

- 5 (the flow runs one way): not applicable; documents only, no flow code.
- 6 (every stage is accounted for): not applicable; no stage code changes.
- 21 (work never waits silently): not applicable; no timed work.
- 30 (outside input is checked): not applicable; no input handling changes.
- 9 (a change that breaks the app never rolled out): `make check` passes with the same collected count as `main`; nothing that
  worked before is broken.
- 10 (two acceptances): not applicable to a documents change; `make check` and CI are SDS's own check.
- 16 (SDS checks a step done by hand): not applicable.
- 27 (Release matches the fingerprint): not applicable.
- 34 (Make can't change what Verify checks): no check, test, or `[[failure]]` entry changed; only comments and prose.
- 11 (the record names who acted): not applicable.
- 28 (SDS only adds to the record): not applicable.
- 23 (a secret goes from the store to its user): no secret used; the test database address has no password.
- 35 (the Warden's stop outranks everything): not applicable.
- Build quality 7 (a document says what the code does): the point of this change; the three documents now match `RULE_TEST`.
- Build quality 1 (one home for each fact): the shape's home is `RULE_TEST`; the documents state it in the docstring's words.

## Standards followed

- Code Brain 3 (structured JSON logs): not applicable; no logging changes.
- Code Brain 4 (never silently swallow an exception): not applicable; no code changes.
- Code Brain 5 (never log secrets): not applicable; no logging changes.
