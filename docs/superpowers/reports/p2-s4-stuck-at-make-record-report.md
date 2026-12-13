Outcome: done

# Report: stuck and waiting at Make, the record and the Warden's acts (D-165 A; piece L5b1)

Branch `hq/p2-s4-stuck-at-make-record`, on `origin/main` at `8d1d093` (sds #202). `origin/main`
hadn't moved when this report was written.

## What I built

1. `RETRY_NAMES[Stage.MAKE]` is `(Stuck, Replied)`, and its comment names D-165. So `STUCK_AT` holds
   Make, and a retry at Make never names a stop: `names_a_stop_at(Stage.MAKE, …)` is False for every
   name. Because of that, a stuck entry at Make may be named "2", which is a stop's name only at
   Watch and report.
2. A new helper, `entries.stages_said(stages, last_joined_by="or")`, says stages in the flow's
   order ("Make, Release, or Watch and report"). The refusals that name where work is stuck or
   waits now build their words with it from the stages' one home:
   - `Stuck`: "work is stuck only at Make, Release, or Watch and report", from `STUCK_AT`.
   - `Retried`: "the Warden retries only at Make, Release, or Watch and report", from
     `RETRY_NAMES`.
   - `stage_contract.NOT_A_STUCK_STAGE`: "only Make, Release, and Watch and report give work out
     as stuck", from `STUCK_AT`.
   - `record/retried_check.NAMES_NOTHING_TO_RETRY`: "…nor a kept reply at Make, Release, or Watch
     and report, nor a kept stop at Watch and report…", from `RETRY_NAMES`.
   - `retrying.CantRetry.NOT_STUCK_OR_WAITING`: "…stuck at Make, Release, or Watch and report, or
     waiting at Make or Release past its time limit…", from `STUCK_AT` and `WAITS_AT`.
     Watch and report's narrower case keeps its own words.

   `CantRetry.NOTHING_REPLIED` named Release alone. It now reads "nothing has replied in this round
   where it waits". The blank-name refusal of `Retried` dropped "Release" and reads "a retry names
   the call of the stuck entry or the reply it retries". The docstrings of `entries.py` (`Stuck`,
   `Retried`), `stage_contract.py`, `retried_check.py`, `stuck_check.py`, `retrying.py`,
   `closing.py`, `waiting.py`, `record.py`, `place.py`, and the conveyor's `_waits_for_the_warden`
   now name Make. No conveyor code changed.
3. `waiting.WAITS_AT` is `(MAKE, RELEASE, WATCH_AND_REPORT)`. I added `is_waiting_at_make`, built
   like `is_waiting_at_release`. `refusal_to_retry` takes work waiting at Make as it takes work
   waiting at Release, with the same refusals: a call out, or nothing replied. The close takes it
   through `is_waiting`, unchanged. I wrote the limit-restart test first, and it passed with
   `place.py`'s code untouched: the restart is generic. Only `place.py`'s docstrings changed.
4. `record/samples.py` gained `_stuck_at_make`. It adds the install's call and reply at Make in
   round 3, the stuck entry naming that reply, the Warden's retry naming the stuck entry, and a
   retry at Make in round 1 naming the samples' existing `build` reply (a retry of waiting work).
   `record/conformance.py` gained two points:
   - `_a_stuck_at_make_naming_no_reply_in_its_place_is_refused`: a reply of the name is kept at
     Release and in another round.
   - `_a_retry_of_a_stuck_entry_at_make_is_taken`: the name is "2", so a record that reads a number
     as a stop's name at every stage fails.

   I renamed the existing helper `_revert_and_its_reply` to `_a_call_and_its_reply`, since both
   stages use it now.
5. `stage_account.py` is unchanged. Make's close account stays "what Make had made" until L5b2
   gives Make calls to name.

## Tests and checks

### Rule tests first, failing against the base

The rule tests and the other new tests went into commit `cd7a8a0`, before any code change. Run
against the base code, they gave 64 failed, 14 passed, and 4 errors. The 4 errors are the
PostgreSQL cases of rule 28, which fail on this host's login. The failures by kind:

- 25 `AssertionError`, and 8 more assertion failures on what the acts gave back. Examples: the
  Warden's retry of stuck or waiting work at Make refused with `NOT_STUCK_OR_WAITING`; the samples
  holding no Make entries; the refusal texts lacking Make.
- 25 `ValueError: work is stuck only at Release, or at Watch and report`: the base refuses a stuck
  entry at Make on construction.
- 5 `ValueError: the Warden retries only at Release, or at Watch and report`: the base refuses a
  retry at Make on construction.
- 1 `KeyError: <Stage.MAKE>`: `RETRY_NAMES` had no Make entry.

