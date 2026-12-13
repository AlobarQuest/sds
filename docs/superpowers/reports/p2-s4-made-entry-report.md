Outcome: done

# Report: the conveyor records `Made` from Make's return (piece L5b2a)

Worker W-563. Branch `hq/p2-s4-made-entry`, based on `origin/main` at `97ac8f5` (merged again before the
final push: already up to date).

## What I built

1. **`Outcome.MADE`** ("the candidate is made") in `orchestrator/entries.py`, beside `HELD`, not in
   `ENDS_A_STAGE`.
2. **`Making(reply: str, candidate: Candidate)`** in `stage_contract.py`, and **`Returned.made: Making | None`**,
   documented in `Returned`'s docstring beside `held`: given only with `Outcome.MADE`; the conveyor records
   `Made` by the module whose reply it rests on, and not `line`; recording it doesn't end Make.
3. **`contract_problems`** refuses `MADE`'s cases, each with a fixed-word constant beside the `HELD_...` ones:
   - `NOT_MAKE`: `MADE` at any stage but Make.
   - `MADE_ON_NOT_MADE`: `made` with any other outcome (checked first, so a stuck or held return carrying
     `made` gets this reason, not a stuck or held one).
   - `MADE_WITH_MORE`: `MADE` with a call, names, facts, `stuck_on`, or `held`.
   - `MADE_ON_NO_REPLY`: `made` names no `Replied` to this stage's own call in this round (also when `made`
     is missing or isn't a `Making`).
   - `MADE_ON_A_REPLY_NOT_A_MODULES`: the named reply's actor isn't a module (rule 22).
   - `MADE_IN_A_MADE_ROUND`: the round already has a `Made` (read through `place.round_candidate`, the one
     home for "this round's `Made`").
   - `MADE_NO_CANDIDATE`: the candidate isn't a `Candidate` (its own `__post_init__` checks its shape).
   `MADE` still needs a line, as `STUCK` and `HELD` do.
4. **`Orchestrator._made`** in `conveyor.py`, dispatched beside `_held` and `_stuck`: builds `Made(work, stage,
   round, by=<the named reply's by>, at=now, candidate=...)` and keeps it through `_keep`. The reply is found by
   `stage_contract.made_on`, which shares `_named_reply` with the contract, so the conveyor and the contract
   read the same reply. **Step kind: `StepKind.RAN`.** No clearer kind exists, and recording `Made` doesn't
   end Make or wait on anyone; the stage runs again on the next step, as after any call placed.
5. **Samples and conformance:** neither lists outcomes or `Returned` shapes (`samples.py` already holds a
   `Made` sample), so neither changed. `make/__init__.py`'s docstring keeps "Not settled" and adds only that
   the stage gives back `Outcome.MADE` and the conveyor records the `Made` from it.

Two small changes the work needed, both inside the files I own:
- **`_run` was split.** Adding the `MADE` branch put `_run` over Ruff's complexity limit (C901, 11 > 10).
  The part after the contract check moved, unchanged, into `_keep_what_it_gave_back`, with the docstring
  text that describes it. Behavior is unchanged; the whole orchestrator suite passes. This touches
  `conveyor.py` beyond `_made` and its dispatch line, but only to move code.
- **One reply lookup.** `_stuck_problems`, `_is_a_failed_health_read`, and `_is_the_reverts_read` each
  repeated "the reply to this stage's call named X in this round". They now use the new `_named_reply`
  (build quality 1). Their tests, the stuck and held contract tests, pass unchanged.

## Tests and checks run

New tests, all in `tests/orchestrator/made/` (54 tests), written before the code and seen failing on import
first:
- `test_the_contract.py`: unit tests of `contract_problems` for each refusal in item 3, one test (or
  parametrized set) each, plus the accepted case, an earlier round's `Made` not blocking this round's, a missing
  `made`, and a blank line.
