Outcome: done

# Build report: p2-s4-verify-dependency (piece 4b-2b-2)

PR: https://github.com/AlobarQuest/sds/pull/75 (branch `hq/p2-s4-verify-dependency`, from `5f8f69c`;
`origin/main` had no newer commits at the final merge). Not merged.

## What I built

- **The two kinds, declared once (HQ choice 1).** `src/sds/members_and_directives/kinds_of_change.py`
  declares `WITHIN_ITS_MAJOR_VERSION` and `TO_A_NEW_MAJOR_VERSION` with the model's names. It also
  declares `KINDS_OF_CHANGE`, one `Declared("kind of change", [...])` list holding both. Its docstring
  says both are in the Update service. It adds no service field. Each name is written once in `src/`,
  and a test proves that.
- **Each kind's check (choice 2).** `src/sds/verify/dependency_kinds.py` declares `KIND_CHECKS`, one
  `KindChecks` over `KINDS_OF_CHANGE`. Each kind's check runs `within_its_major_version` or
  `to_a_new_major_version` on `version.dependency.old` and `.new`. A null dependency raises
  couldn't check with the fixed reason `NO_DEPENDENCY`. The checks never read the candidate.
  `kind_check.py` is unchanged.
- **"Later than" (choice 5).** `is_later(old, new)` in `src/sds/verify/major_version.py` applies
  SemVer 2.0.0 section 11, cited by URL. Text that isn't a full version goes through
  `is_a_full_version` and raises `CouldntCheckError`. I moved the duplicated "must each be text"
  check into one helper, `_both_text`, which `_majors` and `is_later` both use.
- **The two move checks (choice 4).** `src/sds/verify/dependency_move.py` declares the call name
  `LOCKED_VERSIONS` and the check names `BASE_HOLDS_OLD` and `COMMIT_HOLDS_NEW`. It also holds:
  - `to_read(dependency, candidate)`: returns a `LockedRead(name, base, commit)`. When the approved
    name fails `reader.a_dependency_name`, or the candidate has no base or commit, it returns
    couldn't check on both checks instead.
  - `checked(dependency, at_base, at_commit)`: runs the two checks, using exact text equality.
  - `couldnt_check(reason)`: answers couldn't check on both checks with one fixed reason.