No test failed on an import error. `test_who_may_act.py` reads `is_waiting_at_make` through the
`waiting` module, so the file collects on the base. Its waiting test fails there on the assertion
`waits.is_waiting(...)`, which comes before the new function is reached.

How each rule is proven:

- **Rules 6 and 21** (`tests/orchestrator/stuck_at_make/test_rule_6.py`, `test_rule_21.py`):
  - A stuck entry at Make sets `Place.stuck`. The Warden's retry naming it clears it; a retry of
    another call name doesn't.
  - The retry restarts Make's limit from its own time, for stuck work and for waiting work, both
    through `retry_the_work`. `past_limit` then counts from the retry.
  - A retry after the Warden's close restarts nothing.
  - A new stuck entry at Make is an alert step at once, within the limit. The real `Alarm` sends
    a firing `stuck` alert titled "Work stuck at Make: …" that holds none of the reply.
- **The close** (`test_rule_6.py`, stuck and waiting): the Warden's close at Make is stored at
  Make. The next step adds "nothing was needed, because the Warden closed the work" for Verify and
  Release, adds no line at Make, and moves the work to Watch and report, which finishes.
- **Rule 28** (`tests/record/stuck_at_make/test_rule_28.py`): the record keeps the stuck entry and
  both retries, in memory and on PostgreSQL. It refuses a stuck entry at Make whose reply is
  missing, at Release, or in another round, and adds nothing. Each entry comes back whole from its
  row, and the samples hold all three.
- **Rule 11** (`test_rule_11.py`): only an instance makes the stuck entry, and only the Warden
  makes the retry. The acts' retries of stuck and of waiting work name the Warden the checker
  named.
- **Rules 23 and 30** (`test_rule_23.py`, `test_rule_30.py`): neither the stuck entry, its
  `said`, the record's refusals, nor a refused retry act carries the reply's words or the call
  name. A stuck entry at Make naming a reply at another stage is refused.
- **The contract** (`test_the_contract.py`): stuck from Make passes with a reply to its call in
  this round. It fails with no reply, another call's reply, another round's reply, Release's reply,
  or anything added (a call, names, facts, a hold). Stuck from Intake, Propose, Decide, or Verify
  fails with `NOT_A_STUCK_STAGE`.
- **Who may act** (`test_who_may_act.py`): both acts take stuck and waiting work at Make. A second
  retry within the restarted limit is refused, and so is work at Make within its limit. A call
  that's out, or nothing replied, refuses a retry of waiting work.

### Existing tests changed

Each one pinned the old stage list or its words:

- `tests/orchestrator/stuck/test_the_entry.py`: `test_it_is_refused_at_any_stage_but_…` excludes
  Make now and matches the new words. The test is renamed `…_but_make_release_or_watch_and_report`.
- `tests/orchestrator/stuck/test_the_retry.py`: the same for the retry. `test_it_is_refused_without_a_call_name`
  matches the blank-name words without "Release".
- `tests/orchestrator/retry_after_the_end/test_the_entries.py`: the same two changes. The stage
  test is renamed `test_a_retry_anywhere_but_make_release_or_watch_and_report_is_refused`.
- `tests/orchestrator/stuck_at_watch/test_the_entries.py`: the blank-name words.
- `tests/orchestrator/stuck/test_the_contract.py`: `STUCK_STAGES` holds Make. Its docstring and
  the refusal test are renamed `test_only_make_release_and_watch_and_report_give_work_out_as_stuck`.
- `tests/orchestrator/waiting/test_who_may_act.py`: `test_work_past_its_limit_at_another_stage_is_refused_both_acts`
  excludes Make, and `test_the_new_refusals_say_their_own_text` has the new words.
- `tests/orchestrator/retry/test_retrying.py`: `test_each_refusal_says_its_own_text` has the new
  words.
- `tests/record/test_stuck.py` and `tests/record/test_retried.py`:
  `test_a_row_at_another_stage_cant_be_read` excludes Make. `test_retried.py`'s `REFUSED` has the
  new `NAMES_NOTHING_TO_RETRY` words.
- `tests/record/test_conformance.py`: the broken record `TakesARetryOnlyOfAStuckEntry` now passes a
  retry at Make to the real check. Without that, the samples' retry of waiting work at Make would
  stop the check at `_each_kind_comes_back` as couldn't check, before the point it exists to fail.
  I added three new cases:
  - broken records `TakesAStuckAtMakeOfAReplyAtAnyStage` and `ReadsEveryNumberAsAStop`, each
    failed by its point;
  - `test_a_record_that_takes_no_stuck_entry_at_make_isnt_passed`, which gives couldn't check.

No test is skipped. The base collects 15309 tests and the branch 15388, so +79:

