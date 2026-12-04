Outcome: done

# Report: the tests check finishes well inside its limit again (second cut)

PR: AlobarQuest/sds#58 (branch `hq/p2-s4-test-time-2`), against `main`, not merged.

## What I built

Pyright took about 2.4 s of each nested `make check`'s 3.2 s in a cut-down copy, and 60 proofs reach
it. Serial fixes outside pyright couldn't reach the target, so I asked HQ twice, as the following
section describes. HQ amended items 2 and 6 of the handoff: the 57 proofs whose `types` answer doesn't
depend on real pyright may answer it from a stand-in in their copy's `.venv`. HQ accepted the loss
that comes with it.

## The questions to HQ

**The first question** gave the measurements in the following section and these options, with
estimated CI times:

- **Cheaper copies, serially:** about 14.8 minutes.
- **Leaving source areas out of the copies:** it saves nothing. The proofs' source areas import nearly
  all of `src/`, and the areas check fails without the rest.
- **`pytest-xdist` with `--dist worksteal -n 2`:** about 10.8 minutes. In the container, bare pytest
  without the tests check's report plugin, over 5,073 tests, ran in 220 s against 312 s serial (0.71;
  #20 measured 0.72). xdist refused the whole tree: `tests/modules/bitwarden/test_store.py` builds two
  test IDs from random UUIDs, so the workers collected different tests. I left that file out to
  measure.
- **Dropping the clean tree's proof:** it repeats the whole suite, about 100 s in CI; item 6 keeps it.
- **A 4-CPU runner with xdist:** about 6.5 minutes. That's the Warden's lever.
- **No change, with a new revisit line.**

HQ declined the source cut, xdist, and dropping the clean tree's proof. It held the cheaper copies,
and it didn't accept no change. It noted that my ceiling counted the 60 proofs' pyright as out of
reach.

**The second question** (`p2-s4-test-time-2-question-answered.md`, uncommitted) classified the 72
proof calls. Every proof that calls `assert_answers` asserts all eight answers, `types` included, so
the question was whether its `types` answer would differ if pyright weren't real:

| Group | Calls | Depends on pyright running |
|---|---|---|
| No nested `make check` (they read the archive) | 4 | no |
| `make check` stops before any check: no `.venv`, the runner stops | 4 | no |
| The proof removes or replaces `.venv/bin/pyright` | 2 | no |
| Every check is couldn't check first: a `.venv` from another checkout | 1 | no |
| The clean tree's proof | 1 | yes |
| Asserts `types: failed` or `types: couldn't check` from pyright's own report | 2 | yes |
| Asserts `types: passed` where pyright meets an unreadable directory | 1 | yes |
| Asserts `types: passed`, with a change that's valid Python or isn't Python | 57 | no |

The 4 that depend on it are `test_the_clean_tree_is_passed`, `test_types_is_failed`,
`test_a_file_that_pyright_passes_over_is_couldnt_check`, and
`test_a_check_that_raises_an_error_is_couldnt_check`. A stand-in in 57 proofs ran the suite in 141 s
against 312 s in the container. HQ approved it as an opt-in fixture, with the conditions this report
answers.

The change, all in `tests/checks/test_make_check.py`:

- **`STAND_IN`** is the text of an executable Python script. It prints pyright's passing report,
  `{"summary": {"filesAnalyzed": N}, "generalDiagnostics": []}`, and exits 0. It counts `N` by
  calling the types check's own `_python_files` from the copy's code, so the count has one home and
  isn't a second copy of it. Its shebang is the copy's `.venv/bin/python -I`.
- **`stand_in_copy`** is a fixture that takes `copy`, then unlinks `.venv/bin/pyright` and writes the
  stand-in there. It unlinks first because uv can hard-link a tool to its cache. Its docstring says
  why the opt-in exists, and that a proof whose `types` answer matters must take `copy`.
- **Real pyright is the default.** `copy` and `whole_copy` are unchanged. The stand-in is an opt-in
  each proof takes by name, so a forgotten opt-in costs seconds, not a proof's strength.
- **53 proof calls (30 functions) take `stand_in_copy`.** That's HQ's 57 less 4: the `[ruff]` and
  `[pytest]` cases of `test_a_missing_tool_is_couldnt_check` and
  `test_a_tool_that_cannot_start_is_couldnt_check`. Those two functions are parametrized with their
  `[pyright]` cases, which handle the tool themselves, so the whole function stays on `copy`. It
  costs about 10 s in the container and keeps each function on one fixture.
