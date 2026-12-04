Outcome: done

# Report: Verify joined to the conveyor (p2-s4-verify-join)

Worker W-433. Branch `hq/p2-s4-verify-join`, from `origin/main` at `201ae46`.

## What I built

- **`src/sds/verify/stage.py`: `VerifyStage`.** A frozen kw-only dataclass with
  `stage: ClassVar[Stage] = Stage.VERIFY` and `kind_checks: KindChecks` injected, shaped like
  `DecideStage`. It's pure: the same `Given` gives back an equal `Returned` (tested). The stage
  works as follows:
  - It reads the approved version with `proposed_here(given.entries, Stage.PROPOSE, 1)`. If no
    version is stored, it raises `CouldntCheckError` by name.
  - It reads this round's `Made` (`round == given.round`) and Make's outcome in this round from
    `where_it_stands(...).made`. `DONE` with a `Made` gives the candidate. `NOTHING_NEEDED`
    with no `Made` gives Verify `NOTHING_NEEDED`, with the line "Make made nothing in round N,
    so nothing was checked", and no check runs. Any other pair raises `MakesLineError` by name:
    `DONE` with no `Made`, a `Made` with no `DONE` line, or no line.
  - A candidate with a commit: when no reply named `FILES_READ` is in `given.round`, the stage
    returns `Outcome.CALL` with one `ModuleCall`. That call has
    `name="the files the candidate changed"`, `module=MODULE`, the ask from the contract, empty
    `may_act_on` and `may_delete`, and no `passes`. No check runs before the reply. A candidate
    with no commit makes no call.
  - A reply is read only when it's by a module and `stood_in_for` is None. Any other reply is the
    files check's couldn't check (rule 16). The contract's strict decode reads the reply data
    against the candidate's base and commit. `THE_ANSWER` runs `check_touched_files`, and
    anything else is the files check's couldn't check. That couldn't check is made through
    `run_check`, so the stage never builds a `Result` itself.
  - Then `check_statement` and `check_kind` run. `NoStatement.EMPTY` and `NoKindCheck.ASKED_FOR`
    add nothing.
  - `sds.checks.result.combine` ranks the answers. Failed gives `Outcome.FAILED`. Couldn't check
    raises `CouldntCheckError` naming the checks by their `CHECK` names, with no line or
    outcome. Otherwise the outcome is `Outcome.DONE`.
  - Each line lists each check's `CHECK` name, its answer, and its examined count, as
    "(N examined)": the count `run_check` puts first in `examined`. A line never holds a reason,
    a note, a check's own words for what it examined, a path, an item, or a reply's text.
- **`src/sds/modules/github/files_changed_call.py`: the call's contract, in one home.** It holds
  the following:
  - `MODULE = "github"`.
  - `ask(base, commit)` and `asked(text)`: the ask's encode, and a strict decode for the station.
  - `reply(base, commit, read)`: JSON with `base`, `commit`, and `answer`, plus `paths` (sorted)
    only for `THE_ANSWER`. It refuses `NOT_THERE` and blank paths with `ValueError`, and writes
    no NaN.
  - `read_reply(text, base, commit) -> GitHubAnswer[frozenset[str]]`, strict. Each of the
    following is couldn't check, with a fixed reason that never repeats the reply:
    - Text that isn't a str.
    - Text that isn't JSON, including deep nesting, which raises `RecursionError`.
    - A JSON constant.
    - A duplicate key.
    - A top level that isn't an object.
    - Unknown or missing keys for the answer given.
    - An answer that isn't text, or isn't one of `Read`'s.
    - A base or commit that `COMMIT` doesn't match.
    - A base or commit other than the ones expected.
    - `NOT_THERE`.
    - The module's own couldn't check.
    - Paths that aren't a list, or that hold a blank or non-text path, or the same path twice.

  It imports only `json`, `answers`, and `repository`, so it adds no import cycle.
  `GitHubReader` is unchanged.
