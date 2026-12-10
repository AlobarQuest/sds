Outcome: done

# Build report: Verify says whether a rebuilt round's change is the same, fix round 1 (sds PR #130)

Worker W-493. Fix round 1 of 2 for W-492's PR, on branch `hq/same-change-fact`, fast-forward on its
head `7dbbca2`.

## What I built

- `src/sds/orchestrator/kind_of_work.py`: one sentence in the module docstring, in stage order after
  Verify's "out of date" sentence and before Release's: "Verify's line, when it's done in a rebuilt
  round of asked-for work, says whether the change is the same as the round the client accepted,
  different, or couldn't be compared (D-136, D-139)." It matches `REBUILT_CHANGE`, which is Verify's
  and only on `Outcome.DONE`.
- `src/sds/verify/stage.py`: the comment on `_rounds`' `ValueError` handler no longer starts "Not
  swallowed:". It says the rounds the comparison refuses become the couldn't-be-compared fact on
  Verify's line. Comment only.

### Commits this round

- `43eb11b` The docstring sentence and the comment (no behavior change).
- The commit that adds this report and updates `p2-s4-same-change-fact-report.md`.

Before committing, `git log 7dbbca2..origin/hq/same-change-fact` printed nothing. W-492's worktree
has `hq/same-change-fact` checked out, so I committed on a local branch
`hq/same-change-fact-w493` made from `origin/hq/same-change-fact` and pushed
`HEAD:hq/same-change-fact`. No rebase and no force.

## Tests and checks

- `make check` with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_493` on `43eb11b`:
  lint, format, and types passed (722 Python files); `tests: passed (9559 tests collected, 9559
  passed)`; `recorded failures: 0 failed`; areas, words, secrets, secret files, and pins passed;
  `all checks: passed`.
- CI, run 48460703405 on `43eb11b`: success; `tests: passed (9559 tests collected, 9559 passed)`,
  `recorded failures: 0 failed`, `all checks: passed`.

## Files changed

- `src/sds/orchestrator/kind_of_work.py` (docstring)
- `src/sds/verify/stage.py` (comment)
- `docs/superpowers/reports/p2-s4-same-change-fact-report.md` (a "Fix round 1" section, and build
  quality 7's line corrected)
- `docs/superpowers/reports/p2-s4-same-change-fact-fix-1-report.md` (this report)

## Self-review

- I checked the sentence against the code: `REBUILT_CHANGE` is `Stage.VERIFY` with
  `only_when=frozenset({Outcome.DONE})`, its three values are the same, different, and couldn't be
  compared, and `_rebuilt_change` returns None unless the door is someone asked and the round is in
  `place.rebuilt_rounds`.
- The reworded comment matches the handler: it returns None, and the caller turns None into
  `RebuiltChange.COULDNT_BE_COMPARED`.
- No test changed, and `word_exceptions.toml` and `recorded_failures.toml` are untouched.
- I didn't run `/code-review` or `code-standards risk`: the diff is one docstring sentence and one
  comment, with no code.

## Concerns

- I used the test database `sds_test_hq_w_493`, the name the handoff gives. The worker rules name
  `orchestrator_test_hq_*` for orchestrator work; this is the sds repository, whose conftest accepts
  only `sds_test*` names.

## Rules followed

- **1, 2, 7, 8, 31 (Decide):** nothing here approves or acts; the change is text.
- **5, 6, 21, 35:** no move, line, limit, or stop changed.
- **9, 10, 16, 27, 34, 36:** Verify's and Release's behavior is unchanged; the docstring describes
  the fact that piece B reads.
- **25, 30, 18, 24:** no module call, input reading, credential, or secret is touched.
- **11, 28:** the record and who it names are unchanged.
- **23:** no secret, commit, path, or reply text is in the sentence or comment.

## Build qualities

1. The fact's names and values keep their one home in `kind_of_work.py`; the docstring names the
   fact without copying its values' strings.
2. The comment now says the refused rounds are couldn't be compared, which is what the code does.
3, 4, 5, 6, 8. Not affected: no code, contract, or test changed, and `make check` and CI pass.
7. Fixed: the module docstring says what the code does, and the comment says what the handler does.

## Standards followed

- **Code Brain 4:** the `ValueError` handler keeps an inline reason, which now says what happens
  to the error.
- **Code Brain 5:** no secret, commit, path, or reply text is added anywhere.
- **Code Brain 3:** not applicable; no logging is added.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format pass, and `make check`
  passes locally and in CI.