- `test_the_conveyor.py`: a stage stand-in at Make calls a module and returns `MADE` naming that reply. It
  gets one `Made` whose `by` is the module's actor, with the candidate it returned. Recording it writes no
  Make line; the next step's `DONE` writes it, and Verify's given holds the `Made`. Each refusal records
  nothing and names its reason in the step. `MADE` at Decide or Verify is refused.
- `test_rule_11.py`, `test_rule_21.py`, `test_rule_22.py`, `test_rule_28.py`: see Rules followed.

The stage stand-in is the existing `ScriptedStage` with a script (`calls_then_makes` in the new
`conftest.py`), on the existing `Flow` and `ScriptedStation`.

Checks:
- `ruff check`, `ruff format --check`, types (pyright through `sds.checks.own_checks`), areas, words,
  secrets, secret files, pins, exception text: all passed.
- `tests/orchestrator tests/make tests/verify tests/watch_and_report tests/release tests/record`: every test
  passes except the PostgreSQL ones that log in as the record's own roles. They fail here with
  `fe_sendauth: no password supplied`; this host's `pg_hba` trusts only `devon` over TCP, as earlier workers'
  reports note. I checked that every failure and error has that cause; none is in the new tests or the code I changed. I
  created `sds_test_hq_w_563` for `SDS_TEST_DATABASE`. CI is the proof for those tests.
- Collected tests: **15,624** (`pytest --collect-only`).
- Local `make check` on the report commit: every line passed except `tests`, which failed only on the
  PostgreSQL role logins above, with `recorded failures: 0 failed`.
- **CI on PR #205** (run 49055450369), `make check`: `tests: passed (15624 tests collected, 15624 passed ...)`,
  `recorded failures: 0 failed`, `areas: passed (1198 files of code)`, `words: passed (1207 files)`,
  `secrets: passed (1432 files, and 2962 versions of files and 235 commits)`, `all checks: passed`.
- `code-standards risk --repo .`: `normal`, so no vendor-review.
- `/code-review` (medium) gave two nits. I applied neither:
  - "`Made` can rest on any module reply in the round, not only the write's." The handoff puts this out of
    scope: which reply kinds a stage may rest `Made` on, beyond "a module's reply in this round", is the
    stage's own check (L5b2c).
  - "`MADE` could come after Make's line is written." It can't. Once Make's line is written the work moves
    on, and Make doesn't run again in that round. `given.ended` is about a cancel or close, not a line.

Pre-authorized assertion changes: **none were needed.** `tests/orchestrator/test_rule_5.py` and
`tests/orchestrator/came_to_the_warden/test_rule_5.py` parametrize over `Outcome`, so they gained `MADE`'s
cases with no assertion changed. Both pass.

## Files changed

- `src/sds/orchestrator/entries.py`: `Outcome.MADE`.
- `src/sds/orchestrator/stage_contract.py`: `Making`, `Returned.made`, the `MADE_...` and `NOT_MAKE`
  constants, `_made_problems`, `made_on`, `_named_reply`, and the three lookups moved onto `_named_reply`.
- `src/sds/orchestrator/conveyor.py`: `_made`, its dispatch, and the `_keep_what_it_gave_back` split.
- `src/sds/make/__init__.py`: docstring.
- `tests/orchestrator/made/` (new): `conftest.py`, `test_the_contract.py`, `test_the_conveyor.py`,
  `test_rule_11.py`, `test_rule_21.py`, `test_rule_22.py`, `test_rule_28.py`.
- This report.

## Self-review

- The conveyor writes `Made`, never the stage. The stage gives back only a call name and a candidate, and
  `by` comes from the reply in the record.
- Checking `made` before the stuck and held branches means a `STUCK` or `HELD` return carrying `made` gets
  one clear reason, not a misleading stuck or held one.
- The second-`Made` refusal is the contract's, so a retry of the step is refused before the record is
  touched. The record's own key (`Made.name` is fixed) would also stop a second, different `Made` with a
  `ConflictError`; `test_rule_28` proves the kept one never changes.
- The refusal texts are fixed words. None repeats a reply's data or the candidate.

## Concerns