- **Docstrings:** `src/sds/verify/__init__.py`'s "Takes in" and "Gives out" name the stage, and
  `src/sds/modules/github/__init__.py` has one sentence for the new file.

## Tests and checks run

- New tests: 101 in total.
  - 45 in `tests/modules/github/test_files_changed_call.py`: the ask round trip and its
    refusals, each reply answer's round trip, and 27 malformed shapes, each couldn't check.
  - 56 under `tests/orchestrator/verify/`:
    - `test_the_stage.py`: the call, each answer, failed outranking couldn't check, every
      couldn't-check path raising with nothing added to the record, no commit, a request,
      purity, and no version.
    - `test_rule_6.py`: Make's nothing needed, and Make's line and `Made` disagreeing.
    - `test_rule_10.py`: acceptance by SDS's check, and the wait for a request.
    - `test_rule_16.py`: a stand-in's reply.
    - `test_rule_21.py`: choice 8, and the time limit.
    - `test_rule_23.py`: markers made at run time.
    - `test_rule_25.py`: the call's limits, `contract_problems`, and a reply that acted on
      something.
    - `test_rule_27.py`: round 2.
- **Mutations.** I ran each one on `src/`, ran the new tests, and restored `src/` with
  `git checkout -- src/`. After the last one, `git status` was clean. Each mutation made tests
  fail:
  1. Failed read as passed (`if combined.answer is Answer.FAILED` changed to `if False`): 12
     tests failed.
  2. Couldn't check read as passed (the `COULDNT_CHECK` branch changed to `if False`): 18 tests
     failed.
  3. A person's reply read as the module's (the `stood_in_for` and `by` test changed to
     `if False`): 1 test failed (`test_rule_16_a_persons_files_read_is_couldnt_check`).
  4. Any round's reply answers this round (the round dropped from the match): 3 tests failed.
  5. The decode ignores the expected base and commit: 10 tests failed.
  6. The decode lets `NOT_THERE` through: 3 tests failed.
  7. A result's reason added to the line: 4 rule 23 tests failed.
  8. The results' reasons put into the couldn't-check error: 2 rule 23 tests failed.
  9. The whole `examined` text, holding a kind check's own words, put into the line: 9 rule 23
     tests failed.
  10. The reply's whole text used as the files read's reason: no test failed. That reason
      reaches only the `Result`, which no line or error shows, so nothing changes that a test
      could see. If a later change put reasons into the error, mutation 8 shows a test fails.
- `code-standards risk --repo .` gave `normal`, so I didn't run `vendor-review`.
- `/code-review` (high) on the branch found no correctness bugs and seven nits. I fixed three:
  - `allow_nan=False` in the reply's encode.
  - A sharper test that each kind of refusal has its own reason.
  - A tighter "Takes in" paragraph.

  I left four as they are:
  - "Two replies to one call in a round": `Replied`'s key is (work, stage, round, call name),
    so the record refuses a second one.
  - "Rename `CouldntCheckError`": the handoff says to follow Decide's, which has this name. The
    stage calls the check-level one only as `run_check.CouldntCheckError`.
  - "`round` shadows the builtin": the orchestrator names it `round` throughout.
  - "`PROPOSED_IN = 1` is fixed": HQ's choice 2.
- **`make check`**: see the following "Final check" section.

## Final check

- Local: on `3baeac7`, I ran `make check` with
  `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_433`. It gave `all checks: passed`:
  `tests: passed (5741 tests collected, 5741 passed)`, `recorded failures: 0 failed`,
  `areas: passed (415 files of code)`, and `words: passed (423 files)`. The tests are 5,640 at
  `201ae46` plus the 101 new ones. The commit after it changes only this paragraph.
- CI on PR #71: the result for the final head is given in the PR's checks. An earlier run,
  47435845817 on `9281f67`, gave `success`, with `all checks: passed`,
  `tests: passed (5740 tests collected, 5740 passed)`, `recorded failures: 0 failed`,
  `areas: passed (415 files of code)`, and `words: passed (423 files)`.
