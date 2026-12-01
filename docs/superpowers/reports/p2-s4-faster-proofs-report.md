Outcome: done

# Report: the `make check` proofs stop growing with every area's tests

PR: AlobarQuest/sds #9 (branch `hq/p2-s4-faster-proofs`), open against `main` and not merged. CI passed on
the merge commit `931c2b8`.

## What I built

All of the change is in `tests/checks/test_make_check.py` and one paragraph of `README.md`. Nothing in
`src/sds/checks/` changed.

1. **A proof runs only what it proves.** The module makes the whole archive as before, then a second,
   cut-down archive from it. The cut-down archive leaves out every file under `tests/<area>/` for each area
   but the checks. In an area where an entry on the list of word exceptions or of recorded failures names a
   file, it keeps that file and every file that isn't a test file, such as `conftest.py`, `__init__.py`, or a
   data file. The area's other test files are left out. Each entry then still names something that runs: a
   dead exception would fail words, and a listed test that isn't collected would give couldn't check. The
   `copy` fixture extracts the cut-down archive, so every proof except one runs in it. The module's
   docstring states the choice.
2. **Each proof still drives the real `make check`** in a copy and asserts every answer and the combined
   one. No proof's assertions changed.
3. **The whole tree is proven once.** `test_the_clean_tree_is_passed` uses a new `whole_copy` fixture, which
   extracts the whole archive. `cut_down` asserts that the cut-down archive holds a test file, and the tests
   check already answers couldn't check for 0 collected.
4. **`write_exception` appends** to `word_exceptions.toml`, with a blank line before the entry.
5. **Limits stay.** No limit, dependency, workflow, or check changed.
6. `README.md`: the sentence about how the proofs run now says that one proof runs over the whole copy and
   the others in a cut-down copy.

Two new tests prove the cut:

- `test_a_cut_down_copy_leaves_out_only_the_other_areas_tests`: it leaves out something; everything it
  leaves out is under another area's `tests/`; any other area's test file it keeps is one that a list names.
- `test_a_cut_down_copy_keeps_a_file_that_a_list_names_and_its_areas_other_files`: given a named file, the
  cut-down archive keeps exactly that file and its area's files that aren't test files, and drops the area's
  other test files.

`write_test` now calls `mkdir(..., exist_ok=True)`, because the cut-down copy can keep an empty
`tests/verify/` directory entry from the archive.

## Tests and checks run

### CI job time (the reliable numbers)

