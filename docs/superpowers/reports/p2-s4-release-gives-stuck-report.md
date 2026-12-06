Outcome: done

# Report: Release gives stuck out (step 4, Release; D-127, piece 1c)

Worker W-475. Branch `hq/p2-s4-release-gives-stuck`, from `a8cf7d0`. `origin/main` hadn't moved
when it was merged before the final push.

## What I built

- **The outcome.** `Outcome.STUCK` ("the work is stuck") in `entries.py`. It isn't in
  `ENDS_A_STAGE`, so it never becomes a `StageLine`.
- **The signal.** `Returned.stuck_on: str | None = None`, the call name of the reply that holds
  GitHub's refusal. `Returned`'s docstring says the conveyor doesn't record `line` for stuck work.
- **The contract check.** `contract_problems` checks a stuck outcome through `_stuck_problems`,
  with four fixed problem texts:
  - `NOT_RELEASE`: only Release gives work out as stuck.
  - `STUCK_WITH_MORE`: stuck with a call, names, or facts.
  - `STUCK_ON_NO_REPLY`: `stuck_on` isn't a non-blank name of a reply to this stage's call in this
    round.
  - `STUCK_ON_NOT_STUCK`: `stuck_on` with any other outcome, including a call.

  `line` is still checked. `kind_fact_problems` has nothing to check for stuck, because stuck says
  no facts, so the stuck branch doesn't call it, and `kind_of_work.py` is unchanged.
- **The conveyor.** On `STUCK`, `_run` calls `_stuck`. That builds `Stuck(call_name=stuck_on)` by
  the instance and keeps it through `_keep` (the secret screen). It returns
  `stops or Step(StepKind.STUCK, stuck.said)`, the same step `_waits_for_the_warden` gives on the
  next step. The docstring says the record's `RefusedStuckError` can't be reached after the
  contract's check, and that `_keep` doesn't catch it, so it raises out of the step.
- **Release.** `_after_the_write(given, replied, answer) -> Returned` returns
  `Returned(Outcome.STUCK, STUCK_LINE, stuck_on=replied.call_name)` on `Why.GITHUB`. Every other
  answer still raises as before. `run` returns its result. `GITHUB_REFUSED` and `NoReturn` are
  removed. `STUCK_LINE` is a fixed sentence and holds none of GitHub's words.
- **Docstrings.** Updated `release/stage.py` (module), `orchestrator/closing.py`,
  `instance/web/wardens_paths.py`, `tests/release/test_rule_23.py`, and
  `tests/release/test_the_write_reply.py`. With HQ's scope amendment, also updated
  `src/sds/release/__init__.py` and `tests/orchestrator/stuck/conftest.py`.

## Tests and checks

| Check | Result |
|---|---|
| New tests written first, run before the code | They failed: a collection error for the contract's names, and `StageRaisedError` on the conveyor |
| `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_475 make check` | `all checks: passed`; lint, format, and types passed (667 files); `tests: passed (8977 tests collected, 8977 passed)`; `recorded failures: 0 failed`; areas, words, secrets, secret files, and pins passed. The final run after the docstring edits and this report is in the PR body. |
| Collected tests | 8,977 (base 8,893, so 84 added) |
| `code-standards risk --repo .` | `normal`, so no vendor review |
| `/code-review` (medium) | 4 nits, covered in the self-review |

There was no timing failure, so nothing was rerun.

### Mutations

Each mutation was run against `tests/release`, `tests/orchestrator`, and `tests/instance/stuck`,
then reverted. The suite was green again after each.

| Mutation | Caught by |
|---|---|
| Choice 3: allow `STUCK` from another stage (stage check made `if False`) | 6 failures: `tests/orchestrator/stuck/test_the_contract.py::test_only_release_gives_work_out_as_stuck[*]` |
| Choice 5: `stuck_on=PUT` in place of the reply's call name | 3 failures: `test_asking_again.py::test_githubs_own_refusal_on_a_later_try_is_stuck_on_that_try_with_no_further_try`, `tests/release/stuck/test_the_conveyor.py::test_a_refusal_on_a_later_try_names_the_later_call`, and `tests/release/stuck/test_the_stage.py::test_a_later_tries_refusal_names_the_later_call` |
| Choice 4: write nothing, return the step | 5 failures: `tests/release/stuck/test_rule_21.py`, two in `tests/release/stuck/test_the_conveyor.py`, `tests/release/test_rule_23.py::test_rule_23_the_stuck_entry_holds_none_of_the_reasons_words`, and `tests/instance/stuck/test_on_the_conveyor.py` |

