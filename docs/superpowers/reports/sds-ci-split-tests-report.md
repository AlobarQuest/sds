Outcome: done

# Report: the tests run in parts in CI, and one last job gives the answer

PR: AlobarQuest/sds #331, open against `main`, not merged.

## What I built

- **Parts.** `check.yml` runs the tests in 4 jobs, each with its own PostgreSQL, beside one job for the other checks. `src/sds/checks/parts.py` is the one home of which part runs a test: tests in id order, cut by the measured seconds in `part_seconds.json`. A new test needs no entry. The workflow's `matrix` is the one home of how many parts there are.
- **Every test once.** Each part's report holds every test it collected and each one it ran. The last job compares them (`pytest_answer.py`): a test no part ran is couldn't check, one two parts ran is failed, and parts that collected different tests are couldn't check.
- **The answer.** The last job, `make check` (`ci_checks.py`), runs with `always()`, prints the lines the command prints, and also reads how each job ended. Anything but success is never passed, even with every result there.
- **On one machine** `make check` is one process as before, with the same answers and exit codes. `SDS_TESTS_SIDE_BY_SIDE` (optional) runs parts at the same time; in CI only the clean tree's proof reads it.
- README and CLAUDE.md say how CI runs, and how to balance the parts again with one command.

## Checks, with results

- Local `make check` on the merged tree, 2 parts side by side: `all checks: passed`, 22,826 tests, 13 min 50 s.
- CI, the run's start to the last job's end: **7 min 28 s** (run 51358377871) and **7 min 55 s** (51360258833), both passed. Parts ran 256 to 388 s of tests. One-job runs earlier that day took 20 to 35 min, waiting included.
- Load: `main`'s run 51354911443 (14:22 to 14:51) overlapped both passing runs, and 51358624659 (jobs from 14:51) the second. My first run (51353997517) overlapped four others, but was cancelled by my next push. So no passing run had three PRs beside each other: that acceptance is **not yet shown**. Three of these runs need 15 long jobs at once.
- Tests, from CI's counts: 22,650 on `main` at `79187b2d`, 22,826 here on `39cc38ec`. This PR adds 69 and takes off 1, whose assertion moved to `test_check_workflow.py`; the other 108 came with #330.
- Real cases in CI: a cancelled part (51353997517) ended `all checks: couldn't check: tests, jobs`, a red `make check`; a failed part (51356488760) ended failed; a run cancelled whole (51360211663) still ran `make check`, which was red.
- Tests cover a left-out test, a doubled test, a failed, cancelled, skipped, or missing part, an unreadable result, and a job that isn't named.
- `code-standards risk`: high-risk (CI). Vendor review: Claude and Codex ran, agy off by configuration. Codex found two defects, both reproduced by a failing test and fixed: a job missing from GitHub's list was accepted, and a very slow test could leave a part empty. The review wasn't run again on the fixes. `/code-review` wasn't run separately.

## The slowest 20 (run 51360258833)

All are in `tests/checks/test_make_check.py`, whose 75 tests take 868 of the suite's 1,184 s.

- `test_the_clean_tree_is_passed`, 184 s: runs the whole suite in a copy. Now in 3 parts side by side.
- `..._assigned_names_need_no_new_exception`, 21 s: left as it is, because it proves two states and runs `make check` twice.
- `test_a_file_that_pyright_passes_over...` 21 s, `test_types_is_failed` 19 s, `test_a_check_that_raises_an_error...` 16 s: left, because their answers need real Pyright.
- The other 15, 11 to 12 s each: left, because each drives the real `make check` in its own copy. They are `a_skipped_test`, `a_setting_cannot_turn_a_marked_test`, `a_secret_shape_in_the_history`, `a_listed_word` (document, file, comment, directory, identifier), `a_listed_rule_test_that_isnt_a_clean_failure` (teardown error, strict expected failure), `an_exception_excuses`, `a_setting_cannot_leave_a_file_out`, `a_tool_that_cannot_start[pyright]`, `a_word_that_only_holds`, and `a_variable_cannot_turn`.
- Also fixed: the missing-tool and can't-start proofs for Ruff and pytest took 19 s each on real Pyright, which they don't need. They use the stand-in now.
- Follow-ups in others' files: `end_to_end/test_end_to_end_rollback.py` (three at about 8 s), `change_manager/test_floods.py` (6 s).

## Concerns

- The clean tree's proof can't be split between jobs and grows with the suite. It has a 600 s limit of its own, and took 184 to 218 s.
- Two actions are new, both GitHub's own and pinned by commit: `upload-artifact` and `download-artifact`. Only an action can store a job's files.
- With `CI_RUNNER` set to one runner, the parts run one after another. Several runners on one host would clash on port 5432, as two runs could before.
- Two standards don't quite fit: these commands print answers as text, as `make check` always has, not JSON logs.

## My calls

- 4 parts: 3 PRs then need 15 long jobs, inside the 20 at once I understand GitHub's free plan allows (not checked for this account).
- A doubled test is failed, not couldn't check: the cut is known to be wrong.
- A cancelled run still runs the last job, about 15 s, because a skipped required check counts as passed.
- Parts have a 15-minute pytest limit in a 20-minute job; the whole suite's own limit stays 40 minutes.

## Rules followed

- 5, 6, 10, 16, 27, 11, 28, 35: don't apply; no stage, record, release, or switch changes.
- 21: every job and pytest run has a time limit, and a run can be repeated safely.
- 30: each report and result is checked when it's read; one that can't be read is couldn't check.
- 9: every test still runs before a merge, and the required check keeps its name.
- 34: nothing Make produces is involved; the checks are the repository's own, as before.
- 23: no secret is used, passed, or printed.

## Standards followed

- Code Brain 3: no logging added; answers go to stdout. Code Brain 4: each caught error becomes a named couldn't check. Code Brain 5: nothing secret is printed.
- Infra Brain 3: the PostgreSQL image stays pinned by digest. Infra Brain 2, 591-593: no secret in the change; the secrets check passed.
- STANDARDS.md: no suppression comment added; lint, format, and types passed.
