Outcome: done

# Report: Watch and report writes the revert after a failed health read (D-154, the rollback, piece 1)

Branch `hq/p2-s4-watch-revert-write`, from `origin/main` at `1b14e30` (sds #173). `origin/main` hadn't
moved at the final push, so there was nothing to merge.

## What I built

- **`src/sds/watch_and_report/revert.py`** (new) holds the rollback.
  - `rolls_back(given, failing_before)` is true only when `failing_before is False` and this round's
    candidate has no statement.
  - `reverted(given)` builds the `ModuleCall`:
    - The ask is `revert_call.ask(work, merged, before)`. `merged` is the `Made` candidate's commit
      and `before` is its base.
    - The module is the GitHub module (`files_changed_call.MODULE`).
    - It sets `may_act_on=(member,)` and `may_delete=()`.
    - Its call name `REVERT` differs from every other call name in the round.
  - It asks through `calls.asked` and reads the reply strictly with `revert_call.read_reply`.
  - Answers:
    - Done and already there raise `RevertWrittenError(work, round, commit)`.
    - Refused, for any `Why`, raises `RevertRefusedError(work, round, why, githubs_reason)`. The
      error's text gives the fixed `Why` value only, never GitHub's message.
    - Couldn't check is asked again under `this_round.TRIES`, then raises `CouldntCheckError` with
      this call's own tries-used text.
    - A person's reply, an unreadable reply, and an acted-on mismatch raise as `calls.asked` raises
      them.
  - Done and already there count as acting on the member. Refused and couldn't check act on nothing,
    as Release's write counts them.
  - A work with no first entry raises `NoMemberError`.
- **One home for the merged commit (build quality 1).** `read_again._merged` became the public
  `read_again.merged_candidate(given)`, which gives this work's `Made` candidate for this round.
  - It still raises `NothingMergedError` when there's none.
  - The running-commit read and the rollback now both read the merged commit (`.commit`) and the
    commit before (`.base`) through it.
  - Its behaviour is unchanged: the old path also read this work's `Made` for this round with a
    commit, through `round_branches`.
  - `RoundBranch` was not given a base.
- **`health_after.py`.** On a failed read, it returns `reverted(given)` when `rolls_back` is true.
  Otherwise it raises `HealthFailedError` as before.
  - `HealthFailedError`'s text no longer says "the rollback isn't built yet". It now says why
    nothing is rolled back:
    - True: an app already failing is alerted, never rolled back.
    - None: what that calls for isn't built yet.
    - False: only for a candidate with a statement, whose rollback isn't built yet.
- **Ended work.** `reads_again` is false for ended work, so neither the health read nor the
  rollback is reached, and the stage behaves as today.
  - On the conveyor, `is_a_read` and `is_the_health_read` don't match the rollback call (tested).
    So it never waits the set time.
  - A rollback still out when the work ends is asked like any other call, not dropped or blocked. I
    tested this in `tests/orchestrator/close_waiting/test_the_revert.py`.
  - Item 4's stop condition, dropped or blocked, wasn't met, so I didn't stop. See concern 1 for
    what happens after that call.
- **Documents (build quality 7).** I updated these docstrings to say what the code now does:
  - `watch_and_report/__init__.py`, `stage.py`, `health_after.py` and `read_again.py`.
  - `modules/github/__init__.py`: Watch and report asks `revert_call`.
  - `revert_writer.py`: it no longer says "the stage makes that work stuck". It now says Watch and
    report raises its refusals by name, and stuck work there isn't built yet.
  - `orchestrator/conveyor.py`, docstring only: the rollback is a write, not a read. One still out
    when the work ends is asked, and it never waits.
  - `revert_call.py` already said what the code does, so it is unchanged.

## Tests and checks run

- `uv run pytest tests/watch_and_report tests/orchestrator/watch_and_report tests/orchestrator/close_waiting`:
  188 passed.
- Collected count: 12,147, against 12,103 at the base. The rise of 44 comes from new tests only.
  - Two existing parameter cases were removed: `failing_before` False in
    `test_rule_9_a_failed_health_read_never_gives_a_done_line` and in
    `test_failed_raises_holding_whether_it_was_failing_before_the_merge`. They now ask the rollback,
    and the new revert tests cover that case.
  - No test is skipped.
- Pyright (`--pythonpath .venv/bin/python`, as the check runs it): 0 errors.
- Ruff check and format: clean.
- `make check` with `SDS_TEST_DATABASE` set:
  - areas, words, secrets, secret files, pins, exception text and types all passed.
  - tests: failed locally, with 11,106 of 12,147 passed. The failures are:
    - the host's `fe_sendauth` role-login failures (below);
    - `tests/instance/web/test_health.py::test_not_ready_when_no_migration_is_applied`, which hit
      an `OperationalError` from the same role login;
    - `test_the_clean_tree_is_passed`, whose nested run fails on the same logins;
    - `test_a_copy_leaves_out_only_the_proofs`, which failed only because this report wasn't yet
      committed. It passes now that the report is committed.
  - recorded failures: 0 failed.
  - CI is the proof for the tests that log in as their own roles.
- Database-backed fixture tests run locally against `sds_test_hq_w_530` (`tests/decide/`,
  `tests/record/reading/`, `tests/instance/web/client_paths/`, `tests/watch_and_report/`): 287
  passed and 351 errored.
  - Every error is `fe_sendauth: no password supplied`, from a test that logs in as its own role.
    That's the host's `pg_hba`, not this change.
  - Files with those errors: `tests/decide/test_decide_on_the_record.py`,
    `test_the_door_something_happened_on_postgresql.py` and `test_with_the_login_checker.py`.
  - Also every file under `tests/record/reading/` with a database login: `test_an_answered_version`,
    `test_read_the_record`, `test_rule_23` and `test_rule_28`.
  - Also most of `tests/instance/web/client_paths/`: acceptance, reading, add-a-request,
    add-an-answer, the credential and token, and the rule 11, 23, 28, 30 and 31 tests.
  - No file this change touches errored.
- `/code-review` (high) found no correctness bug and four nits:
  - It flagged the rule 36 tests as weak. I strengthened them with a conveyor test (below).
  - Its other three findings are under concerns.
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.

### New tests

- `tests/watch_and_report/test_the_revert.py`:
  - The rollback call, with M and B from the record and `may_act_on=(member,)`.
  - Done and already there raise the written error, naming the revert commit.
  - Refused, for each `Why`, raises the refused error and acts on nothing.
  - Couldn't check is asked again under the next try's name, then raises with this call's names.
  - A person's reply, an unreadable reply, and acted-on mismatches each raise.
  - True, None, and no health read before each raise `HealthFailedError` and ask no rollback.
  - A candidate with a statement raises `HealthFailedError`.
  - Ended work asks no rollback.
- `tests/orchestrator/watch_and_report/test_the_revert.py` (the conveyor):
  - End to end, the run reaches the rollback, records `Called` and `Replied`, and raises
    `RevertWrittenError` twice with nothing added.
  - No line is written, the work stays at Watch and report, and it is past its limit as an alert.
  - The rollback is neither a running-commit read nor a health read.
- `tests/orchestrator/close_waiting/test_the_revert.py`: a rollback still out when the Warden
  closes the work is asked again, not dropped. Then the stage adds its line.
- Rule tests:
  - `test_rule_9.py`: done, already there, refused and couldn't check never give a done line.
  - `test_rule_21.py`: a step run twice gives the same rollback call; after the reply it asks
    nothing and raises the same error; tries are counted.
  - `test_rule_25.py`: the call acts on the member alone and deletes nothing; acted-on and deleted
    mismatches are refused.
  - `test_rule_30.py`: replies about another work, another merged commit or another before, with
    the wrong keys, or not JSON, are refused.
  - `test_rule_36.py` (new file, since the folder had none): every answer raises by name.
  - `test_rule_36.py` also checks on the conveyor that done, refused and no reply add no `Moved`
    entry and no line after the rollback.

### Existing test files changed, and why

- `tests/watch_and_report/conftest.py`: added an additive revert reply builder, answer constants,
  `revert_due()`, and a `reverts=` argument on `station`. The station tells a rollback apart from a
  delete by its ask's keys. Nothing an existing test uses changed.
- `tests/orchestrator/watch_and_report/conftest.py`: added an additive, opt-in
  `Watching.merges_after_a_health_read()`. With it, the scripted Release asks a health read, then
  the write, then its read. It also adds `Watching.reverts`, `reverts_asked()`, and GitHub station
  answers for the write and the rollback. Default behaviour is unchanged.
- `tests/watch_and_report/test_rule_9.py` and `test_the_health_after.py`: the `failing_before`
  False case now asks the rollback, by design, so I removed it from the `HealthFailedError` cases
  and covered it in the new tests.
- `tests/watch_and_report/test_rule_21.py`, `test_rule_25.py` and `test_rule_30.py`: added rule
  tests, as the handoff asks.

## Files changed

- `src/sds/watch_and_report/revert.py` (new)
- `src/sds/watch_and_report/health_after.py`
- `src/sds/watch_and_report/read_again.py`
- `src/sds/watch_and_report/stage.py` (docstring)
- `src/sds/watch_and_report/__init__.py` (docstring)
- `src/sds/modules/github/__init__.py` (docstring)
- `src/sds/modules/github/revert_writer.py` (docstring)
- `src/sds/orchestrator/conveyor.py` (docstring only)
- `tests/watch_and_report/`: `conftest.py`, `test_the_revert.py` (new), `test_rule_9.py`,
  `test_rule_21.py`, `test_rule_25.py`, `test_rule_30.py`, `test_rule_36.py` (new) and
  `test_the_health_after.py`
- `tests/orchestrator/watch_and_report/`: `conftest.py` and `test_the_revert.py` (new)
- `tests/orchestrator/close_waiting/test_the_revert.py` (new)
- This report.

## Self-review

- The revert call's name and ask depend only on the record, so a step run twice gives the same
  call (rule 21). The writer's own refusals stand, and I added no head read.
- No exception is caught more broadly than `CouldntCheck`. That one is re-raised by name with its
  fixed reason, as `branches.py` does.
- No branch reads an exception's text.
- No log line was added.
- `revert.py` narrows types with two `assert`s, as `conveyor.py` does. Each rests on an invariant
  that `Candidate` or `RevertAnswer` already enforces.

## Concerns

1. **A rollback that lands after the work ended isn't named in the line.** I checked item 4 as
   written: the conveyor neither drops nor blocks a rollback still out when the work ends. It asks
   that rollback, and the writer may write the revert commit.
   - The stage then runs for ended work, reads nothing (D-152), and writes its usual branches-only
     done line. That line doesn't mention the failed health check or the revert commit now on the
     default branch.
   - The record still holds the rollback's `Called` and `Replied` (rule 28).
   - HQ may want a later piece to do one of two things for ended work:
     - name a rollback reply that exists in the line, or raise as `RevertWrittenError` would;
     - or decide that a rollback is never asked again once the work ends.
   - The handoff kept the ended stage exactly as today, so I didn't change it.
2. **Two docstrings outside the allowed files are now stale.**
   - `src/sds/modules/health/__init__.py` says "The rollback and the hold after a failed check come
     in later pieces".
   - `src/sds/release/failing_before.py` says its answer is only kept "in the error it raises".
   - Both now also pick whether the rollback is asked. The stop points don't allow editing these
     files, so a later piece should update them (build quality 7).
3. **The `None` case (D-157) is left as `HealthFailedError`**, as the handoff directs. Its text now
   says "what that calls for isn't built yet".
4. **Local `make check` doesn't reach `all checks: passed`**, only because of the host's
   `fe_sendauth` role-login tests listed above. CI is the proof for those.

## Rules followed

- **5** (the flow runs one way): the rollback never moves the work back. Every answer raises by
  name, and the work stays at Watch and report. The rule 36 conveyor test checks that no `Moved`
  entry is added.
- **6** (every stage is accounted for): no done line is given after a failed health read. The work
  waits and is alerted, so Watch and report is never skipped. Ended work keeps its existing line.
- **21** (never waits silently; a retry is safe): each new error leaves the work at Watch and
  report, alerted past its limit (conveyor test).
  - The call is the same on a step run twice. After the reply, nothing is asked again and the same
    error is raised.
  - Couldn't check is retried up to `TRIES` tries.
  - The rollback never hits the running-commit read's wait.
- **25** (a module acts only on what the work names): `may_act_on=(member,)` and `may_delete=()`.
  The ask names the work, M and B before anything is sent. A reply that acted on or deleted anything
  else raises `ActedOnError`.
- **30** (check everything from outside): the reply is read strictly with
  `revert_call.read_reply`, only when the module itself gave it. Another work, other commits, wrong
  keys, or text that isn't JSON raise `CouldntCheckError`.
- **9** (a breaking change never successfully rolled out): a failed health check never gives a done
  line, with or without a rollback. The rollback is asked, and the Warden still decides what
  follows.
- **10** (two acceptances): doesn't apply. This piece is after Release and accepts nothing.
- **27** (Release puts live the exact candidate Verify checked): doesn't apply. The rollback reads
  the same `Made` candidate whose commit Release merged.
- **36** (a rolled-back change is held): nothing in this piece asks Release or Make again (tested).
  The hold itself is a later piece (D-156).
- **11** (the record names who acted): the reply's actor is checked to be the module, and the
  conveyor records `Called` and `Replied` with their actors.
- **28** (only adds to the record): no entry is edited. The stage adds nothing on a raise, which
  the conveyor test checks.
- **18** (no instance holds the full hosting credential): doesn't apply. Nothing here touches the
  landlord or the hosting credential.
- **23** (a secret never appears in a log or the record): the call carries no credential, since the
  writer holds the token. The error text names no reply body, and GitHub's message is kept as a
  field only.
- **35** (the Warden's stop outranks everything): unchanged. The conveyor reads the stop before
  every step, including the rollback's.

## Build qualities

1. One home: `read_again.merged_candidate` is the one reader of the merged commit and the commit
   before. The call name, the tries text and the module name each live in one place.
2. Couldn't check is never "fine": the module's couldn't check is retried, then raised. An
   unreadable reply raises `CouldntCheckError`.
3. One part, one job: `revert.py` (about 130 lines) holds only the rollback.
4. Parts talk through a stated contract: the call goes through `calls.Ask` and `asked`, and
   `stage_contract` checks it. The reply goes through `revert_call`'s strict read.
5. Tests prove behaviour and run: 188 tests in the touched folders pass, including end-to-end
   conveyor tests.
6. Nothing dead stays: `read_again._merged` was replaced, not left beside the new helper.
7. Documents say what the code does: the docstrings were updated. Concern 2 lists the two stale
   docstrings outside the allowed files.
8. A standard that matters is machine-checked: the rule tests are named `test_rule_<n>` and run in
   `make check`.

## Standards followed

- **Code Brain 5 (never log secrets or bodies):** the revert call carries no credential. Neither
  error's text holds a reply body. `RevertRefusedError` keeps GitHub's scrubbed reason as a field
  and leaves it out of its text.
- **Code Brain 4 (never swallow an exception):** every answer this piece doesn't name raises by
  name. The one `except CouldntCheck` re-raises `CouldntCheckError` by name.
- **Code Brain 3 (structured JSON logs):** no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:**
  - Ruff check and format are clean.
  - Pyright reports 0 errors.
  - `make check`'s own checks pass, apart from the host-only database login failures.
  - The tests are behavioural, and none is skipped.
