Outcome: done

# Report: the orchestrator's test record keeps the record's contract

Worker W-371. Branch `hq/p2-s4-memory-record-reply`, from `origin/main` at `c444102`.

## What I built

- **One in-memory record that meets the contract.** `InMemoryRecord` in
  `tests/orchestrator/conftest.py` checks the kind (`sds.record.rows.check_kind`), adds nothing on a
  repeat, raises on a conflict (`entries.is_repeat`), and refuses a `Replied` through
  `sds.record.reply_check.refusal_of` and `sds.record.errors.RefusedReplyError`, in the same order as
  `PostgresRecord.add`. The reply check isn't written a second time.
- **The conformance test uses it.** `tests/record/test_conformance.py` loses its own `Meets` double and
  imports `InMemoryRecord` from `tests.orchestrator.conftest`. Every broken record (`LosesTheZone` and
  the others) subclasses it. `test_a_record_that_meets_the_contract_is_passed` runs against it.
- **The orchestrator's tests run on it.** The weaker `InMemoryRecord`, which kept only `is_repeat`, is
  gone.
- **The proof.** `tests/orchestrator/test_conveyor.py::test_a_reply_from_an_actor_the_call_doesnt_allow_is_refused_by_the_record`:
  a module call whose station replies from a model. The record raises `RefusedReplyError`, the step
  stops, and the record is unchanged.

### Choices I made

- **The home is `tests/orchestrator/conftest.py`.** The handoff's example, a module directly under
  `tests/`, is refused by the area check (`_in_an_area` needs `tests/<area>/…`). A helper module inside
  an area that holds no tests gives couldn't check (`pytest_check._left_out`). That leaves an area's
  `conftest.py` or a test file. I chose the orchestrator's conftest because the contract the double
  meets is `sds.orchestrator.record.Record`, and `tests/record/conftest.py` is about the database.