- **The `_run` split** moves code in `conveyor.py` beyond item 4's lines. It was needed to keep Ruff's
  complexity check passing, and behavior is unchanged. If HQ would rather have had a question first, this
  is the place.
- **The `_named_reply` refactor** changes three existing functions in `stage_contract.py`, a file I own,
  with no change to behavior.
- **Local PostgreSQL** (host `pg_hba`): see above. CI is the proof for those tests.
- No disagreement between the handoff's rules and this repository's `CLAUDE.md` or code. No concern falls
  outside the Standards section.

## Rules followed

- **5** (the flow runs one way): `MADE` isn't in `ENDS_A_STAGE`, so it never reaches `next_move`. The
  rule 5 tests that parametrize over `Outcome` (`tests/orchestrator/test_rule_5.py`,
  `came_to_the_warden/test_rule_5.py`) pass with `MADE`'s cases.
- **6** (every stage is accounted for): recording `Made` writes no Make line. The next step's `DONE` does
  (`test_the_conveyor.py::test_recording_made_doesnt_end_make_and_the_next_steps_done_writes_its_line`).
- **11** (the record names who acted): `Made.by` is the replying module's actor.
  `test_rule_11.py::test_rule_11_made_names_the_module_that_replied`.
- **21** (any step can run twice without harm): `test_rule_21.py::test_rule_21_running_the_made_step_again_records_no_second_made`.
  The time limit itself is unchanged: `Made` holds no time-limit state.
- **22** (a model's reply can never give a candidate): `test_rule_22.py::test_rule_22_made_naming_a_models_reply_is_refused_and_records_nothing`,
  plus the contract test over every non-module actor kind.
- **23** (secrets): no secret is handled. `_keep`'s secret screen still runs on the `Made`, and the refusal
  texts are fixed words.
- **28** (only adds to the record): `test_rule_28.py::test_rule_28_another_candidate_for_the_round_leaves_the_kept_made_as_it_was`.
- **30** (what arrives from outside is checked): `Made` rests only on a reply already in the record, which
  `reply_problem` and the record checked when it arrived. The candidate's shape is checked by `Candidate`,
  and its type by the contract (`MADE_NO_CANDIDATE` tests).
- **34** (Make can't change what Verify checks): no model is called here. `Made` holds only a candidate,
  which holds nothing that picks or tunes a check.
- **35** (the Warden's stop): unchanged. `_run` is reached only after the stop is read; existing rule 35
  tests pass.
- **37** (a model's budget): no model is called. The budget check before `_run` is unchanged.

## Build qualities

1. One home: "the reply named X in this round" is now `_named_reply` alone, shared by the contract and the
   conveyor (`made_on`). "This round's `Made`" is `round_candidate`.
2. Couldn't check isn't fine: not applicable; nothing here gives a three-way answer. The contract refuses
   anything it can't confirm.
3. One part, one job: `_made_problems` checks, `_made` records, and `_keep_what_it_gave_back` dispatches.
4. A stated contract, checked: `Returned.made` is documented and `contract_problems` checks it. Tests cover
   each refusal.
5. Tests prove behavior and run: 54 new tests, run through the real `Orchestrator`.
6. Nothing dead stays: the three inline lookups that `_named_reply` replaced are gone.
7. Documents match the code: the `Returned`, `_run`, and `make/__init__.py` docstrings were updated.
8. Machine-checked: the contract is checked on every step, and the new tests run in `make check`.

## Standards followed

- **Code Brain 4** (no swallowed exception): no exception is caught. `_keep` turns a secret refusal into a
  stop, as before.
- **Code Brain 5** (no secrets echoed): the refusal texts are fixed constants, and none repeats reply data
  or the candidate.
- **Code Brain 3** (structured logs): no log line was added.
- **`linting-formatting`, `ci-gate`, `testing-strategy`**: Ruff lint and format pass, with no suppression
  comment added. The C901 limit was met by splitting the function, not by suppressing the warning. The
  tests are behavioral and run in `make check`.