- +82 tests in the two new `stuck_at_make` directories;
- +3 in `test_conformance.py`;
- −6: the Make case leaves six "refused anywhere but Release or Watch and report" lists, because
  Make is now taken. Those lists are in `test_the_entry.py`, `test_the_retry.py`,
  `retry_after_the_end/test_the_entries.py`, `test_stuck.py`, `test_retried.py`, and
  `waiting/test_who_may_act.py`. `STUCK_STAGES` moves Make from one list to the other, so its
  count doesn't change.

### Results

- `uv run pytest tests/orchestrator tests/record` without a database: every test that needs no
  database passes (3645). The rest are errors because `SDS_TEST_DATABASE` isn't set.
- With `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_561`: 3645 passed, 10
  failed, and 684 errors. All 694 are `fe_sendauth: no password supplied`, because the fixtures log
  in as their own roles and this host trusts only `devon`. That includes the 4 PostgreSQL cases of
  `tests/record/stuck_at_make/test_rule_28.py`, every PostgreSQL case in `tests/record/` and
  `tests/orchestrator/`, and `test_engine.py`, `test_migrations.py`, and `test_rule_29.py`. CI is
  the proof for those.
- To get some local proof on PostgreSQL anyway, I ran a throwaway script (deleted) as `devon`
  against my test database. It migrated the database, then:
  - ran `check_record(PostgresRecord(...))`: "the record meets its contract: passed (20 points)",
    with the samples' stuck entry and two retries at Make included;
  - added a stuck entry at Make naming no reply: refused, nothing kept;
  - added the stuck entry, its retry, and a retry naming a reply: all read back equal.
- `ruff check` and `ruff format --check`: passed.
- `make check` with `SDS_TEST_DATABASE` set, on the committed tree, ended `all checks: failed:
  tests`:
  - These passed: lint, format, and types (1184 Python files); recorded failures (0 failed);
    areas; words; secrets; secret files; pins; and exception text.
  - Tests: 15388 collected and 14236 passed. The PostgreSQL-backed tests couldn't log in on this
    host.
  - One test reported as failed: `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`.
    It runs `make check` again on a clean copy. In that copy one test failed,
    `tests/instance/web/test_health.py::test_not_ready_when_no_migration_is_applied`. That test
    logs in as the `running` role and fails here with `fe_sendauth`, whatever the branch: neither it
    nor the instance area is touched by this change.
  - CI is the proof for both.
- `code-standards risk --repo .`: `normal`, so no vendor review was needed.
- `/code-review` (medium, the four commits on `8d1d093`): no correctness bugs. It raised four nits:
  - three stale docstrings outside this piece's files (see Concerns);
  - `NOT_A_STUCK_STAGE` joins the stages with "and", and "Watch and report" holds an "and". I kept
    it: it's the existing sentence's form, and the stage name is capitalised.

## Files changed

- `src/sds/orchestrator/`: `entries.py`, `stage_contract.py`, `waiting.py`, `retrying.py`,
  `closing.py` (docstring), `record.py` (docstring), `place.py` (docstrings only),
  `conveyor.py` (the one docstring).
- `src/sds/record/`: `retried_check.py`, `stuck_check.py` (docstring), `samples.py`,
  `conformance.py`.
- New: `tests/orchestrator/stuck_at_make/` (conftest and 8 test files) and
  `tests/record/stuck_at_make/test_rule_28.py`.
- Changed: the existing tests listed above.
- This report.

## Self-review

- No code branches on an exception's text. The conformance point catches `RefusedStuckError` and
  `RefusedRetriedError` by type, as its neighbours do.
- `stages_said` reads `ORDER`, so a stage set's words follow the flow. For example,
  `NOT_STUCK_OR_WAITING` takes Make and Release from `WAITS_AT` less Watch and report, whose retry
  has its own narrower rule.
- `retry_the_work._Retry.made` already names `place.replied` for waiting work at any stage, and the
  conveyor already raises stuck work at any stage. So no other file had to change for behavior.
- Close at Make: `close_the_work` uses `stage_account` as today, and the conveyor's
  `_after_the_end` writes the Verify and Release lines. The test runs it end to end on the flow.

## Concerns

- **Stale docstrings outside this piece's files** (build quality 7). Three docstrings still name
  only Release and Watch and report where work is stuck, waiting, or retried:
  - `src/sds/orchestrator/retry_the_work.py` (module docstring) and
    `src/sds/orchestrator/close_the_work.py` (module docstring): both listed in the stop points as
    files not to change;
  - `src/sds/record/errors.py` (`RefusedRetriedError`) and `src/sds/instance/web/wardens_paths.py`
    (module docstring): not in this piece's list.

  No behavior depends on them, so I didn't stop to ask. They should be fixed in L5b2 or a small
  follow-up.
