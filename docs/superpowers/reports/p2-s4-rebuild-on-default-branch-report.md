Outcome: done

# p2-s4-rebuild-on-default-branch: a rebuild that finds nothing left says "already on the default branch", never "live" (D-167)

## What I built

- `src/sds/orchestrator/next_move.py`: `ALREADY_LIVE` is renamed to `ALREADY_ON_DEFAULT_BRANCH`. Its text is now
  "nothing was left to change in rebuilt round {round}, so the change was already on the default branch". It is still used
  once, in `_after_verify`. The module docstring's paragraph now says the line names the default branch, and that it never
  says live because SDS didn't read what the app runs (D-167).
- Behavior is unchanged: the same stages get lines, the same round is named, and the work still ends.

### Docstrings checked and left as they are

- `orchestrator/conveyor.py:74`: describes moving a rebuilt round to Release as the same change. It doesn't describe this case and doesn't say "live", so it's unchanged.
- `orchestrator/accepting.py` (module docstring, last sentence): says the round "ends the work (`next_move`)", and doesn't say "live". Unchanged.
- `release/deploy.py:11` ("would let a rebuild say live a change that never ran"): this is the moved-head case after the merge. It explains why a moved head is stuck rather than another round. It states that case correctly and doesn't describe the nothing-left case, so it's unchanged.
- A grep of `src` for "already live", "was live", and `ALREADY_LIVE` finds nothing else.

## Tests

- `tests/orchestrator/nothing_left/conftest.py`: the helper `already_live` is renamed `already_on_default_branch(round)`. It now **imports the constant** and fills in the round, instead of repeating its text. The earlier report kept a literal so that a rewording would show up as a behavior change. I dropped the literal because this handoff asks for the import where the design allows it, and it does (build quality 1: one home). The wording's meaning is now pinned by the new test below, and the round is pinned by the round 2 and round 3 cases.
- `tests/orchestrator/nothing_left/test_rule_6.py`: the test name now says "already_on_the_default_branch". I added `test_rule_6_the_ending_lines_never_say_the_change_was_live` (for both doors). It runs the conveyor to the end and checks that neither of the ending round's Release and Watch and report lines contains "live" as a word (`\blive\b`, case-insensitive).
- `tests/orchestrator/test_next_move.py`: the import, the local helper (`already_on_default_branch`), and two test names follow the rename. Only the expected text changed in the assertions.
- Mutation: I put "live" back into the constant's text, and the new test failed for both doors (2 failed). Then I restored the text.
- The tests were committed (`1deb426`) before the code (`1d48969`).
- Targeted run: `tests/orchestrator/nothing_left` and `tests/orchestrator/test_next_move.py` gave 128 passed.
- Final `make check`: see "Final check" below.

## Final check

- **Locally**, on `bfcd4d8` (the report commit) with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_577`: 16,886 tests collected (16,884 at `266eccc`, plus the 2 new door cases). `tests: failed`, and the only failing test is `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. Every other check passed: lint, format, types, areas, words, secrets, secret files, pins, and exception text. Inside that test's copy run, the PostgreSQL tests that log in as the roles the suite creates (`tests/record/test_migrations.py`, `tests/record/test_engine.py`, `tests/instance/web/test_health.py`) fail with `fe_sendauth: no password supplied`.
  - The cause is the local server, not this change. Its client-authentication rules trust only the machine's own login on localhost and require scram passwords for every other role, and `tests/record/conftest.py` creates its roles without one.
  - Running those files directly fails the same way. They don't touch the code this change edits.
  - I didn't change the server's configuration, because that's outside this worktree and outside the handoff.
- **CI** on PR #220, at commit `a9b002a`: `all checks: passed`, with `tests: passed (16886 tests collected, 16886 passed)`. That's 16,884 at `266eccc` plus 2.

## Files changed

- `src/sds/orchestrator/next_move.py`
- `tests/orchestrator/nothing_left/conftest.py`
- `tests/orchestrator/nothing_left/test_rule_6.py`
- `tests/orchestrator/test_next_move.py`
- this report

## Self-review

- `/code-review` (low) on `main...HEAD` found nothing.
- `code-standards risk` returned `normal`, so `vendor-review` wasn't needed.
- Test database: I created `sds_test_hq_w_577` for the full run and dropped it afterwards. No test roles or databases remain.
- There were no stop points. No new word, no new kind, no file outside the list, no assertion changed apart from the old text, and no recorded failure.

### Small choices

1. The constant's text is split over two string literals to stay within the line length.
2. The new test runs through the conveyor and reads the lines in the record, rather than reading the constant, so it guards what the record actually says.

## Concerns

- The local PostgreSQL's client-authentication rules now refuse the password-less roles the record tests create over localhost, so `make check` can't pass locally on any branch (see Final check). Earlier reports ran it with `postgresql://localhost/...` and passed, so the server's rules seem to have changed since. HQ may want the server's rules or the documented test address looked at.

## Rules followed

- **5** (one way): unchanged. The end still moves forward to Watch and report.
- **6** (every stage accounted for): Release's "nothing was needed" line still says why and names the round. Watch and report still gives its own line (`test_rule_6.py`).
- **9, 10, 16, 27, 34, 36, 18**: no change to rollback, acceptance, hand-step checks, the fingerprint, Make, holds, or the landlord. The nothing-left round still holds no acceptance (`test_rule_10.py` unchanged and passing).
- **11** (who acted): unchanged.
- **21** (never waits silently): unchanged. The end is immediate (`test_rule_21.py` passes).
- **23** (no secret in the record): the line is fixed text plus a round number.
- **28** (only adds): the line is a new entry. Nothing is edited.
- **30** (outside input checked): no outside input is touched.
- **35** (Warden's stop): unchanged.

## Build qualities

1. One home: the text lives only in `ALREADY_ON_DEFAULT_BRANCH`, and the tests import it.
2. Couldn't-check: no check was added.
3. One job: no structure changed.
4. Contract: `next_move`'s `MoveTo(..., because=...)` contract is unchanged and is checked by `test_next_move.py`.
5. Tests prove behavior: the new test runs through the conveyor and was shown to fail when "live" was in the text.
6. Nothing dead: the old name and helper are gone. A grep finds no `ALREADY_LIVE` or `already_live`.
7. Documents say what the code does: the docstring and tests now match D-167.
8. Machine-checked: the "never live" wording is now guarded by a test in `make check`.

## Standards followed

- **Code Brain 4** (no silently swallowed exception): no exception handling was touched.
- **Code Brain 5** (no secrets logged): nothing is logged.
- **Code Brain 3** (structured JSON logs): not applicable, no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: Ruff check, format, and types pass. Locally, `make check`'s tests answer is limited by the database issue under Final check; CI runs it in full. Tests were written first.
