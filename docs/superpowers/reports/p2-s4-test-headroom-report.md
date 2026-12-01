Outcome: done

# Report: where the tests check's time goes, and why it stays

Branch `hq/p2-s4-test-headroom`, from `e150a4b`. This change adds this report and nothing else: no
code, test, setting, dependency, or workflow changes.

## What I built

I measured the tests check on main and found no cut that meets the handoff's target without a cost
HQ wouldn't take. I asked HQ (`p2-s4-test-headroom-question.md`, not committed), and HQ chose option
3. It made no change to the tests check, its plugin, the workflow, or the dependencies, and it
withdrew the 6-minute target. HQ's reasons:

- CI's job times on main and the PRs run from 6:30 to 10:48 for trees of nearly the same size, so
  the growth was mostly the runners' spread.
- 10 minutes is half the 1,200-second limit.
- xdist would add a second code path that decides the tests check's answer, for a cut that can't be
  promised.

This report records the measurements, so that the next session that reaches for `pytest-xdist`
starts from them.

## Measurements

### Where the time goes, on main

I ran `pytest --durations=0` on `e150a4b` (2,511 collected; 1 failed, the recorded failure; 2,510
passed) in two places:

- **macOS, locally**, with PostgreSQL 16 on `localhost` and the database `sds_test_hq_w_376`.
- **A Linux container** (`python:3.12-slim`, 4 CPUs, an ordinary user), with the tree extracted
  into the container's own file system and its own `uv sync`.

| | macOS | Linux, 4 CPUs |
|---|---|---|
| Wall clock | 361 s | 187 s |
| Sum of the phases pytest lists | 357.2 s (592 phases) | 184.6 s |
| Call / setup / teardown | 295.9 / 25.5 / 35.8 s | 163.7 / 14.1 / 6.8 s |
| `test_make_check.py`: call / setup / teardown | 277.6 / 20.9 / 35.1 s | 147.6 / 11.7 / 5.8 s |

Totals per test directory:

| Directory | macOS | Linux |
|---|---|---|
| `tests/checks` | 347.0 s (333.6 in `test_make_check.py`) | 173.8 s (165.1 in `test_make_check.py`) |
| `tests/record` | 10.2 s | 10.7 s |
| `tests/orchestrator` | 0.1 s | 0.1 s |
| `tests/identity_and_secrets`, `tests/instance`, `tests/members_and_directives`, `tests/modules` | under 0.05 s | under 0.05 s |

The files that took the most time, after `test_make_check.py`:

| File | macOS | Linux |
|---|---|---|
| `tests/checks/test_pytest_check.py` | 6.2 s | 6.4 s |
| `tests/checks/test_secrets_check.py` | 4.8 s | 1.3 s |
| `tests/record/test_rule_29.py` | 3.7 s | 4.1 s |
| `tests/record/test_the_conveyor_on_the_record.py` | 1.8 s | 2.7 s |
| `tests/record/test_adding_at_once.py` | 1.7 s | — |
| `tests/checks/test_tool.py` | 1.1 s | 1.0 s |

The top 30 phases on macOS are all calls in `tests/checks/test_make_check.py`:

| # | Seconds | Test |
|---|---|---|
| 1 | 32.35 | `test_the_clean_tree_is_passed` |
| 2 | 4.48 | `test_format_is_failed` |
| 3 | 4.46 | `test_a_secret_shape_in_the_history_is_failed_and_names_the_commit` |
| 4 | 4.46 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[skipped]` |
| 5 | 4.46 | `test_a_failing_test_is_failed` |
| 6 | 4.44 | `test_a_filter_that_leaves_out_a_listed_test_is_couldnt_check` |
| 7 | 4.43 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[not collected]` |
| 8 | 4.42 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[teardown error]` |
| 9 | 4.40 | `test_an_exception_excuses_its_phrase` |
| 10 | 4.40 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[setup error]` |
| 11 | 4.38 | `test_a_file_that_isnt_text_is_couldnt_check` |
| 12 | 4.38 | `test_a_word_that_only_holds_a_listed_one_is_passed` |
| 13 | 4.38 | `test_types_is_failed` |
| 14 | 4.36 | `test_a_secret_shape_in_a_file_is_failed_and_named` |
| 15 | 4.36 | `test_a_dead_exception_is_failed` |
| 16 | 4.36 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[strict expected failure that passes]` |
| 17 | 4.36 | `test_an_expected_failure_is_failed_and_named` |
| 18 | 4.35 | `test_a_file_that_cant_be_opened_is_couldnt_check` |
| 19 | 4.35 | `test_a_file_outside_the_areas_is_failed` |
| 20 | 4.34 | `test_a_missing_or_empty_list_of_words_is_couldnt_check[None]` |
| 21 | 4.34 | `test_a_filter_from_the_caller_is_couldnt_check[--ignore=tests/checks/test_result.py]` |
| 22 | 4.32 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[expected failure]` |
| 23 | 4.31 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[failure and teardown error]` |
| 24 | 4.29 | `test_a_file_that_pyright_passes_over_is_couldnt_check` |
| 25 | 4.28 | `test_a_missing_or_empty_list_of_words_is_couldnt_check[{"words": []}\n]` |
| 26 | 4.28 | `test_a_listed_rule_test_that_isnt_a_clean_failure_blocks[passes]` |
| 27 | 4.27 | `test_a_setting_cannot_leave_a_file_out_of_lint_or_format[force-exclude = true\n]` |
| 28 | 4.27 | `test_lint_is_failed` |
| 29 | 4.25 | `test_a_missing_or_empty_list_of_words_is_couldnt_check[]` |
| 30 | 4.25 | `test_a_setting_cannot_leave_a_file_out_of_lint_or_format[]` |

On Linux the same proofs take 2.1 to 2.2 seconds each, and the clean tree's proof takes 25.45.

### Compared with #14's report

- **Per proof, the time hasn't grown.** #14 measured about 4.3 seconds a proof on macOS after its
  cut (300 s for 68 proofs), and a proof takes about 4.3 seconds today.
- **The count grew.** There were 68 proofs and are now 70, and the other tests went from 2,308 to
  2,441. The clean tree's proof runs all of them, and took 24.2 s then against 32.4 s now on macOS.
- **The secrets check isn't the cause.** It takes 0.04 s in a cut-down copy on Linux and 0.09 s on
  macOS. On the full tree in CI it takes 0.09 s (run 46614289260, between its `words` and
  `secrets` lines). The handoff's lead is refuted.
- **CI's spread hides the rest.** The same tree took 7:52 in one run and 9:59 in another, and #14
  saw 6:01 to 9:18 on one tree.

### One nested `make check`, check by check

These figures are for a cut-down copy on Linux, timed with bash's `time` and one check at a time:

| Part | Wall clock | CPU (user + sys) |
|---|---|---|
| `make check` in all | 2.12 s | 3.59 s |
| types (pyright alone) | 1.51 s | 2.97 s |
| tests (the nested pytest alone) | 0.23 s | 0.19 s |
| words | 0.13 s | — |
| secrets | 0.04 s | — |
| lint, format, areas | 0.01 s or less each | — |

A copy's setup, with its first `uv sync`, took 0.17 to 0.19 s. Its teardown took about 0.08 s.

Pyright is 83% of a proof's CPU. It reports 97 files checked and 376 parsed and bound, with 0.8 s
in its check phase. Its node process keeps about two cores busy.

On macOS, a fresh copy's first `make check` took 4.1 s and its second 2.3 s. With `-B`, so that no
bytecode is written, a fresh copy's first import of pytest, SQLAlchemy, psycopg, and Alembic took
2.10 s and its second 0.64 s. So most of macOS's first-run cost is the first read of the new
`.venv`'s files, not compiling. On Linux the gap is 0.2 s. `uv sync --compile-bytecode` saved
macOS 0.15 s a proof and added 0.4 s to setup. **Measure the tests' time on Linux, not macOS.**

### Why serial fixes stop at about 18%

The most a serial fix can save is everything in a proof but pyright, plus the copies' setup and
teardown. What's left on Linux:

- the clean tree's proof, 25.5 s
- 69 runs of pyright, about 104 s
- the rest of the suite, 22 s

That's 152 of 187 s, a cut of at most 18%. The withdrawn target needed about 40%.

Pyright's work can't shrink much in a cut-down copy. The copy has to keep
`tests/orchestrator/test_rule_2.py`, because the list of recorded failures names it, and that area's
`conftest.py` imports the orchestrator and the record. Pyright over `src/sds/orchestrator`,
`src/sds/record`, and `tests/orchestrator` alone takes 1.94 of its 2.94 CPU seconds. Leaving out
every other source area would save under 1 CPU second a proof, and the copy would no longer be the
tree.

### The runner, and parallel runs

The repository is private, so its `ubuntu-24.04` runner has 2 CPUs and 8 GB; a public one has 4
CPUs and 16 GB. GitHub's pages describe its larger runners only for organizations, on Team or
Enterprise Cloud, and AlobarQuest is a personal account.

I put `pytest-xdist` in the container's `.venv` only, pinned the container to 2 cores and then 4
(`--cpuset-cpus`), and ran bare pytest without the tests check's plugin:

| Cores | Run | Seconds | Ratio to serial |
|---|---|---|---|
| 2 | the whole suite, serial | 201; 213 a second time | — |
| 2 | the whole suite, `-n 2` (load) | 191 | 0.95 |
| 2 | the whole suite, `-n 3` (load) | 190 | 0.95 |
| 2 | the whole suite, `-n 2 --dist worksteal` | 145 | 0.72 |
| 2 | `test_make_check.py` only: serial, then `-n 2` | 177, then 132 | 0.75 |
| 4 | the whole suite, serial | 204 | — |
| 4 | the whole suite, `-n 2 --dist worksteal` | 117 | 0.57 |
| 4 | the whole suite, `-n 4 --dist worksteal` | 88 | 0.43 |
| 4 | `test_make_check.py` only: serial, `-n 2`, `-n 4` | 166, 96, 76 | 0.58, 0.46 |

The default `load` distribution gains almost nothing on 2 cores. Only work stealing helps.

**The 2-core floor.** The serial suite used 269 CPU seconds (239 user and 30 sys, in 213 s). On 2
cores that's at least 134.5 s, whatever the workers: 0.63 of serial time. A CI run of 600 s would
need 0.60 to reach 6 minutes, so no worker count gets it there. Its floor is about 6.3 minutes.

Applying the container's 0.72 to CI's 472 to 600 s gives 5.7 to 7.2 minutes. That's an estimate:
a runner's 2 vCPUs can be two threads of one core, so the ratio is probably optimistic for CI. On 4
cores, 0.43 gives about 3.4 to 4.3 minutes. HQ records a 4-core runner as a lever for the Warden,
not a request.

### The report plugin under xdist

I ran `sds.checks.pytest_report` over `tests/checks/test_result.py` serially and with `-n 2`, and
compared the two report files:

| Key | Serial | `-n 2` | Same |
|---|---|---|---|
| `collected` | 16 | 0 | no |
| `collection_errors` | 0 | 0 | yes |
| `outcomes` | 16 | 16 | yes |
| `details` | 0 | 0 | yes |

**Under xdist, the unchanged tests check answers couldn't check (0 tests collected).** The plugin's
`pytest_itemcollected` and its `pytest_runtest_teardown`, which marks an expected failure, run in the
workers, and the controller doesn't see them. The controller's `pytest_runtest_logreport` does see
each outcome. Running xdist would take, as a minimum:

- the collected tests from `pytest_xdist_node_collection_finished`
- the expected-failure mark carried on the teardown report
- only the controller writing the report file
- proofs of that path in `tests/checks/test_pytest_check.py`, because the proofs' nested runs stay
  serial and never drive it
- a switch that is a fact of the tree, not a variable, so that no copy starts workers

## Tests and checks run

- `pytest --durations=0` on main, on macOS and in the Linux container: 2,511 collected, 1 failed
  (the recorded failure), 2,510 passed.
- The timings in the preceding sections.
- `make check` on this branch, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_376`: it ended
  `all checks: passed`.