## Files changed

The following source files changed:

- `src/sds/orchestrator/entries.py`: the `Outcome.STUCK` member only.
- `src/sds/orchestrator/stage_contract.py`
- `src/sds/orchestrator/conveyor.py`
- `src/sds/orchestrator/closing.py`: docstring only.
- `src/sds/release/stage.py`
- `src/sds/release/__init__.py`: docstring only, under HQ's amendment.
- `src/sds/instance/web/wardens_paths.py`: docstring only.

The following existing tests changed, as choice 7 allows:

- `tests/release/test_the_write_reply.py`: the D-127 test now checks that the refusal gives stuck
  naming `PUT`. Its docstring and imports changed too.
- `tests/release/test_rule_23.py`: `"refused: GITHUB"` moved out of `RAISES`. Both parametrized
  tests now run over `RAISES`, and `TRIED` is keyed by `RAISES`. Two new tests check that the
  `Returned` and the `Stuck` entry hold neither the reason nor GitHub's words. The `Replied` does
  hold GitHub's words, and the test asserts that too.
- `tests/release/asking_again/test_asking_again.py`: the parametrized refusal test is split. The
  `BRANCH_MOVED` case is unchanged. The `GITHUB` case now expects stuck naming `try_name(PUT, 2)`,
  with no call.
- `tests/release/test_rule_21.py`: unchanged. Its reply is `done`, not the GitHub refusal.
- `tests/orchestrator/stuck/conftest.py`: docstring only, under HQ's amendment.

The following tests are new:

- `tests/orchestrator/stuck/test_the_contract.py`: the four refusals, a well-formed stuck that
  passes, and the line still checked.
- `tests/release/stuck/test_the_stage.py`
- `tests/release/stuck/test_the_conveyor.py`
- `tests/release/stuck/test_rule_21.py`
- `tests/release/stuck/test_rule_23.py`
- `tests/release/stuck/test_rule_35.py`
- `tests/instance/stuck/test_on_the_conveyor.py`: the alarm raises the conveyor's stuck step.

The following documents are new:

- `docs/superpowers/reports/p2-s4-release-gives-stuck-question-answered.md`
- This report.

## Self-review

`/code-review` gave four nits:

1. **`assert returned.stuck_on is not None` in `conveyor._stuck`.** I kept it. It narrows the type
   after `contract_problems` has already refused a missing `stuck_on`, as
   `stage_contract._call_problems` already does with `assert isinstance(call, Call)`.
2. **`STUCK_LINE` is never recorded.** I kept it. Choice 3 keeps `line` checked, and choice 5 asks
   for a fixed sentence. `Returned`'s docstring says the conveyor doesn't record it.
3. **Closing stuck work is refused as "it didn't come to the Warden".** Out of scope, so it's listed
   under concerns.
4. **`_run`'s docstring didn't say whether `_keep` catches `RefusedStuckError`.** Fixed: it now
   says the error raises out of the step.

### Small choices the model leaves open

- The four problem texts' wording, and checking `stuck_on` with `_are_names` (a non-blank string).
- `_keep`'s `what` for the stuck entry: `the stuck entry at Release`.
- The reply match is written in `stage_contract._stuck_problems` as `(round, name)` over
  `given.replies()`. `this_round.py` isn't mine to change, and importing it from `stage_contract`
  would be circular.
- `STUCK_LINE`'s text: "GitHub refused the write for its own reason, so the work is stuck at
  Release".

## Concerns

- **The location of `this_round.py`.** The handoff names `release/this_round.py`. The file is
  `src/sds/orchestrator/this_round.py`. Its round match is repeated in one expression in
  `_stuck_problems`, because `this_round` imports `stage_contract`. A shared helper, if HQ wants
  one, would mean changing `this_round.py` or `place.py`.