- `origin/main` is still at `201ae46`, so the merge before pushing changed nothing.

## Files changed

- `src/sds/verify/stage.py` (new)
- `src/sds/verify/__init__.py` (docstring)
- `src/sds/modules/github/files_changed_call.py` (new)
- `src/sds/modules/github/__init__.py` (docstring, one sentence)
- `tests/modules/github/test_files_changed_call.py` (new)
- `tests/orchestrator/verify/`: `conftest.py`, `test_the_stage.py`, `test_rule_6.py`,
  `test_rule_10.py`, `test_rule_16.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`,
  and `test_rule_27.py` (all new)
- This report

No other file changed. No existing test changed its assertion. The area check needed no new
registration, and there's no recorded failure.

## Self-review

- **Small choices the model leaves open:**
  - The call's name is "the files the candidate changed", and the module's name is `"github"`.
  - The contract file is `files_changed_call.py`.
  - Make's line and `Made` disagreeing raises `MakesLineError`, an error of its own, so it's told
    apart from a couldn't check.
  - Choice 10's "examined count": the line prints only the count, read as the leading number of
    `Result.examined`, which `run_check` writes as the count and then the check's words. A
    result with no count, which only a couldn't check can be, prints none. `test_rule_23` puts
    a marker in a kind check's words for what it examined, and in its problems, unchecked
    items, and notes, and shows the marker never appears.
  - `asked(text)`, the ask's decode, has no caller in `src/` yet. The station that will call it
    is left out, so this sits against build quality 6. It exists so the ask's round trip can be
    tested, and it's the decode the station needs.
- **Not built, as the handoff says:** the station that calls `files_changed`, Make's join, real
  kinds, a retry, the `names` shape, one shared home for the couldn't-check errors and
  `NoKindCheck` or `NoStatement`, and the 250-commit question.
- **The test-drive order.** I wrote the contract's tests, `test_the_stage.py`, and the
  round-2 and choice-8 tests before the code they guard. I didn't run them red first, because
  the imports were missing. I wrote `test_rule_6.py`'s and `test_rule_21.py`'s second tests and
  `test_rule_10.py`, `test_rule_16.py`, `test_rule_23.py`, and `test_rule_25.py` after
  `stage.py` existed, and never saw them red. To make up for that, mutations 3 and 7 to 9 show
  the rule 16 and rule 23 tests fail when their guard is removed. No mutation was run for the
  rule 10 and rule 25 tests: they test the conveyor's handling of the stage's outcome and call,
  and the stage adds no code of its own for either.

## Concerns

- **Rule 21 and choice 8.** A recorded couldn't-check reply holds the work at Verify until its
  time limit. No retry exists yet: HQ has queued how a read is tried again. `test_rule_21` shows
  the stage raises on every run and the time limit then raises the work.
- **The approved version.** Verify reads Propose's version at round 1, as HQ chose. If a later
  design lets Propose run again in a later round, the stage must read that round's version.
- **`stood_in_for` with a module's `by`.** The record's own checks don't allow this pair, and the
  stage refuses it either way.
- **The record and the line.** `test_rule_23` shows the record's screen keeps the call with
  commits made at run time. A path in a reply with a secret's shape is the screen's job, as the
  handoff says. This piece adds nothing for it.
- **The test database.** The record tests need `SDS_TEST_DATABASE`. I created
  `sds_test_hq_w_433` on the local PostgreSQL server (the `sds_test_` pattern the record's guard
  requires). I didn't drop it.

## Rules followed

- **5 (the flow runs one way):** the stage gives only its outcome. Failed sends the round back
  to Make through `next_move`, never to Decide, and the stage names no next stage.
- **6 (every stage is accounted for):** Make's nothing-needed line gives Verify a line that says
  nothing was checked. A candidate never goes unchecked, and a disagreement between Make's line
  and its `Made` is an error by name (`test_rule_6.py`).
