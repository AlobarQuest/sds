Outcome: done

# The checks notice a rule with no test, and lint can't be turned off

## What I built

- **The `rule tests` check** fails when a rule from 1 to 37, or one of the seven house rules, has neither a test nor an entry on `src/sds/checks/rules_without_tests.toml`. It prints each listed rule and what brings its tests. The list holds rules 3, 14, and 15 (the two-client tests) and 17 (the held onboarding step). No other rule lacks a test.
- **The `suppressions` check** fails on a suppression comment in any Python file, on a second Ruff or Pyright configuration file anywhere, and on one that the root `pyproject.toml` extends. Ruff and Pyright now run with the root configuration named.
- **The tests check** answers couldn't check, and runs no test, when `SDS_TEST_DATABASE` is missing or empty.
- **The landlord's socket tests** use one short path. A test sets a temporary folder as long as macOS's and holds the path to 104 bytes.
- **The README and `CLAUDE.md`** name the variable and PostgreSQL 16. The README now has the landlord's area, the three images, and every check. A test holds its lists of checks and images to the tree.

## Checks

- **On `main`, before the change:** lint passed over an unused import behind a folder's `ruff.toml`, and over one behind a file-wide comment. With rule 29's test file removed, none of the checks I ran noticed; I left out tests, types, secrets, and secret files, and none of those looks for a missing rule test. One socket test failed under a long temporary folder.
- **`make check` here didn't finish:** `all checks: couldn't check: tests`. Pytest ran past its 1500-second limit on a machine shared with other busy workers. Every other check passed. I then trimmed the added proofs (see my calls) and didn't repeat the whole command.
- **Every test passes, run in parts on the final code:** 20,910 outside `test_make_check.py`, and its 75 proofs. (I changed `test_static_checks.py` while the first part ran, and ran that file again: 18 pass.) One proof runs the real `make check` over a copy of the whole tree without that one file, and all 14 checks passed.
- **The whole command in CI:** the result is in the pull request's description, because adding it here would start another run.
- **`code-standards risk`:** normal. `/code-review` at low effort returned no findings.
- **Not run on macOS.** The path's length is tested on Linux.

## Concerns

- The tests are near their time limit: recent CI jobs took 18 to 22 minutes, and pytest's limit is 25.
- The handoff says rule 8 has no test of its own. On `main` it has five files of them. I kept the call that the house rules' tests hold it, so removing rule 8's own tests wouldn't fail the check while every house rule has a test.
- `tests/end_to_end/conftest.py` needed no change: its socket path is only a setting, and nothing opens it.
- What the root `pyproject.toml` itself leaves out isn't examined.
- The local run used PostgreSQL 18, because 16 isn't installed here. CI runs 16.

## My calls

- A rule's test is found by reading the file's functions, not by running them: the tests check already fails one that doesn't run.
- A listed rule that has a test passes, as HQ said. Nothing forces its entry off, so the README says when to remove it.
- Any `ruff:`, `pyright:`, `isort:`, `fmt:`, `flake8:`, or `yapf:` comment fails, even one that only tightens: one simple rule.
- The naming of rule tests moved to `rule_names.py`, shared with the recorded failures list.
- One proof over a full copy covers the new checks. The rest run on small trees in seconds, with the real Ruff and Pyright, to spare the time limit.
- Cut-down copies in `test_make_check.py` get one small passing test for each rule, because they leave out the real ones.

## Rules followed

This changes only the workshop's checks, tests, and documents, so most rules have no code here to meet.

- 1, 2, 7, 8, 31 (Decide): don't apply; no decision or approval changes. Rule 8's test is covered above.
- 4, 5, 6 (the flow): don't apply; no stage changes.
- 21: the new checks only read files, so a second run is safe; Ruff, Pyright, and pytest keep their time limits.
- 30: both lists and the settings are checked as they're read, and a bad one is couldn't check.
- 9, 10, 16, 27, 36 (Verify and Release): don't apply; no release path changes.
- 34: supports it: a folder's own file or a comment can't loosen lint or types.
- 11, 28 (the record): don't apply; nothing is written to it.
- 37: doesn't apply; no model is called.
- 18, 24: don't apply; no credential is touched.
- 23: the message about the missing variable names it and never shows a value.
- 35: doesn't apply; nothing here acts.

## Standards followed

- Code Brain 3: no logging added; the checks print answers as the others do.
- Code Brain 4: every caught exception becomes couldn't check with its reason.
- Code Brain 5: no secret, address, or variable's value is printed.
- Infra Brain 2, 591-593: no secret is in the change; the README's example address has no password.
- `STANDARDS.md`: followed; no suppression comment added.