- **Closing stuck work.** `closing.refusal_to_close` refuses stuck work as
  `DIDNT_COME_TO_THE_WARDEN`, but SDS did raise that work to the Warden. The handoff leaves this
  out on purpose (the Warden's close and retry piece), and the `closing.py` docstring now says what
  happens. The piece that builds closing stuck work needs its own answer.
- **Standards coverage.** No concern outside the handoff's Standards section was touched.

## Rules followed

- **5 (the flow runs one way):** stuck work stays at Release. Nothing moves it back, and no line
  ends Release's round.
- **6 (every stage is accounted for):** Release's line for the round stays unwritten while the work
  is stuck, as choice 1 asks. The `Stuck` entry accounts for where the work stands until the Warden
  acts.
- **9 (a broken change never rolled out):** doesn't apply. Nothing merged, and no rollback is
  involved.
- **10 (two acceptances):** unchanged. `_check_accepted` still runs before the write.
- **11 (the record names who acted):** the `Stuck` entry is by the instance (`self.instance`), and
  `test_a_refusal_adds_one_stuck_entry_naming_the_reply` asserts `stuck.by == flow.instance`.
- **14, 15, 18, 19, 26, 33 (the instance):** don't apply. No setting, process, credential, access,
  or pin changed.
- **16 (SDS checks a step done by hand):** unchanged. A person's reply still raises
  `NotByTheModuleError` before the answer is read.
- **21 (work never waits silently):** the stuck step is an alert. A second step returns an equal
  step and adds nothing (`tests/release/stuck/test_rule_21.py`), and the alarm raises the
  conveyor's step (`tests/instance/stuck/test_on_the_conveyor.py`). The write isn't asked again.
- **23 (a secret never appears in the record):** nothing Release returns holds GitHub's words or the
  reason (`test_rule_23_stuck_holds_none_of_the_reasons_words`). The `Stuck` entry goes through
  `_keep`'s secret screen. A reply whose GitHub reason has a secret's shape still stops the work,
  with no `Stuck` (`tests/release/stuck/test_rule_23.py`).
- **25 (a module acts only on what its work names):** unchanged. The call still may act on the
  member alone and delete nothing. Stuck adds no call.
- **27 (Release puts live the candidate Verify checked):** unchanged. A refusal puts nothing live.
- **28 (SDS only adds to the record):** the conveyor adds one `Stuck` entry and changes nothing.
  A repeated step adds nothing.
- **30 (outside input is checked):** the reply is still read strictly by `put_call.read_reply`, and
  the contract checks what Release gives back, `stuck_on` included.
- **34 (Make can't change Verify's checks):** doesn't apply.
- **35 (the Warden's stop outranks everything):** with the stop set where Release would give stuck,
  the step is `HELD` and nothing is added (`tests/release/stuck/test_rule_35.py`).
- **36 (a rolled-back change is held):** doesn't apply. No rollback is involved.

## Build qualities

1. **Every fact has one home:** GitHub's words stay only in the module's `Replied`. The stuck step's
   reason is `Stuck.said`, the one text `_waits_for_the_warden` also uses.
2. **"Couldn't check" is never "fine":** unchanged. Couldn't check still raises after its last try.
3. **One part does one job:** `_stuck_problems` and `_stuck` are small, single-purpose functions.
4. **Parts talk through a stated contract:** `Returned.stuck_on` is checked by `contract_problems`,
   with four tests that name each problem.
5. **Tests prove behavior, and they run:** 84 new collected cases, and each mutation is caught.
6. **Nothing dead stays:** `GITHUB_REFUSED` and `NoReturn` are removed.
7. **A document says what the code does:** every docstring this change made untrue is updated,
   including the two HQ allowed by amendment.
8. **A standard that matters is checked by a machine:** the contract check refuses a malformed
   stuck outcome on every run.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** every other write answer still raises by
  name. The record's `RefusedStuckError` isn't caught; it raises out of the step.
- **Code Brain 5 (never log or echo secrets):** nothing Release returns, and no entry it causes,
  copies GitHub's words or the reason. The tests assert this, and the `Stuck` entry goes through
  the secret screen.
- **Code Brain 3 (structured JSON logs):** no log line was added.
- **Road `notifications`:** the alert key is `sds:work:<work>:stuck`, with no timestamp or counter.
  `tests/instance/stuck/test_on_the_conveyor.py` asserts it. `instance/alarm.py` is unchanged.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format, types,
  and every `make check` step passed. Tests were written before the code.