- **21 (work never waits silently):** couldn't check raises with no line, so the work stays at
  Verify, where `past_limit` raises it. Running the stage again adds nothing and doesn't call
  again (`test_rule_21.py`).
- **25 (a module acts only on what its work names):** the call's `may_act_on` and `may_delete`
  are empty, and `contract_problems` accepts it. A reply that acted on something stops the work
  (`test_rule_25.py`). The call deletes nothing.
- **30 (everything from outside is checked before use):** the reply is decoded strictly, and
  anything but the exact shape for the expected base and commit is couldn't check
  (`test_files_changed_call.py`).
- **9 (a change that breaks the app never rolled out):** a failed check fails the round, and
  failed outranks couldn't check, so a candidate with a failure is never treated as done.
- **10 (two acceptances):** the stage returns only its outcome. After done, work that something
  happened to start gets `AcceptedByCheck` and finishes, and a request waits for the client
  (`test_rule_10.py`).
- **16 (SDS checks a step done by hand):** a reply by a person standing in for the module is
  couldn't check (`test_rule_16.py`, mutation 3).
- **27 (Release puts live the exact candidate Verify checked):** replies match by
  `(given.round, name)`. Round 2 makes its own call, and a reply naming round 1's commit is
  couldn't check (`test_rule_27.py`). Release's own match is out of scope.
- **34 (Make can't change what Verify checks):** the kind check is picked from the version's
  kind, and the files come from GitHub, not from Make. Nothing in `Made` picks or tunes a check.
- **11 (the record names who acted):** the call is recorded by the instance, and the reply by
  the module, or by the person who stood in, which the stage refuses to trust.
- **28 (SDS only adds to the record):** the stage writes nothing itself. The conveyor adds its
  line or call, and a raise adds nothing (the tests compare the whole record before and after).
- **23 (a secret never appears in the record):** lines and errors carry names, answers, and
  counts only. `test_rule_23.py` shows markers made at run time never appear, whether on the
  list or off it. The markers cover paths, statement items, a kind check's problems, unchecked
  items, and notes, and a reply's reason.
- **35 (the Warden's stop outranks everything):** the stage doesn't touch the stop. The conveyor
  checks it before running any stage. This piece adds no path around it.

## Build qualities

1. **One home:** the call's shape, the module's name, and the decode live only in
   `files_changed_call.py`. Make's outcome comes from `where_it_stands`, and the ranking from
   `combine`.
2. **Couldn't check is never fine:** every couldn't check raises by name. Empty statements and
   missing kinds add nothing, and mutation 2 shows tests guard this.
3. **One part, one job:** the stage reads and combines, the contract encodes and decodes, and
   each check stays in its own module.
4. **A stated contract, checked:** the call's contract has round-trip and malformed-shape tests,
   and the stage's return passes `contract_problems`.
5. **Tests prove behavior and run:** 101 new tests, run by `make check`, with mutations shown.
6. **Nothing dead:** `asked` has no caller in `src/` yet (see the self-review). Nothing else is
   unused.
7. **Documents say what the code does:** both area and module docstrings describe the stage and
   the contract as built.
8. **Checked by a machine:** the stage's checks are Verify's own checks, and the tests run in
   `make check`.

## Standards followed

- **Code Brain 4 (no silent swallow):** each catch in the contract turns the error into couldn't
  check, with an inline comment that says so, as `replies.py` does.
- **Code Brain 5 (never log secrets):** nothing is logged. Lines, errors, and reasons hold no path,
  item, or reply text (rule 23 tests).
- **Code Brain 3 and 7 (structured logs, exceptions with context):** this piece adds no logging,
  so they don't apply.
- **Code Brain 6 (no bare `print()`):** none.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format and
  pyright pass in `make check`. Tests are behavioral, through the real conveyor, with mutations.
