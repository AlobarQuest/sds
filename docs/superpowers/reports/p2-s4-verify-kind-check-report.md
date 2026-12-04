Outcome: done

# Report: p2-s4-verify-kind-check

Worker W-431, branch `hq/p2-s4-verify-kind-check`, from `2da7fcc`. `origin/main` was merged before the final
push; it hadn't moved. PR: https://github.com/AlobarQuest/sds/pull/69, open against `main` and not merged.

## What I built

Verify's kind check, the mechanism (D-118, piece 4a), in one new file, `src/sds/verify/kind_check.py`, and
an update to `src/sds/verify/__init__.py`'s docstring.

1. **`KindCheck`** pairs a declared `KindOfChange` with its check, a callable given the `ProposalVersion` and
   the `Candidate` that returns `Found`. It's named by its kind's name, so it fits `Declared`. A kind that
   isn't a `KindOfChange`, or a check that can't be called, is refused with `ValueError`.
2. **`KindChecks`** holds the declared kinds of change (a `Declared[KindOfChange]`) and the checks declared
   for them (choice 4). It refuses, when declared, a check declared twice for one kind (through `Declared`'s
   one-name-once refusal), a check for a kind that isn't in the declared kinds, and anything in the checks
   that isn't a `KindCheck`. `KindChecks.picked(kind)` takes the kind's text and nothing else, and gives the
   check or raises `CouldntCheckError` with a fixed reason. It matches names exactly, as Decide does
   (`src/sds/decide/stage.py:127`), and never calls `Declared.named`, whose message repeats the name.
3. **`check_kind(version, candidate, checks)`** refuses arguments of the wrong type with `ValueError`
   (choice 7), then:
   - A version with no kind (work the client asked for) gives `NoKindCheck.ASKED_FOR` and runs nothing.
   - Otherwise it runs, through `run_check` under the fixed name "the candidate is of its kind of change",
     a function that first picks the check from `version.kind` alone and then calls it with the version and
     the candidate (rule 34, choice 3). So a check's `Found` gives the answer, an exception or a return
     that isn't `Found` is couldn't check, and a pick that finds no declared kind or no check is couldn't
     check with its fixed reason (choices 5 and 6).
4. **`NoKindCheck`** is a one-member enum, not a `Result`. It has no `answer`, and reading it as true or false
   raises `TypeError`, as `Answer` does. **How the caller tells it apart:** `outcome is NoKindCheck.ASKED_FOR`,
   or `isinstance(outcome, Result)` for the other three answers. Code that reads `.answer` on it raises
   `AttributeError`, so it can't be read as passed or as couldn't check by accident.

The two couldn't-check reasons are "the version's kind isn't a declared kind of change" and "the version's
kind of change has no declared check". Neither holds the stored kind.

## Tests and checks run

Tests were written first. Run before `kind_check.py` existed, both new test files failed collection on
the missing import.

New files under `tests/verify/`:

- `conftest.py`: made-up kinds (including one named with a distinctive marker), a version of each kind,
  three candidates that differ in commit, base, and statement, a `Recording` check that keeps each
  candidate it's given, and `result_of`, which asserts an outcome is a `Result`.
- `test_rule_34.py` (6 tests):
  - Candidates that differ in commit, base, and statement run the same check for the same version, and the
    other kind's check runs for none of them.
  - A candidate whose statement names another kind doesn't pick that kind's check.
  - No candidate skips a failing check.
  - The pick is called with only the kind, before the candidate is read. A wrapped `picked` and a check
    record the order, and the order is `[(kind,), candidate]` for each candidate.
- `test_kind_check.py` (28 tests): the three named outcomes by answer, with the marker kind absent from the
  check name, reason, examined, notes, and `str(result)`; exact matching (a leading space, upper case, a
  trailing zero-width space); the no-kind outcome isn't a `Result` or an `Answer`, has no `answer`, and
  refuses `bool`; a clean count passes, a problem fails, nothing examined and an exception are couldn't
  check, and a check returning `True`, `"passed"`, `Answer.PASSED`, or a passed `Result` is couldn't check;
  the check is given the version and the candidate; the declaration refusals; and the caller's mistakes.