- **On real pyright:** the clean tree's proof, `test_types_is_failed`,
  `test_a_file_that_pyright_passes_over_is_couldnt_check`, `test_a_check_that_raises_an_error_is_couldnt_check`,
  the 6 tool proofs, `test_no_venv_is_couldnt_check`, the 3 runner proofs, and
  `test_a_venv_from_another_checkout_is_couldnt_check`.
- The module docstring names the opt-in. `README.md`'s paragraph on the proofs says how they run.

The stand-in involves no setting, variable, hook, or caller's argument of `make check`. `run_tool`
runs `<root>/.venv/bin/pyright`, the path it always runs, and the stand-in exists only in the copies'
`.venv`, which `uv sync` makes and git ignores. Nothing in `src/sds/checks/`, the `Makefile`,
`pyproject.toml`, `uv.lock`, or the workflow changed. Every proof still drives the real `make check`.

## Measurement on main (item 1)

`pytest --durations=0` on `ede0d02` in a Linux container: `python:3.12-slim`, pinned to 2 CPUs like
the private runner, 8 GB, its own PostgreSQL 16 with `fsync=off`, an ordinary user, the tree from
`git archive` with its own `uv sync --frozen`. It took 312 s; 5,117 passed. The list of recorded
failures is empty. Pytest lists 721 phases at 0.005 s or more, adding up to 305.4 s: call 273.4,
setup 21.9, teardown 10.1.

| Directory | Seconds |
|---|---|
| `tests/checks/test_make_check.py` | 283.30 (call 252.9, setup 20.6, teardown 9.8) |
| `tests/checks`, its other files | 14.66 (9.9 of them `test_pytest_check.py`) |
| `tests/record` | 5.74 |
| `tests/modules` | 0.59 |
| `tests/decide`, `tests/verify` | 0.25 each |
| `tests/orchestrator` | 0.21 |
| `tests/instance` | 0.16 |
| `tests/intake` | 0.12 |
| `tests/identity_and_secrets` | 0.10 |
| `tests/propose`, `tests/members_and_directives` | no phase at 0.005 s or more |

The top 30 phases, all calls in `tests/checks/test_make_check.py`:

| # | Seconds | Test |
|---|---|---|
| 1 | 33.94 | `test_the_clean_tree_is_passed` |
| 2 | 6.03 | `test_a_listed_word_is_failed_and_named[string]` |
| 3 | 4.63 | `test_a_listed_word_is_failed_and_named[file]` |
| 4 | 4.16 | `test_a_filter_from_the_caller_is_couldnt_check[--ignore=tests/checks/test_result.py]` |
| 5 | 3.96 | `test_a_filter_from_the_caller_is_couldnt_check[-k combine]` |
| 6 | 3.95 | `test_an_unlisted_failing_rule_test_is_failed` |
| 7 | 3.85 | `test_lint_is_failed` |
| 8 | 3.84 | `test_types_is_failed` |
| 9 | 3.80 | `test_a_listed_rule_test_that_fails_in_its_call_is_a_recorded_failure[finding = "ORCH-070"-finding ORCH-070]` |
| 10 | 3.75 | `test_a_file_that_cant_be_opened_is_couldnt_check` |
| 11 | 3.74 | `test_a_setting_cannot_leave_a_file_out_of_lint_or_format[]` |
| 12 | 3.74 | `test_a_secret_shape_in_a_file_is_failed_and_named` |
| 13 | 3.70 | `test_format_is_failed` |
| 14 | 3.69 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[strict expected failure that passes]` |
| 15 | 3.69 | `test_a_hook_cannot_pass_a_failure_off_as_a_listed_one` |
| 16 | 3.68 | `test_a_secret_shape_in_the_history_is_failed_and_names_the_commit` |
| 17 | 3.66 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[setup error]` |
| 18 | 3.66 | `test_a_listed_rule_test_that_fails_in_its_call_is_a_recorded_failure[step = 4\narea = "Verify"-step 4, at Verify]` |
| 19 | 3.64 | `test_a_setting_cannot_turn_a_marked_test_into_a_recorded_failure` |
| 20 | 3.64 | `test_a_listed_word_is_failed_and_named[directory]` |
| 21 | 3.63 | `test_a_variable_cannot_turn_a_marked_test_into_a_recorded_failure` |
| 22 | 3.63 | `test_a_missing_tool_is_couldnt_check[ruff-names0]` |
| 23 | 3.63 | `test_a_listed_rule_test_below_its_area_is_judged_as_one_at_its_top` |
| 24 | 3.63 | `test_a_dead_exception_is_failed` |
| 25 | 3.62 | `test_a_file_outside_the_areas_is_failed` |
| 26 | 3.61 | `test_a_listed_word_is_failed_and_named[docstring]` |
| 27 | 3.60 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[passes]` |
| 28 | 3.60 | `test_a_file_that_isnt_text_is_couldnt_check` |
| 29 | 3.59 | `test_a_secret_files_pattern_left_out_of_gitignore_is_failed_and_named` |
| 30 | 3.58 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[not collected]` |