- `code-standards risk` and `/code-review`: not run, because there's no code in the diff. The diff is
  this one Markdown file, which `make check`'s words and secrets checks examine.

Before and after: the tests check is unchanged, so the collected count stays 2,511 and its time stays
what main's is. No test is lost.

## Files changed

- `docs/superpowers/reports/p2-s4-test-headroom-report.md`: this report.

## Self-review

- Every figure here is a measurement I ran, except the CI estimates, which say what they assume.
- The question file stays in the worktree, uncommitted, because HQ asked me to commit only this
  report.
- **Cleanup:** before ending, I removed the OrbStack container `w376`, its image `sds-w376`,
  `/tmp/w376` (the scripts and duration logs), and my test database `sds_test_hq_w_376`.

## Concerns

- **The handoff's citation.** Item 4 cites "the README's database-name rule", and `README.md` has
  none. The rule is in `tests/record/conftest.py`. Each run's `Server` makes its databases and roles
  under a prefix of its own, `<database>_<8 random hex digits>`. Under xdist each worker would be its
  own process with its own `Server`, and so its own databases.
- **The time still grows** by about 2 s on Linux (about 7 s in CI) for each new proof, and by the
  clean tree's proof's share of each new test.
- **No standard covers a test-time budget.** The handoff's Standards section names none, and none
  was needed for a report.