Mutations, each run on `tests/verify` with bytecode caching off, then `git checkout -- src/` and a clean
`git status`:

| Mutation in `src/sds/verify/kind_check.py` | Tests that failed |
|---|---|
| An undeclared kind picks a check that passes | 3 (`test_a_kind_that_isnt_declared_…`, `test_a_kind_is_matched_exactly`, `test_the_declared_kinds_can_be_empty`) |
| A declared kind with no check picks one that passes | 2 (`test_a_declared_kind_with_no_check_…`, `test_no_checks_declared_is_allowed`) |
| A null kind runs a check that passes, in place of `NoKindCheck.ASKED_FOR` | 1 (`test_work_the_client_asked_for_has_no_kind_check`) |
| A check's problems are dropped, so failed reads as passed | 6 (`test_a_problem_fails`, `test_nothing_examined_is_couldnt_check`, and rule 34's four tests that expect failed) |
| A check's exception becomes a pass | 1 (`test_a_check_that_raises_is_couldnt_check`) |
| A count of zero becomes one, so nothing examined reads as passed | 2 (`test_nothing_examined_is_couldnt_check`, `test_a_clean_count_passes` by its examined text) |
| The candidate's statement picks the check (rule 34) | 4 of rule 34's 6 tests (two parametrized cases of `test_rule_34_no_candidate_skips_the_check` passed, as their candidates have a commit) |

My first mutation run showed the "no check" mutation failing the same tests as the "undeclared" one. The
cause was a stale bytecode cache: the two mutated files had the same size and the same mtime second. The
rerun with `PYTHONDONTWRITEBYTECODE=1` gives the table's numbers.