One nested `make check` in a cut-down copy took 3.2 s wall and 4.8 CPU seconds. Pyright, with the
check's own `--outputjson --pythonpath`, took 2.3 to 2.6 s and 4.3 CPU seconds: 145 files checked,
671 parsed and bound. The nested pytest took 0.28 s, words 0.30, secrets 0.09, and the others 0.04
or less each. Setup took 0.30 s a proof (0.21 of it `uv sync`) and teardown 0.14.

**Against #20's split** (2,511 tests on 4 CPUs; I compare shares and CPU seconds):

- The other tests didn't cause the growth. Everything outside `test_make_check.py` took about 22 s
  then and about 22 s now, though the count doubled.
- Each proof got dearer: pyright in a copy went from 97 files and 2.97 CPU seconds to 145 files and
  4.3, because `src/` grew, and from 83% to 90% of a proof's CPU. Words went from 0.13 to 0.30 s.
- There are 72 proof calls against 70. The clean tree's proof is 11% of the run.

## Tests and checks run

### Wall-clock time of the tests check, and collected tests

| Where | Before (`ede0d02`) | After |
|---|---|---|
| Linux container, 2 CPUs, the suite | 312 s, 5,117 collected | 157 s, 5,117 collected (`d869e64`) |
| macOS, `make check` | — | 334 s, 5,117 collected (`d869e64`) |
| macOS, `test_make_check.py` alone | — | 254 s, 72 passed |

macOS's time isn't comparable with Linux's (#20 says why), so I give no macOS before.

In CI, the tests check's time runs from the `types` line's timestamp to the `tests` line's. The outer
`types` time, from the `format` line to the `types` line, shows how fast the runner was:

| Run | Tree | Outer types | Tests check | Job | Collected |
|---|---|---|---|---|---|
| 47313798044 (#57, before) | `Merge 69bb231 into 35a2668` | 16.8 s | 910 s (15:10) | 15:52 | 5,117 |
| 47317053746 (main, before) | `ede0d02` | 9.7 s | 545 s (9:05) | 9:54 | 5,117 |
| 47323539826 attempt 1 (after) | `412cc4a`, `Merge d869e64 into ede0d02` | 9.0 s | 253 s (4:13) | 4:50 | 5,117 |
| 47323539826 attempt 2 (after) | the same merge, rerun | 15.5 s | 389 s (6:29) | 7:10 | 5,117 |
| 47326103260 (after, with this report) | `ae52f1c` merged with `ede0d02` | 10.0 s | 245 s (4:05) | 4:47 | 5,117 |

On a fast runner (outer types about 9 to 10 s), 545 s became 253 s. On a slow one (about 16 s), 910 s
became 389 s. Both runs are inside the 10-minute target. Main didn't move while I worked, so the PR's
merge with main is `ede0d02` plus this change. No test is lost: 5,117 collected before and after,
`test_make_check.py` 72.

### `make check` on the merged tree

Locally on `d869e64` (the merge with an unmoved main is the same tree), with `SDS_TEST_DATABASE`
naming `sds_test_hq_w_419`:

```text
lint: passed (350 Python files)
format: passed (350 Python files)
types: passed (350 Python files)
tests: passed (5117 tests collected, 5117 passed: ...)
recorded failures: 0 failed
areas: passed (351 files of code)
words: passed (359 files)
secrets: passed (424 files, and 770 versions of files and 87 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

Both CI attempts on the merge ended `all checks: passed` with `recorded failures: 0 failed`.

### Mutations

I ran each in the Linux container on a copy of the changed tree, and restored the file after each.

1. **The stand-in answers `types: failed`** (one error diagnostic, exit 1). 53 failed and 19 passed:
   exactly the 53 opt-in calls fail, each on `{'types': 'failed'} != {'types': 'passed'}`.
2. **The stand-in's count is one short** (`len(_python_files(...)) - 1`). 53 failed and 19 passed:
   each opt-in call fails on `{'types': "couldn't check"} != {'types': 'passed'}`, because pyright's
   count then falls short of the files on disk.
3. **The stand-in as the silent default** (installed by `copy` and `whole_copy` too). 2 failed and 70
   passed. This answers HQ's point 2 about the 4 real-pyright proofs:
   - `test_types_is_failed` fails under the stand-in.
   - `test_a_file_that_pyright_passes_over_is_couldnt_check` fails under the stand-in.
   - `test_a_check_that_raises_an_error_is_couldnt_check` passes under it, as HQ expected: it asserts
     `types: passed`.
   - `test_the_clean_tree_is_passed` passes under it.

   So moving the last two onto the stand-in isn't caught by a machine. All 4 stay on real pyright.
4. **The 4 real-pyright proofs keep real pyright.** A temporary line printed the first line holding
   `import` in each copy's `.venv/bin/pyright` before `make check`. I ran the 4 proofs and
   `test_lint_is_failed`, and matched the 5 printed lines to the proofs by their order in the file:
   - The clean tree's proof, `test_types_is_failed`,
     `test_a_file_that_pyright_passes_over_is_couldnt_check`, and
     `test_a_check_that_raises_an_error_is_couldnt_check` printed `import sys`. That's the first
     import line of uv's script for real pyright, whose next line is `from pyright.cli import
     entrypoint`. The stand-in has no `import sys`.
   - `test_lint_is_failed`, an opt-in proof, printed `import json`, the stand-in's first import line.

### Reviews

- `uv run --project ~/Developer/code-standards code-standards risk --repo .`: `normal`, so
  `vendor-review` didn't run.
- `/code-review` (medium) gave three nits. I took none; Self-review gives the reasons.

## Files changed

- `tests/checks/test_make_check.py`: `STAND_IN`, the `stand_in_copy` fixture, 30 proof functions moved
  onto it, and the module docstring.
- `README.md`: one sentence in the paragraph on how the proofs run.
- `docs/superpowers/reports/p2-s4-test-time-2-report.md`: this report.

`docs/superpowers/reports/p2-s4-test-time-2-question-answered.md` is HQ's copy of my second question.
I left it uncommitted, as #20 did with its question. The section on the questions gives what this
report relies on from both.

## Self-review

- **Assertions are unchanged.** In the 30 moved functions, only the fixture's name changed (`copy`
  became `stand_in_copy` in the signature and body). No assertion changed, and no rule test changed.
- **The stand-in's count is the check's own.** It imports `_python_files`, a private name, from the
  copy's `sds.checks.static_checks`, so the folders (`src/sds` and `tests`, from `area_check.py`'s
  `SOURCE` and `TESTS`) and suffixes have one home. If that function is renamed, the 53 proofs fail
  together and loudly. That's the cost of not copying it.
- **Review nits I didn't take:**
  - *The shebang's length.* The shebang names the copy's absolute interpreter path, and Linux caps a
    shebang near 127 characters. Pytest caps each test directory name at 30 characters, so the path
    stays near 80. The real tools' scripts that uv writes use the same form, and a failure would fail
    the 53 proofs, not pass them.
  - *The private import.* HQ's point 3 asked for one home for the count, and this is it.
  - *A type error in a proof's fixture text would pass unseen.* That's the loss HQ accepted. The clean
    tree's proof still runs real pyright over the whole tree, and the outer `make check` does too.
- **Proofs' strength (items 2 and 6, as amended):** every proof drives the real `make check` in a
  copy. The clean tree's proof runs it over the full copy with real pyright. A cut-down copy still
  collects at least one test (`cut_down` unchanged).
- **Cleanup:** I removed the containers `w419` and `w419pg`, the network `w419net`, `/tmp/w419`, the
  container's database `sds_test_hq_w_419`, and the local database of the same name. No database or
  role with that prefix is left on the local server.

## Concerns

- **The handoff's item 2 and item 6, as written, didn't allow this.** HQ amended them in its answer of
  2026-12-04 (about 11:25 UTC): the 57 proofs may answer `types` from a stand-in in their copy's
  `.venv`, and the loss is accepted. I built 53 of the 57, as described in "What I built".
- **A fixture choice that can be wrong without a machine noticing.** Mutation 3 shows that moving
  `test_a_check_that_raises_an_error_is_couldnt_check` or the clean tree's proof onto the stand-in
  would pass. The docstrings say a proof whose `types` answer matters must take `copy`.
- **CI's spread is still wide:** the same merge took 253 s and 389 s, and the same main tree took
  545 s and 910 s. The after runs are inside the target on both kinds of runner.
- **The time still grows,** more slowly. A new opt-in proof adds about 1 s in the container and about
  3 s in CI. A new real-pyright proof adds about 3.6 s and 10 to 13 s. Source growth now adds only to
  the 7 cut-down proofs that run real pyright, the clean tree's proof, and the outer types check.
- The handoff's Standards section names no rule on test speed or fixtures; none was needed.

## Follow-ups

HQ asked me to record these, not to do them:

- **Cheaper copies.** Extract and commit the cut-down copy once per module, and copy it per proof.
  Each copy's `uv sync` stays per copy, because the editable install names the copy's path. It saves
  about 6 s in the container and about 20 s in CI.
- **uv's link mode in the copies.** Each copy's `uv sync` runs with `--quiet`, which hides uv's
  warning if it falls back to copying. With `UV_LINK_MODE=copy`, a copy's sync took 635 ms rather
  than 209 ms in the container. CI's logs show no fallback on the outer sync, and can't show one for
  the copies.
- **Random test IDs.** `tests/modules/bitwarden/test_store.py` puts `uuid.uuid4()` into two
  parameters of `test_a_bad_part_is_refused_by_naming_it`, so two IDs change from run to run.
  `make check` isn't affected, but `pytest-xdist` refuses such a tree, and pytest's last-failed cache
  or a `--deselect` by ID can't name them.

## Rules followed

| Rule | How |
|---|---|
| 5 | Not applicable: no stage flow is touched. This changes the checks foundation's own tests. |
| 6 | Not applicable: no stage or record. |
| 21 | Served: the tests check took about a fifth to a third of its 1,200-second limit in CI (253 s and 389 s), so a merge isn't refused on time. The limit is unchanged. |
| 30 | Not applicable: nothing from outside SDS is read. |
| 9 | Served: `make check` still checks that nothing broke. The clean tree's proof still runs every test with real pyright, and each answer the proofs assert is unchanged. |
| 10 | Not applicable: no acceptance changes. The Verify check's answers are unchanged. |
| 16 | Not applicable: no step done by hand. |
| 27 | Not applicable: no release. |
| 34 | Respected: the stand-in is in the proofs' copies only. What `make check` runs and how it answers are unchanged. |
| 11 | Not applicable: no record entry. |
| 28 | Not applicable: no record. The record's tests are untouched. |
| 23 | Respected: no secret. The local database address has no password and isn't in a tracked file. |
| 35 | Not applicable: no lane or stop. |

No rule's test was written or changed.

## Standards followed

| Standard | How |
|---|---|
| Code Brain 4 (BLOCK) | No exception is caught. |
| Code Brain 5 (BLOCK) | Nothing logged. |
| Code Brain 3 (BLOCK) | No logging added. |
| uv pin rule | Not applicable: no dependency changed. `pyproject.toml` and `uv.lock` are untouched; xdist was measured in a throwaway container only. |
| Infra Brain 211 (BLOCK) | The PR targets `main`. |
| Infra Brain 2, 591, 592, 593 (BLOCK) | No secret, `.env` file, or BWS token in a tracked file or in history. |
| `STANDARDS.md` (testing) | The tests prove behavior, and the mutations show the stand-in, its count, and the real-pyright proofs are each checked. No test is skipped or marked. |

## Build qualities

| Quality | How |
|---|---|
| 1. Every fact has one home | The stand-in's count is the types check's own `_python_files`, not a copy. |
| 2. Couldn't check isn't fine | Unchanged answers. Mutation 2 shows a short count gives couldn't check, and the proofs fail. |
| 3. One part does one job | `stand_in_copy` does one thing on top of `copy`. |
| 4. Parts talk through a stated contract | The stand-in answers the report shape the types check reads; mutations 1 and 2 check it. |
| 5. Tests prove behavior, and they run | 5,117 collected and passed, locally and twice in CI. |
| 6. Nothing dead stays | No code is left unused. |
| 7. A document says what the code does | The module docstring, the fixture's docstring, and `README.md` describe the opt-in. |
| 8. A standard that matters is checked by a machine | Not applicable: no new standard. |