- **The stage (choices 3 and 6).** `src/sds/verify/stage.py` runs these steps:
  1. After the files read's reply is in this round's record, and only when
     `approved.version.dependency` isn't null, the stage asks `locked_version_call.ask(name, base,
     commit)` to `MODULE`. That call acts on and deletes nothing.
  2. It runs no check until that reply is in this round's record, and it asks even when the files
     check fails.
  3. It reads the reply only if the module itself sent it (`_by_the_module`, now shared with the
     files check). It reads only this round's reply (`_reply(given, name)`, which replaced
     `_files_reply`), and only through `read_reply(data, name, base, commit)`.
  4. It combines the results with `combine` as before. Nothing else in the conveyor changes.
- **Docstrings** are updated in `verify/__init__.py`, `members_and_directives/__init__.py`, and
  `stage.py`.
- **The pre-authorized comment** in `tests/verify/test_major_version.py` now says the comparison
  stays as D-122 wrote it, and that D-123's unchanged or lowered version fails in the commit check.
- **The conveyor fixture** (`tests/orchestrator/verify/conftest.py`, additions only):
  - The station answers each call by its name: `station` dispatches to `files_read` or
    `locked_read`.
  - `version()` takes an optional `dependency`. `Verifying` has a `dependency` attribute, which
    defaults to `None`, and `locked`, `at_base`, and `at_commit`. It also gains `locked_calls()`.
  - An `Updating` fixture (`updating`) uses SDS's real `KIND_CHECKS` and `UPDATE`
    (`left-pad` 1.2.3 to 1.4.0), with a `to_the_checks()` helper.
  - Existing tests build versions with no dependency, so they still make one call.

## Tests and checks run

- Baseline before any edit: `make check` with
  `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_437` gave `all checks: passed` and
  6,160 tests collected.
- After the change, locally:
  - `tests: passed (6272 tests collected, 6272 passed …)`
  - `recorded failures: 0 failed`
  - `areas: passed (432 files of code)`
  - `words: passed (440 files)`
  - `lint`, `format`, `types`, `secrets`, and `secret files` passed.
  - `all checks: passed`
- CI on the PR: passed; the CI section at the end of this report gives the lines.
- `code-standards risk --repo .` gave `normal`, so `vendor-review` wasn't required and wasn't run.
- `/code-review` (medium) on `5f8f69c..HEAD` returned four nits. None needed a change:
  1. "Any dependency triggers the call, whatever the kind." HQ choice 3 says exactly that, and the
     stage docstring says it.
  2. "Exact equality is stricter than `is_later` about build parts." HQ chose exact text equality,
     and I list it under concerns.
  3. "The 'Not swallowed' comment restates the code." Code Brain 4 requires that inline reason.
  4. "`_reply` takes the first of two replies with the same name." The stage contract refuses a
     repeated call name within a round, so there's one reply per call. This pattern was already
     there for the files read.

New tests, all passing (112 new tests):

- `tests/members_and_directives/test_kinds_of_change.py`: the model's names; one list holding
  both; each name written once in `src/`.
- `tests/verify/test_later_version.py`:
  - SemVer's own example list, each version later than every one before it.
  - Numeric and ASCII ordering, a numeric identifier below an alphanumeric one, and hyphens inside
    an identifier.
  - Equal precedence and build-only differences aren't later.
  - Unparsable text is couldn't check and isn't repeated in the reason.
  - Numbers past `int`'s digit limit still compare numerically.
- `tests/verify/test_dependency_kinds.py`: each kind's passed and failed cases; a null dependency
  is couldn't check; every declared kind has its check; the answer doesn't depend on the candidate.
- `tests/verify/test_dependency_move.py`, covering each case in choice 4:
  - Base not there, another version, another build, or the new version: failed. Base couldn't
    check: couldn't check.
  - Commit not there, another version, unchanged, or another build: failed. An approved new
    version that isn't later (unchanged, lowered, or build-only): failed. Commit couldn't check:
    couldn't check.
  - A name that isn't npm's form, or no commit: couldn't check on both.
  - No result field holds a name or a version text.
- `tests/verify/test_rule_34.py` (new functions only):
  - A kind's check reads the approved version alone.
  - No candidate skips the dependency checks or passes them.
  - What they compare with comes from the approved version.
- `tests/orchestrator/verify/test_a_dependency_update.py`, through the conveyor:
  - An exact move passes and `AcceptedByCheck` accepts it.
  - The locked call comes after the files read, and only for a version with a dependency.
  - No call for an approved name that isn't npm's form, or a candidate with no commit, and the work
    stays at Verify.
  - Each failure in choice 4 gives a failed line.
  - A moved base with a failed files check is still asked for, and still fails.
  - A failed base still fails beside a couldn't check.
  - A failing kind check fails the round.
  - The pinned choice-6 test,
    `test_until_4b_2b_3_a_base_that_moved_goes_round_again_like_any_failed_round`.
- Rule tests for the second call, as new functions:
  - `test_rule_16.py`: a person's locked read is couldn't check; the module's own reply is read.
  - `test_rule_21.py`: a kept couldn't-check reply raises each time, with no second call.
  - `test_rule_23.py`: no line or error holds a name or a version, including for a name that
    isn't npm's form and for a reply carrying extra text.
  - `test_rule_25.py`: the call acts on and deletes nothing, and the contract accepts it. A reply
    that acted on something stops the work.
  - `test_rule_27.py`: round 2 makes its own call. A reply for round 1, another dependency, another
    base, or another commit is couldn't check.

## Files changed

New:

- `src/sds/members_and_directives/kinds_of_change.py`
- `src/sds/verify/dependency_kinds.py`
- `src/sds/verify/dependency_move.py`
- `tests/members_and_directives/test_kinds_of_change.py`
- `tests/verify/test_later_version.py`
- `tests/verify/test_dependency_kinds.py`
- `tests/verify/test_dependency_move.py`
- `tests/orchestrator/verify/test_a_dependency_update.py`

Changed:

- `src/sds/verify/stage.py`
- `src/sds/verify/major_version.py`: `is_later` and its helpers, plus the shared `_both_text`.
- Docstrings of `src/sds/verify/__init__.py` and `src/sds/members_and_directives/__init__.py`.
- `tests/orchestrator/verify/conftest.py`: additions, and the station change.
- New functions in `tests/orchestrator/verify/test_rule_16.py`, `test_rule_21.py`,
  `test_rule_23.py`, `test_rule_25.py`, and `test_rule_27.py`, and in `tests/verify/test_rule_34.py`,
  with their module docstrings widened to cover the second call.
- `tests/verify/test_major_version.py`: the pre-authorized comment only.

No existing assertion changed.

## Self-review

- The call is triggered by `approved.version.dependency` alone. The candidate only supplies the
  base and commit to read at, so a candidate can't pick, skip, or tune the checks. A candidate with
  no commit gives couldn't check, never a pass.
- `to_read` returns a `LockedRead` value, so the stage needs no `assert` to narrow types.
- `is_later` compares a number by its length and then its digits. That ordering matches `int`
  because the parse refuses leading zeros, and it avoids `int`'s 4,300-digit limit. So every full
  version compares, and no text that parses is turned into couldn't check.
- When the commit's read couldn't check, the commit check is couldn't check, even if the approved
  pair isn't later, because `_held` raises first. When the read is fine, an approved pair that
  isn't later adds its own problem beside any mismatch.
- The pinned choice-6 test is named for 4b-2b-3 to change.

## Concerns

- **Small choices I made:**
  - The call name is "the dependency's locked versions", and the check names are "the base holds
    the approved old version" and "the commit holds the approved new version".
  - The examined count reads "1 locked version".
  - A couldn't-check read uses the read's own reason, which is fixed words from
    `locked_version_call`.
  - When the commit read couldn't check, couldn't check comes before a not-later approved pair.
  - The fixed reasons for a name that isn't npm's form and for a candidate with no commit are my
    own wording.
- **Exact text equality and build parts.** An approved version with a build part, such as
  `1.4.0+sha.1`, never equals a lock file's `1.4.0`, so the commit check fails, though `is_later`
  ignores the build part. That follows HQ's choice. npm's lock file doesn't usually record build
  metadata, so a module that writes an approved version with a build part would make every such
  update fail.
- **A stale test docstring I didn't touch.** `tests/verify/conftest.py` still says "which kinds
  SDS's code declares isn't settled". It isn't in my list of files, so I left it for HQ.
- **Hoisted transitive dependency (#74 follow-up 1).** My tests didn't exercise it. They use
  stand-in replies, not real lock files, so I have nothing new to record.
- **Code-standards file.** I didn't re-read `~/Developer/code-standards/STANDARDS.md` this
  session. I followed the existing module patterns and ran `/code-review`.

## Rules followed

- **1, 2, 7, 31 (Decide):** Not touched. This piece checks what was approved; it doesn't approve.
  The kinds are only declared here. Which kinds a client is offered is left out on purpose.
- **8 (house rules):** Not touched.
- **4 (one front door):** Not touched. Kinds of change are said from a fact entering at Intake
  (D-118); this piece adds none.
- **5 (one-way flow):** A failed round goes round again from Make as before. Nothing returns to
  Decide. The pinned test shows a moved base going round again until 4b-2b-3.
- **6 (every stage accounted for):** Verify still gives done, failed, or nothing needed, or an error
  by name. It skips no check. A dependency that can't be read is couldn't check, never left out.
- **21 (work never waits silently):** A couldn't-check read raises by name and leaves the work at
  Verify, where its time limit raises it. Running the stage again reads the kept reply and makes no
  second call (`test_rule_21`).
- **25 (a module acts only on what its work names):** The locked call has empty `may_act_on` and
  `may_delete`. The contract accepts it, and a reply that acted on something stops the work
  (`test_rule_25`).
- **30 (outside input is checked):** The reply goes through `read_reply`, which is strict about
  shape, name, base, and commit. The approved name is checked against npm's form before any call.
  Version text is compared exactly, and is parsed only by `is_a_full_version`.
- **9 and 10 (Verify's acceptance):** A dependency update that something happened to start is
  accepted by SDS's check only when every check passes, the move checks included
  (`test_a_move_exactly_as_approved_passes_and_sdss_check_accepts_it`).
- **16 (SDS checks a step done by hand):** A stand-in's locked read is couldn't check on both move
  checks (`test_rule_16_a_persons_locked_version_read_is_couldnt_check`).
- **27 (Release puts live what Verify checked):** Each round asks for its own candidate's base and
  commit. A reply for another round, dependency, base, or commit is couldn't check
  (`test_rule_27`).
- **34 (Make can't change what Verify checks):** The dependency checks and their expected values
  come from the approved version alone. Every candidate gets both checks, and none passes them
  without a read (`tests/verify/test_rule_34.py`).
- **11 (the record names who acted):** The call goes to the module, and the reply's actor is
  checked. There are no new kinds of entry.
- **28 (SDS only adds to the record):** The stage adds only through the conveyor, as before.
- **23 (secrets never appear):** No line, error, or reason holds a name, a version text, or a
  reply's text (`test_rule_23` and `test_dependency_move`). The call's ask holds the dependency's
  name because the call needs it.
- **24 (exposed secrets):** Not touched.
- **35 (the Warden's stop):** Not touched. The stage runs only through the conveyor, which honours
  the stop.

## Build qualities

1. **One home.** Each kind's name lives only in `kinds_of_change.py`; a test proves it.
   Precedence lives only in `major_version.py`. The call and check names live only in
   `dependency_move.py`. The module-reply rule lives only in `_by_the_module`.
2. **Couldn't check is never fine.** A null dependency, an unreadable name, no commit, a stand-in,
   or a couldn't-check read each give couldn't check, which keeps the work at Verify or loses to
   failed in `combine`.
3. **One part, one job.** Each new file does one thing and is under 100 lines.
4. **Stated contract.** The call goes through `locked_version_call`'s `ask` and `read_reply`, and
   `contract_problems` accepts it.
5. **Tests prove behavior, and they run.** There are 112 new tests, all collected and passing.
6. **Nothing dead.** `_files_reply` was replaced by `_reply`.
7. **Documents match the code.** The docstrings in the stage, `verify/__init__.py`, and
   `members_and_directives/__init__.py` describe the new call and checks.
8. **Checked by a machine.** The checks return three answers through `run_check`.

## Standards followed

- **Code Brain 4 (BLOCK): never silently swallow.** The one `except ValueError` in
  `dependency_move.to_read` carries an inline "Not swallowed" reason and answers couldn't check
  with a fixed reason. It follows the pattern in `major_version.py` and `locked_version_call.py`.
  I don't catch `ask`'s `ValueError` at all: the name is checked first, and `LockedRead` holds a
  candidate's checked commits.
- **Code Brain 5 (BLOCK): never log secrets.** No reason or line holds reply text, a name, or a
  version (`test_rule_23`).
- **Code Brain 3 (BLOCK) and Code Brain 7 (WARN): logging.** Not applicable; this piece adds no
  logging.
- **Code Brain 6 (WARN): no bare `print()`.** None added.
- **The error-logging road, rules 3 to 11:** No logging or HTTP reply was added. Errors stay
  couldn't check, with fixed reasons.
- **The estate's code standards:** The change follows the existing module patterns. `make check`
  ran Ruff lint and format, the type check, and the words and areas checks, and all passed.
  `/code-review` ran, and `code-standards risk` gave `normal`.

## CI

CI run 47469644672 (`make check`, passed in 7m12s) on the code commit `43eb234`, from its log:

- `tests: passed (6272 tests collected, 6272 passed …)`
- `recorded failures: 0 failed`
- `areas: passed (432 files of code)`
- `words: passed (440 files)`
- `all checks: passed`

The commit that adds this report runs CI again; the PR's checks show that run.