`make check`, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_431`, on `830ec73`, the draft-report commit; the commits after it change only this report:

- `all checks: passed`; lint, format, and types passed.
- `tests: passed (5624 tests collected, 5624 passed …)`, 34 more than the 5,590 at `2da7fcc`.
- `recorded failures: 0 failed`; `areas: passed (401 files of code)`; `words: passed (409 files)`.
- `secrets: passed`; `secret files: passed`.

An earlier run on this branch failed one test, `tests/checks/test_make_check.py`'s clean-tree test,
because I wrote this report while it ran and left the file untracked. With the report committed, the
run passed.

The PR's CI run on `830ec73` (check `Check`, run 47408743271, success, 7m20s) logged:

- `tests: passed (5624 tests collected, 5624 passed …)`
- `recorded failures: 0 failed`
- `areas: passed (401 files of code)`
- `words: passed (409 files)`
- `all checks: passed`

`uv run --project ~/Developer/code-standards code-standards risk --repo .`: `normal`, so `vendor-review`
wasn't run.

`/code-review` (medium) gave four nits. I took three:

- The module docstring claimed no reason repeats the kind. A declared check's own reasons and exception
  text reach the result through `run_check`, so the docstring now claims it only for the reasons this
  module writes, and says a declared check holds to the same.
- A literal zero-width space in a test is now the `​` escape.
- A test that only read `picked`'s signature is replaced by the ordering test described earlier.

I didn't take the fourth: it noted that a declared check's bug becomes couldn't check with the exception's
text. That's `run_check`'s designed answer (choice 5).

## Files changed

- `src/sds/verify/kind_check.py` (new)
- `src/sds/verify/__init__.py` (docstring only)
- `tests/verify/conftest.py` (new)
- `tests/verify/test_kind_check.py` (new)
- `tests/verify/test_rule_34.py` (new)
- `docs/superpowers/reports/p2-s4-verify-kind-check-report.md` (this report)

## Self-review

- The file is about 100 lines and does one job. It imports nothing from `sds.orchestrator` or
  `sds.record`, reads no record, and doesn't take `Made`.
- The pick can't see the candidate: `picked` takes the kind's text alone, and the candidate reaches only the
  picked check.
- The kind is read once into a local after the null check, so the closure that `run_check` runs uses the
  same text the null check saw.
- `KindChecks` checks each entry's type before `Declared` reads `.name`, so a wrong entry is a `ValueError`,
  not an `AttributeError`.

Small choices I made, which the handoff left open:

- Names: `kind_check.py`, `KindCheck`, `KindChecks`, `NoKindCheck.ASKED_FOR`, `check_kind`, and the result
  name "the candidate is of its kind of change". Each uses glossary words only.
- One fixed result name for every kind, so the stored kind never reaches `Result.check`.
- An empty declared list of kinds, or of checks, is allowed; every kinded version is then couldn't check.
- `KindChecks` requires its kinds to be a `Declared`, as Decide and Intake take them.

## Concerns

- A declared check's own `Found` text, and its exception's message, reach the result through `run_check`
  unchanged. This piece can't stop a check from repeating the version's kind or the candidate's text there.
  Piece 4b's real checks need to hold to rules 23 and 30 in what they report; a test for each would show it.
- `make check` needs a PostgreSQL test database for the record's tests. I made `sds_test_hq_w_431` on the
  local server for this run (the handoff's name pattern) and left it.
- The mutation script and a `make check` output file sat directly in `/tmp` (`/tmp/w431-mutate.py`,
  `/tmp/w431-check.txt`), not in a new `/tmp` directory as the handoff asks. I made both and deleted them.
- `code-standards risk` ran once, on `c216074`; the later commits change tests, a docstring, and this report.

## Rules followed

- **5 (the flow runs one way):** the check gives an answer and sends nothing back to an earlier stage.
- **6 (every stage is accounted for):** not touched here; the no-kind outcome is a named outcome for the
  caller to record, never a skipped check.
- **21 (work never waits silently):** the check holds no wait and no state, so running it again does no harm.
- **30 (what arrives from outside is checked):** the stored kind is matched exactly against code's declared
  names and never repeated in a reason; the version and candidate are refused unless of their types.
- **9 (a change that breaks the app never rolled out):** not applicable; this piece is a check's mechanism.
- **10 (two acceptances for asked-for work):** asked-for work gets `NoKindCheck`, never a pass, so this check
  is never taken as an acceptance for it; for other work, the kind check is one of SDS's own checks.
- **16 (SDS checks a step done by hand):** not applicable; no step done by hand is checked here.
- **27 (Release puts live what Verify checked):** not touched; matching the fingerprint is left out on purpose.
- **34 (Make can't change what Verify checks):** the check is picked from `version.kind` alone, before the
  candidate is read; `tests/verify/test_rule_34.py` proves it, and a mutation shows the tests catch a
  candidate that picks.
- **11 (the record names who acted):** not applicable; nothing is written to the record.
- **28 (SDS only adds to the record):** not applicable; nothing is written to the record.
- **23 (a secret never appears in a log or the record):** no reason this module writes holds stored text.
- **35 (the Warden's stop outranks everything):** not applicable; this check acts on nothing.

## Build qualities

1. **One home for each fact:** the declared kinds stay in their `Declared` list; the checks are declared once
   in `KindChecks`; the answer is worked out only in `run_check`.
2. **Couldn't check is never fine:** both missing-check cases are couldn't check; asked-for work gets a type
   that can't be read as passed, and mutations show each would be caught.
3. **One part, one job:** one file, one check's mechanism.
4. **A stated contract, checked:** a kind's check takes a version and a candidate and returns `Found`;
   anything else is couldn't check, and tests show it.
5. **Tests prove behavior and run:** 34 new tests, and each mutation fails at least one.
6. **Nothing dead stays:** no unused code.
7. **A document says what the code does:** the module and `__init__.py` docstrings describe the behavior.
8. **A standard checked by a machine:** not applicable; this piece adds no standard's check.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** the module adds no `except`; an exception inside a
  kind's check becomes couldn't check in `run_check`, which is the answer.
- **Code Brain 5 (never log secrets):** nothing is logged, and no reason this module writes holds stored text.
- **Code Brain 3 (structured JSON logs):** not applicable; this piece adds no logging.
- **Road `error-logging`:** a caller's mistake raises `ValueError`; a check's error is its answer.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and the type check
  pass in `make check`; no suppression comments; tests were written first and run in CI.