- **The import works because of pytest's importlib mode.** pytest puts a `tests` package into
  `sys.modules` for `tests/` (the repo root isn't on `sys.path`). I checked three things. The import
  resolves when pytest runs from another directory (`/tmp`, with `--rootdir`). The conftest loads as
  one module, with one class object, when both areas run together. `tests/record/test_conformance.py`
  passes when it runs alone.
- **The double is named `InMemoryRecord`, not `Meets`.** The orchestrator's tests already used that
  name.

## The proof

**Against main's old `InMemoryRecord`.** The new test, run in a copy of `c444102`, fails:

```text
>       with pytest.raises(RefusedReplyError, match="a model"):
E       Failed: DID NOT RAISE RefusedReplyError
FAILED tests/orchestrator/test_conveyor.py::test_a_reply_from_an_actor_the_call_doesnt_allow_is_refused_by_the_record
1 failed, 30 deselected
```

**The mutation.** I removed `if isinstance(entry, Replied): self.check_reply(entry)` from the shared
double's `add`. These tests failed:

```text
FAILED tests/orchestrator/test_conveyor.py::test_a_reply_from_an_actor_the_call_doesnt_allow_is_refused_by_the_record
FAILED tests/record/test_conformance.py::test_a_record_that_meets_the_contract_is_passed
FAILED tests/record/test_conformance.py::test_a_broken_record_is_failed_on_its_point[RepeatsTheReply]
FAILED tests/record/test_conformance.py::test_a_record_that_raises_something_else_is_couldnt_check[RaisesOnAReply]
FAILED tests/record/test_conformance.py::test_a_work_that_has_entries_cannot_be_checked_with
5 failed, 56 passed
```

I restored the line afterward; the committed file has it.

## Tests and checks run

- **Baseline:** `make check` on `c444102`, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_371` on the
  local PostgreSQL 16, exited 0: `tests: passed (2418 tests collected, 2417 passed)`, `recorded
  failures: 1 failed`, `all checks: passed`.
- **Branch:** `make check` on the branch merged with `origin/main`. See "Final check".
- **Orchestrator tests alone:** 768 passed and 1 failed on the branch; 767 passed and 1 failed on main.
  The difference is the proof test. The failure is the listed recorded failure,
  `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`.
  Main gives the same failure.
- **Tests that changed their answer:** none. No orchestrator flow adds a reply the real record
  refuses, so no scripted station or stage needed fixing. No rule test changed its answer.
- **`code-standards risk --repo .`:** `normal`, so `vendor-review` didn't run.
- **`/code-review` (medium):** three nits. I checked each one and changed nothing. See "Self-review".

### Final check

On the branch merged with `origin/main` at `eaa2fd4` (sds #14, W-370's change, merged while this
PR was open), with
`SDS_TEST_DATABASE` naming `sds_test_hq_w_371`, `make check` exited 0:

```text
lint: passed (166 Python files)
format: passed (166 Python files)
types: passed (166 Python files)
tests: passed (2419 tests collected, 2418 passed: ...)
recorded failures: 1 failed
  tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
areas: passed (167 files of code)
words: passed (175 files)
all checks: passed
```

The collected-test count went from 2418 to 2419: the proof test only. The recorded failures are
exactly the one listed entry.

## Files changed

- `tests/orchestrator/conftest.py`: the shared `InMemoryRecord`.
- `tests/orchestrator/test_conveyor.py`: the proof test.
- `tests/record/test_conformance.py`: imports the shared double; its own `Meets` is gone.
- `docs/superpowers/reports/p2-s4-memory-record-reply-report.md`: this report.

No file under `src/`, and none of W-370's files (`tests/checks/`, `src/sds/checks/`,
`tests/conftest.py`, `README.md`, `pyproject.toml`, `uv.lock`), changed.

## Self-review

- **The three `/code-review` nits:**
  - *The import depends on the repo root being on `sys.path`.* It doesn't. pytest's importlib mode
    puts `tests` into `sys.modules`, and the import resolved from `/tmp`.
  - *Importing a conftest loads it twice.* It doesn't. A test that counted the modules holding
    `InMemoryRecord` found one class object.
  - *The patch might do nothing and the test pass for the wrong reason.* If the patch did nothing, the
    orchestrator's own check would stop the work without raising. `pytest.raises` would then fail the
    test, so it can't pass for the wrong reason.
- **The proof test patches the orchestrator.** The handoff asks for a flow whose station replies from
  an actor the call doesn't allow, refused by the record. In that flow, the orchestrator's own check
  (`conveyor.py`, `reply_problem` before `record.add`) stops the work first. I wrote the plain version
  and it passes on main's old double, so it can't prove anything. The test therefore replaces
  `conveyor.reply_problem` with one that finds no problem. The record's check is then the only one, as
  the contract says ("wherever it comes from"). With the real record, the step raises
  `RefusedReplyError`, so the orchestrator stops on an exception, not on a `STOPPED` step.

## Concerns

- **The handoff's wording of the proof doesn't match the code.** The orchestrator already refuses a
  reply from a wrong actor before the record sees it, so the record's check is a second line. The
  proof test switches off the first check to reach the second. Nothing under `src/` changed.
- **The double's home is a conftest.** Other areas import it as `tests.orchestrator.conftest`. That
  depends on pytest's importlib mode (`--import-mode=importlib` in `pyproject.toml`). If the mode
  changes, this import needs a new home.
- **No standard covers shared test doubles across areas.** The Standards section doesn't say where
  shared test setup lives. I followed the area check and the tests check.

## Rules followed

This is test setup, with no stage of its own. No rule test was written or changed, because this
change has no rule of its own to prove, and a rule test can't be part of a change on test doubles.

- **5 (the flow runs one way):** unchanged. No test of the flow changed its answer.
- **6 (every stage is accounted for):** unchanged; the rule 6 tests pass with the same answer.
- **21 (work never waits silently):** unchanged. Adding to the double twice adds nothing, as before.
- **25 (a module acts only on what its piece of work names):** the double refuses a reply that acted
  on or deleted something the call doesn't name, because `refusal_of` checks it.
- **30 (everything from outside is checked before it's used):** the orchestrator's tests now run on a
  record that checks a station's reply, as the real one does.
- **9, 10, 16, 27, 34 (Verify and Release):** no code at Verify or Release changed. The rule 10 test
  passes with the same answer.
- **11 (the record names who acted):** the proof refuses a reply from an actor the call doesn't name.
- **28 (SDS only adds to the record):** the double keeps a list it only adds to. A refused reply adds
  nothing, and the proof checks that.
- **13, 22, 23 (models and secrets):** no secret or model reply is used. The test's reply carries no
  data.
- **35 (the Warden's stop):** unchanged; the rule 35 tests pass with the same answer.
- **Build quality 1 (one home):** one in-memory double replaces two, and the reply check stays in
  `refusal_of`.
- **Build quality 4 (a stated contract, checked):** the double the orchestrator runs on passes the
  record's conformance check.
- **Build quality 5 (tests prove behavior):** the proof fails on the old double and under the
  mutation.
- **Build quality 6 (nothing dead stays):** `Meets` is gone.

## Standards followed

- **Code Brain 4 (no swallowed exception):** the double raises on a refused reply and on a conflict.
  Nothing is caught.
- **Code Brain 5 (no secrets logged):** nothing is logged.
- **Code Brain 3 (structured logs):** no logging was added.
- **Code Brain 68 (one question per predicate):** `add` asks the kind, the repeat, and the reply in
  turn, and each refusal raises.
- **Infra Brain 211 (the default branch is `main`):** the PR targets `main`.
- **Infra Brain 2, 591, 592, 593 (no secrets in tracked files):** none were added. The test database
  address is passed in the environment and isn't in any file.
- **Not applicable:** Code Brain 8, 9, 11, 238; Infra Brain 1, 3 to 6, 212, 1032.