- PostgreSQL record tests can't log in on this host (`fe_sendauth`). CI is the proof for them, and
  my local PostgreSQL proof is the throwaway conformance run above.
- `tests/orchestrator/stuck_at_make/test_rule_21.py` imports the alarm's made-up hub, `Setup`,
  `HELD_EVERY`, `HOST`, and `MADE_UP_TOKEN` from `tests/instance/conftest.py` to drive the real
  `Alarm` (D-135, "raised by the alarm at once"). `tests/change_manager/conftest.py` already imports
  from `tests.instance` the same way.

## Rules followed

- **5 (the flow runs one way)**: a close at Make moves forward to Watch and report, and a retry
  stays at Make in its round. Nothing returns to Decide.
- **6 (every stage is accounted for)**: work closed at Make gets "nothing was needed" lines at
  Verify and Release, and Make's close holds its account (`stage_account`, unchanged). A stuck
  entry stands in for Make's line until the Warden acts. `test_rule_6.py` proves both.
- **21 (work never waits silently)**: stuck work at Make is an alert step at once, and the alarm
  sends it. Waiting work at Make is past its limit and raised. A retry restarts Make's limit, and a
  retry with no effect restarts nothing. A retry sent again within the restarted limit is refused
  and adds nothing. `test_rule_21.py` and `test_who_may_act.py` prove these.
- **30 (outside input is checked)**: a stuck entry at Make is taken only when its reply is in the
  record at its work, stage, and round. The stage contract refuses stuck naming another round's or
  another stage's reply. `test_rule_30.py`, `test_rule_28.py`, and `test_the_contract.py` prove
  this.
- **9 (a break can be rolled back)**: doesn't apply. Nothing at Make is live, and no rollback is
  touched.
- **34 (Make can't change what Verify checks)**: doesn't apply. No Make command or Verify check is
  touched; Make's stage is L5b2.
- **36 (a rolled-back change is held)**: doesn't apply. Holds are unchanged, and a retry at Make
  never names a stop or a hold.
- **11 (the record names who acted)**: a stuck entry at Make is the instance's, and a retry the
  Warden's. Others are refused. `test_rule_11.py` proves this.
- **28 (SDS only adds to the record)**: the record keeps the new entries in memory and on
  PostgreSQL, refuses a stuck entry at Make naming no reply, and adds nothing. A correction is a
  new entry: a retry. `tests/record/stuck_at_make/test_rule_28.py` and the conformance points prove
  this.
- **37 (a model's work has a budget)**: doesn't apply. A retry isn't a failed round, so rule 37's
  count doesn't move. No model is called.
- **23 (a secret never appears in the record or a log)**: the stuck entry and its `said` hold only
  the stage and the call name. The record's refusals and the retry act's refusal hold none of the
  reply. `test_rule_23.py` proves this.
- **35 (the Warden's stop outranks everything)**: unchanged. The conveyor reads the stop before it
  reads stuck work, and a retry after a stop restarts nothing.

## Build qualities

1. **One home**: the stages where work is stuck, is retried, or waits live in `RETRY_NAMES`,
   `STUCK_AT`, and `WAITS_AT`. The refusals build their words from them with `stages_said`. Some
   docstrings still say the stages in prose.
2. **"Couldn't check" isn't "fine"**: a record that refuses the samples' Make entries gives
   couldn't check, not passed (`test_a_record_that_takes_no_stuck_entry_at_make_isnt_passed`).
3. **One part, one job**: `is_waiting_at_make` is one line beside `is_waiting_at_release`, and
   `stages_said` does one thing.
4. **Stated contract, checked**: the stage contract and the record's conformance check both cover
   Make now.
5. **Tests prove behavior and run**: the base results are above. Every new test runs, and none is
   skipped.
6. **Nothing dead**: nothing was left unused. The renamed conformance helper is used by both
   stages.
7. **Documents match code**: the docstrings in this piece's files name Make. Four out-of-scope
   docstrings don't yet (see Concerns).
8. **Machine-checked standards**: the conformance points are the record's machine check for Make.

## Standards followed

- **Code Brain 5 (never log or echo secrets)**: no refusal or `said` text carries a reply's text
  (`test_rule_23.py`, and the conformance `refused` probe for `WORDS`).
- **Code Brain 4 (never swallow an exception)**: the one new `except`, in the conformance point,
  returns the refusal as the point's problem, named, as its neighbours do. Nothing is dropped.
- **Code Brain 3 (structured JSON logs)**: no log line was added.
- **`linting-formatting`**: `ruff check` and `ruff format --check` pass.
- **`ci-gate`**: `make check` is run as the repository owns it. CI runs the PostgreSQL tests.
- **`testing-strategy`**: rule tests were written first, show behavior, and use the flow's real
  record checks and the real alarm.
