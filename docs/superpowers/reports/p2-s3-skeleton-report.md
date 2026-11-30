Outcome: done

# Report: the areas and the three-answer check

Worker: W-355. Handoff: `p2-s3-skeleton`. PR: [AlobarQuest/sds pull request 1](https://github.com/AlobarQuest/sds/pull/1), not merged.

- **The job to make required:** `make check` (workflow `Check`, file `.github/workflows/check.yml`).
- **CI:** [run 46503984377](https://github.com/AlobarQuest/sds/actions/runs/46503984377), on `df0c2a5`, is green: 134 tests collected, 28 of them the proofs. The commit that adds this report changes nothing else.

## What I built

- **The areas.** `src/sds/` holds 14 areas: seven stages, the modules, and six foundations. Each `__init__.py` docstring is the area's statement. `src/sds/checks/areas.py` is the one home for the list. There is no behavior in any area but checks.
- **The three-answer check** (`result.py`, `run_check.py`). A check returns a `Found` (what it examined, what is wrong, what it couldn't examine), and `run_check` works out the answer. A check's own code never says passed. An error, a wrong return, or nothing examined gives couldn't check. Reading a result or an answer as true or false raises `TypeError`.
- **`make check`.** It runs lint, format, types, tests, and areas, and prints one answer for each, with the combined answer last. The recipe exits 0, 1, or 3. The runner uses private codes 40, 41, and 43, so that Python's own 0 or 1 can't be read as an answer. `-I` keeps `PYTHONPATH` from choosing the code.
- **The tests check** reads a pytest plugin's report, not the summary text. Every test file has to be collected and every collected test has to run and pass. So a filter, a skip, an expected failure, or a hook that drops a test isn't passed.
- **The areas check** walks the files, so it needs no git. Anything that isn't a known kind of non-code file is code, so an unexpected kind of file is reported.
- **`.gitignore`** is replaced. `tests/checks/test_gitignore.py` asks git whether any area's path is ignored, and proves that `instance/` would be found.
- **CI, `README.md`, `CLAUDE.md`, and `PROJECT.md`.** I made `PROJECT.md` with project-standards' `portfolio-init.sh`. I then corrected two fields it guessed: the name (it took the worktree's, `hq-W-355`) and the purpose (it cut off a README sentence).

## Areas marked "not settled"

| Area | Takes in | Gives out |
|---|---|---|
| Intake | stated | not settled |
| Propose | a client's request is stated; other work is not settled | stated |
| Decide | stated | an approval is stated; a refusal, or no approval, is not settled |
| Make | not settled | stated |
| Verify | stated | not settled |
| Release | stated | stated |
| Watch and report | not settled | not settled |
| Modules | not settled | not settled |
| Members and directives | not settled | not settled |
| Identity and secrets | not settled | not settled |
| The instance | not settled | not settled |
| Checks | not settled | stated |
| The record | stated | not settled |
| The orchestrator | stated | stated |

A "stated" entry is my reading of the model, in other words. The Warden can correct one in the area's `__init__.py`.

## Tests and checks

- `make check` in the worktree and in CI: every answer passed, 134 tests collected.
- The real run collects and runs the proofs: its tests line names `tests/checks/test_make_check.py 28`, in CI too. A filter that drops a test file, or one test, gives couldn't check (the two filter proofs, and `test_pytest_check.py`).
- **What each copy leaves out:** `tests/checks/test_make_check.py` only, and `test_a_copy_leaves_out_only_the_proofs` proves that. Copies are made with a temporary index and object directory in the scratch directory. `test_making_a_copy_leaves_the_worktree_unchanged` proves that the index and `git status` don't change.
- Five mutations of the checks' code each made the tests fail: the left-out-file check, the empty-input check, the unreadable-directory error, the expected-failure outcome, and stopping a tool's children.
- Security scanner: 0 BLOCK, 0 WARN, 1 INFO (least-privilege scope; no secret is used here). `uv lock --check` passes.
- `/code-review`: five findings; four fixed. I kept one behavior on purpose: a Python file under `tests/` that holds no tests gives couldn't check, unless it's `conftest.py` or `__init__.py`. Otherwise a misnamed test file goes unseen.
- `code-standards risk`: high-risk (the workflow, the Makefile, and a directory named for secrets). So I ran `vendor-review` three times as the code changed. The Claude seat found that lint and types could pass files their tools exclude. The Codex seat found that format counted lint's files. Both are fixed, with proofs that failed first. The last run, on `df0c2a5`, is complete: Claude and Codex both approve, with no findings. agy: off by configuration. The Claude seat is this session, so it isn't independent of the author.
- The first two CI runs weren't green. A proof wrote into a tool file that uv hard-links to its cache on Linux, which broke other copies. The failing proofs in both runs fit that cause, and the next run was green once the proof replaced the file instead.

## Self-review

The checks area has nine modules, and the longest is 85 lines. The proofs take about three minutes, because each makes its own `.venv` and runs the real tools.

I didn't build rule behavior or write a rule's test. Nothing stops step 4 from recording a rule's test as failing: a plain failing test answers failed and is named. One marked `xfail` also answers failed.

## Concerns

1. **The required check and step 4.** Once `make check` is required on `main`, a rule's test that's recorded as failing blocks every merge. Step 4 needs a decision on that before its first failing rule test.
2. **Where the runner and the area check sit.** They're in the checks foundation, because no other area fits them and every file of code has to sit in an area. D-90 chose that over a build-time tool outside the areas. The Warden can see here that the checks foundation also holds this repository's own tooling.
3. **`migrations` and `build` directories.** code-standards' Pyright settings exclude them, so a Python file in one inside an area gives types couldn't check. Step 4 meets this when the record's migrations move. The exclusion is a setting to change on purpose then.
4. **uv itself isn't in `uv.lock`.** CI pins uv 0.10.9, and `pyproject.toml` pins the build backend to `uv_build==0.10.9`, which uv of that version holds inside. Another uv version fetches that backend without a lockfile hash.
5. **Python isn't pinned by fingerprint.** `.python-version` says 3.12. Rule 33 covers what an instance runs, and nothing runs yet.
6. **Left out of `code-standards init`:** `.pre-commit-config.yaml`, `.editorconfig`, `dependabot.yml`, the `CLAUDE.md` stanza, and `.code-standards.toml`. So its Stop hook and `sync` don't treat this repository as onboarded.
7. **One addition to the Ruff settings:** `extend-exclude = ["*.md"]`, from code-standards ADR-0009.
8. **The areas list doesn't include the landlord,** as the handoff says. The model's own list of areas does.
9. **An untracked file isn't mine:** HQ's `p2-s3-skeleton-question-answered.md`. I left it uncommitted.
10. **The advisor** was overloaded the first time. The second time it answered, before I built anything, and I followed its points.

The repository's `CLAUDE.md` doesn't disagree with any rule: I wrote it here, and it defers to the model.

## Rules followed

This work builds no rule's behavior, so most rules don't apply yet. For each, I checked that the structure doesn't prevent it.

| Rule | Answer |
|---|---|
| 1, 2, 7, 8, 31 | Don't apply yet. Decide is an area with no code |
| 4 | Doesn't apply yet. Intake is its own area, and its statement says that all work enters there |
| 5, 6 | Don't apply yet. Every stage has an area, so none can be left out of the structure. No area's code imports another's, except within checks |
| 21 | Every tool the runner starts has a time limit, and the job has one. Past a limit is couldn't check. `make check` can be run again without harm |
| 30 | A tool's output is parsed before it's used, and output that doesn't parse is couldn't check. The rule itself is about SDS and doesn't apply yet |
| 9, 10, 16, 27, 36 | Don't apply yet. Verify, Release, and Watch and report hold no code |
| 34 | Doesn't apply yet. Checks is a separate area from Make |
| 11, 28, 37 | Don't apply yet. The record and Make hold no code |
| 12, 18, 19, 26, 14, 15 | Don't apply yet. No instance, secret, or hosting credential exists here |
| 23, 24 | No secret is used. The workflow's token is read-only, and checkout doesn't keep it |
| 20, 32 | Don't apply yet. There are no settings |
| 33 | Both actions are pinned to a commit, and the tools are pinned with hashes in `uv.lock`, Node included. Concerns 4 and 5 say what isn't |
| 35 | Doesn't apply yet. Nothing here acts or runs on a timer |

| Build quality | Answer |
|---|---|
| 1 | The list of areas, the names of the checks, and the tool versions each have one home. The exit codes 40, 41, and 43 are in the runner and the Makefile, as a contract that the proofs check |
| 2 | The work's purpose: see the proofs |
| 3 | One part, one job. The longest module is 85 lines |
| 4 | The `Found` and `Result` contract is checked in code, and the areas check holds each statement |
| 5 | 134 tests, and the tests check proves that they ran |
| 6 | No placeholder modules. Ruff reports unused names |
| 7 | The documents describe what exists. Nobody checks that by machine |
| 8 | Lint, format, types, tests, and areas are machine checks, and CI runs them |

## Standards followed

| Standard | Answer |
|---|---|
| Code Brain 3 | Doesn't apply: `make check`'s output is a tool's report |
| Code Brain 4 | An error in a check becomes couldn't check with its type and message. One exception is suppressed, with its reason inline: the process group is already gone when a tool is stopped. It isn't logged, because nothing here logs |
| Code Brain 5 | No secret is read. A failing test's output is printed, so a test must not print one |
| Code Brain 6 | `print` is in one place, the runner (`own_checks.py`). The proofs also print, and tests are excluded |
| Code Brain 7 | Each reason names the check, the error's type, and its message |
| Code Brain 10 | structlog isn't added, because nothing logs |
| Infra Brain 211 | The PR is against `main` |
| Infra Brain 2, 591, 592 | No secret is committed. The scanner reports no BLOCK in files or history |
| code-standards `STANDARDS.md` | Followed. No `noqa` or `type: ignore` |
| code-standards ADR-0008 | The `Makefile` and workflow have no managed block |
| Security standards | The secret-file patterns are in `.gitignore`, and the scanner reports none missing |
| Project standards | `PROJECT.md` passes `portfolio lint` |
| Code Brain 8, 9, 11, and Infra Brain's deploy, Docker, database, and HTTPS rules | Not applicable, as the handoff says |

## Each proof's output

From `pytest -s -v tests/checks/test_make_check.py` on `df0c2a5`, on macOS with GNU Make 3.81. Each
heading is a proof, and each passed. I cut the per-file counts and long lines. The last two proofs
print nothing.

```text
## test_the_clean_tree_is_passed
lint: passed (31 Python files)
format: passed (31 Python files)
types: passed (31 Python files)
tests: passed (106 tests collected)
areas: passed (31 files of code)
all checks: passed

## test_lint_is_failed
lint: failed (32 Python files): src/sds/verify/part.py:1 F401 `os` imported but unused
format: passed (32 Python files)
types: passed (32 Python files)
tests: passed (106 tests collected)
areas: passed (32 files of code)
all checks: failed: lint
make: *** [check] Error 1

## test_format_is_failed
lint: passed (32 Python files)
format: failed (32 Python files): src/sds/verify/part.py:1 unformatted File would be reformatted
types: passed (32 Python files)
tests: passed (106 tests collected)
areas: passed (32 files of code)
all checks: failed: format
make: *** [check] Error 1

## test_types_is_failed
lint: passed (32 Python files)
format: passed (32 Python files)
types: failed (32 Python files): src/sds/verify/part.py:1 Type "Literal['one']" is not assignable to declared type "int"
  "Literal['one']" is not assignable to "int"
tests: passed (106 tests collected)
areas: passed (32 files of code)
all checks: failed: types
make: *** [check] Error 1

## test_a_failing_test_is_failed
lint: passed (32 Python files)
format: passed (32 Python files)
types: passed (32 Python files)
tests: failed (107 tests collected): tests/verify/test_part.py::test_bad failed
def test_bad():
>       assert 1 == 2
E       assert 1 == 2

tests/verify/test_part.py:2: AssertionError
areas: passed (32 files of code)
all checks: failed: tests
make: *** [check] Error 1

## test_a_file_outside_the_areas_is_failed
lint: passed (31 Python files)
format: passed (31 Python files)
types: passed (32 Python files)
tests: passed (106 tests collected)
areas: failed (32 files of code): scripts/part.py is outside every area
all checks: failed: areas
make: *** [check] Error 1

## test_an_expected_failure_is_failed_and_named
lint: passed (32 Python files)
format: passed (32 Python files)
types: passed (32 Python files)
tests: failed (107 tests collected): tests/verify/test_part.py::test_bad is marked as an expected failure
areas: passed (32 files of code)
all checks: failed: tests
make: *** [check] Error 1

## test_a_skipped_test_is_couldnt_check_and_named
lint: passed (32 Python files)
format: passed (32 Python files)
types: passed (32 Python files)
tests: couldn't check (107 tests collected): tests/verify/test_part.py::test_bad was skipped
areas: passed (32 files of code)
all checks: couldn't check: tests
make: *** [check] Error 3

## test_no_venv_is_couldnt_check
all checks: couldn't check: there is no .venv; run 'uv sync'
make: *** [check] Error 3

## test_a_missing_tool_is_couldnt_check[ruff-names0]
lint: couldn't check: ruff is missing from .venv; run `uv sync`
format: couldn't check: ruff is missing from .venv; run `uv sync`
types: passed (31 Python files)
tests: passed (106 tests collected)
areas: passed (31 files of code)
all checks: couldn't check: lint, format
make: *** [check] Error 3

## test_a_missing_tool_is_couldnt_check[pyright-names1]
lint: passed (31 Python files)
format: passed (31 Python files)
types: couldn't check: pyright is missing from .venv; run `uv sync`
tests: passed (106 tests collected)
areas: passed (31 files of code)
all checks: couldn't check: types
make: *** [check] Error 3

## test_a_missing_tool_is_couldnt_check[pytest-names2]
lint: passed (31 Python files)
format: passed (31 Python files)
types: passed (31 Python files)
tests: couldn't check: pytest is missing from .venv; run `uv sync`
areas: passed (31 files of code)
all checks: couldn't check: tests
make: *** [check] Error 3

## test_a_tool_that_cannot_start_is_couldnt_check[ruff-names0] lint: couldn't check: ruff can't start: [Errno 2]
No such file or directory: '<scratch>/test_a_tool_that_cannot_start_0/copy/.venv/bin/ruff'
format: couldn't check: ruff can't start: [Errno 2] No such file or directory: '<scratch>/test_a_tool_that_cannot_start_0/copy/.venv/bin/ruff'
types: passed (31 Python files)
tests: passed (106 tests collected)
areas: passed (31 files of code)
all checks: couldn't check: lint, format
make: *** [check] Error 3

## test_a_tool_that_cannot_start_is_couldnt_check[pyright-names1]
lint: passed (31 Python files)
format: passed (31 Python files)
types: couldn't check: pyright can't start: [Errno 2] No such file or directory: '<scratch>/test_a_tool_that_cannot_start_1/copy/.venv/bin/pyright'
tests: passed (106 tests collected)
areas: passed (31 files of code)
all checks: couldn't check: types
make: *** [check] Error 3

## test_a_tool_that_cannot_start_is_couldnt_check[pytest-names2]
lint: passed (31 Python files)
format: passed (31 Python files)
types: passed (31 Python files)
tests: couldn't check: pytest can't start: [Errno 2] No such file or directory: '<scratch>/test_a_tool_that_cannot_start_2/copy/.venv/bin/pytest'
areas: passed (31 files of code)
all checks: couldn't check: tests
make: *** [check] Error 3

## test_a_file_that_pyright_passes_over_is_couldnt_check
lint: passed (32 Python files)
format: passed (32 Python files)
types: couldn't check (31 Python files): pyright analyzed 31 of 32 files
tests: passed (106 tests collected)
areas: passed (32 files of code)
all checks: couldn't check: types
make: *** [check] Error 3

## test_a_setting_cannot_leave_a_file_out_of_lint_or_format[]
lint: failed (32 Python files): src/sds/verify/part.py:1 I001 Import block is un-sorted or un-formatted; src/sds/verify/part.py:1 F401 `os` imported but unused
format: failed (32 Python files): src/sds/verify/part.py:2 unformatted File would be reformatted
types: passed (32 Python files)
tests: passed (106 tests collected)
areas: passed (32 files of code)
all checks: failed: lint, format
make: *** [check] Error 1

## test_a_setting_cannot_leave_a_file_out_of_lint_or_format[force-exclude = true\n]
lint: failed (32 Python files): src/sds/verify/part.py:1 I001 Import block is un-sorted or un-formatted; src/sds/verify/part.py:1 F401 `os` imported but unused
format: failed (32 Python files): src/sds/verify/part.py:2 unformatted File would be reformatted
types: passed (32 Python files)
tests: passed (106 tests collected)
areas: passed (32 files of code)
all checks: failed: lint, format
make: *** [check] Error 1

## test_zero_tests_collected_is_couldnt_check
lint: passed (24 Python files)
format: passed (24 Python files)
types: passed (24 Python files)
tests: couldn't check: 0 tests collected
areas: passed (24 files of code)
all checks: couldn't check: tests
make: *** [check] Error 3

## test_a_check_that_raises_an_error_is_couldnt_check
lint: passed (31 Python files)
format: passed (31 Python files)
types: passed (31 Python files)
tests: passed (106 tests collected)
areas: couldn't check: PermissionError: [Errno 13] Permission denied: '<scratch>/test_a_check_that_raises_an_er0/copy/.nox'
all checks: couldn't check: areas
make: *** [check] Error 3

## test_a_runner_that_stops_is_couldnt_check[raise RuntimeError\n]
all checks: couldn't check: the runner stopped with exit code 1
Traceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File "<scratch>/test_a_runner_that_stops_is_co0/copy/src/sds/checks/own_checks.py", line 1, in <module>
    raise RuntimeError
RuntimeError
make: *** [check] Error 3

## test_a_runner_that_stops_is_couldnt_check[]
all checks: couldn't check: the runner stopped with exit code 0
make: *** [check] Error 3

## test_a_runner_that_stops_is_couldnt_check[import sys\n\nsys.exit(0)\n]
all checks: couldn't check: the runner stopped with exit code 0
make: *** [check] Error 3

## test_a_filter_from_the_caller_is_couldnt_check[--ignore=tests/checks/test_result.py]
lint: passed (31 Python files)
format: passed (31 Python files)
types: passed (31 Python files)
tests: couldn't check (90 tests collected): no test in tests/checks/test_result.py was collected
areas: passed (31 files of code)
all checks: couldn't check: tests
make: *** [check] Error 3

## test_a_filter_from_the_caller_is_couldnt_check[-k combine]
lint: passed (31 Python files)
format: passed (31 Python files)
types: passed (31 Python files)
tests: couldn't check (106 tests collected): tests/checks/test_area_check.py::test_a_tree_with_only_areas_is_passed was collected and didn't run; tests/checks/test_area_check.py::test_a_file_outside_the_areas_is_failed_and_named[tool.py] was collected and didn't run; tests/checks/test_area_check.py::test_a_file_outside_the_areas
areas: passed (31 files of code)
all checks: couldn't check: tests
make: *** [check] Error 3

## test_a_venv_from_another_checkout_is_couldnt_check
lint: couldn't check: the .venv holds another copy of sds: <worktree>/src/sds/__init__.py
format: couldn't check: the .venv holds another copy of sds: <worktree>/src/sds/__init__.py
types: couldn't check: the .venv holds another copy of sds: <worktree>/src/sds/__init__.py
tests: couldn't check: the .venv holds another copy of sds: <worktree>/src/sds/__init__.py
areas: couldn't check: the .venv holds another copy of sds: <worktree>/src/sds/__init__.py
all checks: couldn't check: lint, format, types, tests, areas
make: *** [check] Error 3

## test_making_a_copy_leaves_the_worktree_unchanged
PASSED

## test_a_copy_leaves_out_only_the_proofs
PASSED

```