## Rules followed

| Rule | How |
|---|---|
| 5 | Not applicable: no stage flow is touched. |
| 6 | Not applicable: no stage or record. |
| 21 | Served: the tests check stays at about half its 1,200-second limit, and the limit is unchanged. |
| 30 | Not applicable: nothing from outside SDS is read by the code. |
| 9 | Respected: no check or test changed, so `make check` checks what it checked. |
| 10 | Not applicable: no acceptance changes. |
| 16 | Not applicable: no step done by hand. |
| 27 | Not applicable: no release. |
| 34 | Respected: nothing changes what Verify checks. |
| 11 | Not applicable: no record entry. |
| 28 | Not applicable: no record. |
| 23 | Respected: no secret is used or written. The local database address has no password and isn't in a tracked file. |
| 35 | Not applicable: no lane or stop. |

No rule's test was written or changed.

## Standards followed

| Standard | How |
|---|---|
| Code Brain 4 (BLOCK) | Not applicable: no code. |
| Code Brain 5 (BLOCK) | Nothing logged. |
| Code Brain 3 (BLOCK) | No logging added. |
| Code Brain 6 (WARN) | No `print()` added. |
| Code Brain 68 (WARN) | Not applicable: no predicate. |
| uv pin rule | Not applicable: `pyproject.toml` and `uv.lock` are unchanged. xdist was installed only in a throwaway container. |
| Infra Brain 211 (BLOCK) | The PR targets `main`. |
| Infra Brain 2, 591, 592, 593 (BLOCK) | No secret, `.env` file, or BWS token in a tracked file or in history. |
| `STANDARDS.md` (testing) | No test is changed, skipped, or marked. |
| Build quality 2 | Kept: HQ declined the second code path that would decide the tests check's answer. |
| Build quality 7 | `README.md` and the docstrings still say what the code does, because the code is unchanged. |
