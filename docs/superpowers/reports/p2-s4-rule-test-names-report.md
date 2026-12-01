Outcome: done

# Report: the login token check's rule tests under the recorded-failures name

Worker W-387. Handoff `p2-s4-rule-test-names`. Branch `hq/p2-s4-rule-test-names`, PR AlobarQuest/sds#31 (open, not merged). Merged with
`origin/main` at `825bcb2` (sds #30) before the push.

## What I built

1. **The move.** The 43 tests in the six `tests/identity_and_secrets/test_rule_<n>_login_token.py` files now sit in
   `tests/identity_and_secrets/test_rule_<n>.py`:
   - Rules 7, 26, and 30 had no `test_rule_<n>.py`, so those files are git renames with no content change. Their docstrings already
     describe the one piece they hold.
   - Rules 11, 23, and 31 are merged: the existing tests first, then the login token tests. Imports are combined, and each docstring covers
     both pieces ("this area's part" and "the login token's part").
   - Every test already started `test_rule_<n>_` with its file's number, so no test name changed and no body changed. After `/code-review`,
     I renamed one module helper in `test_rule_23.py`, `_shown` to `_shown_in_answer`, so it isn't confused with that file's existing
     `shown(held)`. Fixtures stay in `conftest.py`.
2. **The guard.** `tests/checks/test_recorded_failures.py` gains `misnamed(tests)` and three tests. The walk covers every `test_rule_*.py`
   under `tests/` at any depth. It finds:
   - A file name that isn't `test_rule_<n>.py`.
   - A test function (`test*`, sync or async) not named `test_rule_<n>_<what>` with the file's `<n>`.
   - A class of tests (`Test*`), which the list can't name.
   - A rule file that holds no test.

   **How the shape is taken from the one home, without touching `src/`:** each test is checked with the reader's own `_is_a_rule_test`
   from `sds.checks.recorded_failures`, given `tests/<the file's area directory>/<file name>::<test name>`. That function holds `RULE_TEST`,
   the file-and-test number match, the area list, and the rule range 1 to 37. There's no second copy of the pattern. The walk gives each
   file its top-level area directory, so a nested file (such as `tests/modules/github/test_rule_21.py`) is judged on its name, as HQ decided.
   The trade-off is that the test imports a function with a leading underscore. That's the price of not adding a public name under `src/`.
   The checks-area piece that fixes `RULE_TEST` for nested areas can switch the walk to the full path, or to the reader itself.

## Tests and checks run

| Check | Result |
|---|---|
| Collected, at the base `fe989e5`, before the move | 3419 |
| Collected, after the move (commit `73e3b6a`) | 3419 |
| Collected, `origin/main` `825bcb2` (includes sds #30) | 3487 |
| Collected, this branch at `0c134d4` | 3500 (3487 plus the 13 guard tests: 1 walk of the real tree, 11 off-shape cases, 1 on-shape case) |
| `tests/identity_and_secrets` after the move | 354 passed |
| Guard on the base tree `fe989e5` (exported to `/tmp`) | Finds exactly the six `_login_token` files' 43 tests, nothing else |
| `make check` at `0c134d4`, with `SDS_TEST_DATABASE` set | lint, format, types, tests, areas, words, and secrets passed; `tests: passed (3500 tests collected, 3499 passed …)`; `all checks: passed` |
| Recorded failures | 1 failed: `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`, fixed by step 4, at The orchestrator. It's still the only one. |
| `code-standards risk` | `high-risk` (path rules `auth` and `secrets` match the moved test files under `identity_and_secrets`) |
| `/code-review` (medium) | 4 nits. Fixed 2: the walk takes the reader's full check, not only `RULE_TEST`, so the area and rule range are checked too; the rule 23 helper rename. Left 2, in the following "Self-review" section. |
| `vendor-review` (`/tmp/vendor-review-hb5hy_fl`) | Complete: Claude and Codex both approve, 0 findings, 0 dropped. agy: off by configuration. |
| CI on the last code commit `0c134d4` | Check run 46766985627 on `0c134d4`: success. `tests: passed (3500 tests collected …)`, `all checks: passed`. https://github.com/AlobarQuest/sds/actions/runs/46766985627 |

## Files changed

- `tests/identity_and_secrets/test_rule_7.py`, `test_rule_26.py`, `test_rule_30.py`: renamed from `test_rule_<n>_login_token.py`.
- `tests/identity_and_secrets/test_rule_11.py`, `test_rule_23.py`, `test_rule_31.py`: the login token tests merged in, with combined
  docstrings.
- `tests/identity_and_secrets/test_rule_11_login_token.py`, `test_rule_23_login_token.py`, `test_rule_31_login_token.py`: deleted.
- `tests/checks/test_recorded_failures.py`: the walk and its tests.
- `docs/superpowers/reports/p2-s4-rule-test-names-report.md`: this report.

The answered question file stays untracked and out of the PR. Nothing under `src/`, no other `tests/` file, and no listed file was touched.

## Self-review

- The walk reads top-level definitions only. A test defined inside a module-level `if` or `try` block isn't seen. No rule file does that.
  pytest's default collection (no `python_functions` or `python_classes` override in `pyproject.toml`) matches what the walk looks for.
- Merging 31 makes `test_rule_31.py` hold two subjects: machine callers, and the login token. The handoff asks for one file per rule. The
  docstring names both parts, and the two groups stay in contiguous blocks.
- The walk's off-shape cases cover these forms: a suffix on the file name, a leading zero, a number mismatch, no prefix, an empty
  `<what>`, an async test, a class of tests, an empty file, a nested file, rule 38, and an area that isn't one. A further case proves that
  a correct name at any depth, with helper functions and helper classes, passes.

## Concerns

- **Test database name.** The worker rule names `orchestrator_test_hq_w_387` for orchestrator work. This repo's `tests/record/conftest.py`
  takes only `sds_test(_…)`, so I used `sds_test_hq_w_387` on the local PostgreSQL server. I created `orchestrator_test_hq_w_387` first,
  then dropped it. I dropped `sds_test_hq_w_387` at the end.
- **Private import.** The guard imports `_is_a_rule_test`. That keeps one home for the shape without touching `src/`; a public name would
  be a `src/` change for the checks-area piece to make if wanted.

## Follow-ups

The following 20 rule test files are correctly named, but the recorded-failures list can't name their tests, because `RULE_TEST` takes
one directory under `tests/`. HQ has queued the checks-area piece that fixes `RULE_TEST` in `src/sds/checks/recorded_failures.py` for
nested areas. That piece can then switch this walk to the full path.

- `tests/instance/web/test_rule_21.py`, `tests/instance/web/test_rule_23.py`
- `tests/modules/alert_hub/test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py`
- `tests/modules/bitwarden/test_rule_12.py`, `test_rule_13.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py`
- `tests/modules/github/test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py`
- `tests/modules/github/writes/test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_27.py`, `test_rule_30.py`

## Rules followed

This change moves tests and adds a naming guard; it changes no behavior under `src/`. Each rule's own tests keep their bodies, so what they
prove is unchanged.

- **1, 2, 4, 5, 6, 8, 9, 10, 16, 21, 27, 34, 35, 36:** don't apply. No stage, decision, release, retry, or stop behavior is touched.
- **7:** its login token tests now sit in `tests/identity_and_secrets/test_rule_7.py`, unchanged, and pass.
- **11:** its login token tests are merged into `test_rule_11.py`, unchanged, and pass.
- **12, 18:** don't apply. No secret holding or hosting credential is touched.
- **23:** its login token tests are merged into `test_rule_23.py` and pass. The tests still build every token at run time from the
  `login_service` fixture; no token or secret value is written into a file. The secrets check passed.
- **24:** doesn't apply.
- **28:** doesn't apply. The record isn't touched.
- **30:** its login token tests now sit in `test_rule_30.py`, unchanged, and pass.
- **31:** its login token tests are merged into `test_rule_31.py`, unchanged, and pass.
- Rule 26's tests (named in the handoff's piece, not in the rules table) are in `test_rule_26.py`, unchanged, and pass.
- **Rule tests written first:** no rule's behavior changed, so no new rule test was needed. The guard isn't a rule test; it's an ordinary
  test in the checks foundation.

**Build qualities**

1. One home: the guard uses the reader's `_is_a_rule_test`, not a copy of the pattern.
2. "Couldn't check" isn't "fine": an unreadable file raises from `ast.parse`, and the test errors. A file with no test is reported, not
   passed.
3. One job: `misnamed` only walks and names.
4. Stated contract: the shape the list takes, `tests/<area>/test_rule_<n>.py::test_rule_<n>_<what>`, is checked against the tree.
5. Tests prove behavior: the guard is red on the base tree, and 11 off-shape cases each find their one problem.
6. Nothing dead: the six old files are deleted.
7. Documents: the merged docstrings say what each file holds.
8. Checked by a machine: the naming standard is now a test in `make check`.

## Standards followed

- **Code Brain 4 (BLOCK), no silent swallow:** the change adds no `try` and swallows nothing.
- **Code Brain 5 (BLOCK), no secrets logged:** no logging is added; moved tests build tokens at run time, as before.
- **Code Brain 3 (BLOCK), JSON logs:** not applicable; no logging.
- **`linting-formatting`:** `make fix` applied; lint and format passed. No suppression comments were added.
- **`ci-gate`:** `make check` passed locally, and CI ran on the last code commit (see the table).
- **`testing-strategy`:** the guard's behavior is tested both ways, and the collected count is accounted for.