| Run | Base | Job time | Tests collected |
|---|---|---|---|
| `main` at `5039bf2` (identity and secrets merged) | | 20 min 16 s | 1,743 |
| This PR, merge commit `931c2b8` | `5039bf2` | **10 min 49 s** | 1,745 |
| `main` at `fc27a22` (#7) | | 13 min 41 s | 1,621 |
| This PR, `cff91f9` and `64bc38a` | `fc27a22` | 16 min 00 s and 16 min 31 s | 1,623 |

On the current base, the job takes about half as long. No test is lost: the two extra tests are the two new
proofs of the cut. On the older base, the PR's runs were slower than `main`'s. On that tree the other areas'
tests were quick, so cutting them saved little, and CI's run-to-run spread is wide: two runs of #7's branch
took 14 min 57 s and 19 min 33 s. Identity and secrets added about 6.5 minutes to `main`'s job. With this
change, that cost is paid once, not in every proof.

### Local `make check` (on a heavily loaded machine)

Each run is a scratch copy with its own `uv sync --frozen`. Other HQ workers were running test suites at the
same time; load averages ran from 15 to 513. Treat the local numbers as rough.

| Tree | Plain | With 200 tests that sleep 0.05 s under `tests/verify/` |
|---|---|---|
| `main` at `fc27a22` (before) | 774 s, passed, 1,621 tests | 1,203 s, **`tests: couldn't check: pytest ran past its limit of 1200 seconds`** |
| This branch on `fc27a22` (after) | 821 s, passed, 1,623 tests | 1,062 s, passed, 1,823 tests |

Before the change, the 200 sleeping tests run in every proof, about 63 runs at 10 s each, so the tests check
passes its 1,200-second limit. After the change, they run in the outer run and in the clean tree's proof
only. That adds about 20 s of sleep; the measured 241 s difference holds load noise too, since the load
average was 282 during that run. A second, back-to-back round was stopped by a SIGTERM to `make` under a load
average of 513, and I dropped it.

### Mutations

| Mutation (each in a scratch copy) | Result |
|---|---|
| The cut-down copy holds no test (`is_in_another_areas_tests` no longer spares `tests/checks/`) | `test_lint_is_failed` errors: `cut.tar holds no test file` |
| A lint error (`import os`) in `tests/orchestrator/test_scratch.py`, a file only the whole copy holds | `test_the_clean_tree_is_passed` fails (`all checks: failed: lint`); the cut-down `test_lint_is_failed` still passes |
| Real list entries: an exception for a phrase in `tests/orchestrator/test_rule_5.py`, and a listed failing rule test there | The lint, exception, dead-exception, and cut-down proofs pass |
| The same entries, with `named_by_the_lists()` returning nothing | `test_lint_is_failed` fails: `words: failed: the exception for tests/orchestrator/test_rule_5.py excuses nothing` |

### Other checks

- `ruff check`, `ruff format --check`, and `pyright` on the changed file: passed.
- `make check` in a copy of the branch: `all checks: passed` (the local "after plain" run), and in CI.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't run.
- `/code-review` (medium): five nits, and I fixed four. I didn't take the fix it proposed for the first one,
  keeping helper modules beside a named test: in this repository every `.py` file under `tests/` but
  `conftest.py` and `__init__.py` must hold tests. The second commit does keep every file in a named area
  that isn't a test file, which covers data files. The second nit, keeping `tests/conftest.py` or
  `tests/__init__.py`, needed no fix: the areas check refuses any file directly under `tests/`, and the
  predicate only cuts paths below `tests/<area>/`. I fixed the brittle keeps-test, the predicate that was
  written twice (it's now one `is_in_another_areas_tests`), and the assert without a message.

## Files changed

- `tests/checks/test_make_check.py`
- `README.md`
- `docs/superpowers/reports/p2-s4-faster-proofs-report.md` (this report)

## Self-review

- The cut changes what each proof's copy holds, not what any proof asserts. The clean tree's proof still
  runs over everything, so a failure that only the left-out tests show still fails `make check`; the
  second mutation proves it.
- Lint, format, types, areas, and words in a cut-down copy examine fewer files. The whole copy's proof
  covers those files.
- The lists are read from the real tree (`ROOT`), which the archive copies, so the copy's lists and the
  kept files agree.
- I merged `main` into the branch rather than rebasing, because a rebase needs a force push.

## Concerns

- On a tree whose other areas' tests are fast, the cut saves little. The per-proof fixed cost (`uv sync`,
  Pyright over the whole tree, and `tests/checks/`, whose own tests start pytest subprocesses) then dominates
  the proofs' time. That cost still grows with the source tree and with `tests/checks/`. If CI time climbs
  again, that's the next place to look.
- `test_make_check.py` holds about 63 proofs, and each runs `uv sync` and the whole of `make check`. A
  shared `.venv` per module could cut more time, but it weakens the proofs that change `.venv`. I left it
  alone.
- Local timing on this machine isn't reliable while other workers run their suites. The CI numbers are the
  ones to trust.

## Rules followed

- **5 (the flow runs one way):** nothing in this change moves work between stages.
- **6 (every stage is accounted for):** this report is the stage's record.
- **21 (work never waits silently; a retry is safe):** each proof's copy is new, so a second run does no
  harm. Each `make check` keeps its 600-second limit, and the tests check keeps its 1,200-second limit.
  This change keeps the check inside that limit as areas add tests.
- **30 (everything from outside is checked):** not applicable. The proofs read only this tree.
- **9 (a change that breaks the app never rolled out):** the clean tree's proof still runs `make check`
  over the whole tree, and CI passed with 1,745 tests and none lost.
- **10 (two acceptances):** this is house work, so `make check` at Verify is the acceptance. The PR stays
  open for HQ.
- **16 (SDS checks a step done by hand):** not applicable. There's no step done by hand.
- **27 (Release puts live the exact candidate):** not applicable. Nothing is released.
- **34 (Make can't change what Verify checks):** the change doesn't touch any check in `src/sds/checks/`.
  It changes only the copies in which the proofs run those checks.
- **11 (the record names who acted):** the commits carry the worker's attribution.
- **28 (SDS only adds to the record):** not applicable. No record rows. `write_exception` appending is in
  that spirit.
- **23 (a secret goes from the store to its user):** no secret is involved.
- **35 (the Warden's stop outranks everything):** not applicable.
- **Build qualities:** one home for the cut rule (`is_in_another_areas_tests`, `is_a_test_file`,
  `is_cut`); `NOT_TEST_FILES` is imported from `pytest_check`, not copied; couldn't check stays distinct
  (the cut-down copy must hold a test file); the new tests run and prove behavior; and the README and the
  docstring describe what the code does.

## Standards followed

- **Code Brain 4 (no swallowed exception):** no `try` was added.
- **Code Brain 5 (no secrets in logs):** no logging; nothing secret is handled.
- **Code Brain 3 (structured logs):** no logging added.
- **Code Brain 6 (no bare `print()`):** no new `print`; the existing print of `make check`'s output is test
  code.
- **Code Brain 68 (one question per predicate; refuse the unmatched case):** `is_cut` is a cascade of single
  questions, and each case returns explicitly.
- **Infra Brain 211 (default branch `main`):** the PR targets `main`.
- **Infra Brain 2, 591, 592, 593 (no secrets in tracked files or history):** none added.
- **STANDARDS.md (testing strategy):** the new tests assert behavior on real archives, and the mutations show
  that the proofs fail when the cut is wrong.
