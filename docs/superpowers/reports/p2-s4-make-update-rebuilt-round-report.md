Outcome: done

# Report: Make for Update in a round rebuilt because the default branch moved (step 4)

Worker W-574. Branch `hq/p2-s4-make-update-rebuilt-round`, based on `origin/main` at `54b5c7d`
(sds #214). `origin/main` hadn't moved when I last fetched it.

## What I built

These are tests only. The tests show that the real `MakeStage` for a dependency update works in
round 2, the round rebuilt after Release found that the default branch moved. Every new test passed
on the base, before anything else changed. No source changed except one docstring.

1. **Helpers** (`tests/make/stage/conftest.py`):
   - Each helper that names a round now takes a `round` parameter, defaulting to 1:
     `start_asked`, `start_reply`, `round_asked`, `write_reply`, `_at`, and `message(round)`.
     `MESSAGE` is now `message()`.
   - `AtMake` has three new fields: `round` (default 1), `head` (default `HEAD`), and `earlier`.
     `earlier` holds the entries from round 1's move into Make up to the move into Make in this
     round.
   - Every chain helper now replies at `self.head` and names `self.round`.
   - `made()` now takes its candidate from the write's commit, on `self.head`. In round 1 that
     equals `CANDIDATE`, so every existing test is unchanged. It asserts that the write has a
     commit.
   - New helper `rebuilt_round_2(head)` builds the round-1 record the way the conveyor writes it:
     - Make's calls and replies through the removal, at `HEAD`
     - Make's done line and its `Made`
     - Verify's move and done line
     - the client's `Accepted`
     - Release's move, and its failed line carrying `THE_DEFAULT_BRANCH_MOVED`
     - the `Moved` into Make in round 2

     A test checks with `where_it_stands` that round 2 is in `rebuilt_rounds`.
2. **New tests** in `tests/make/stage/rebuilt/`. Its `conftest.py` holds the round-2 values written
   out: `NEW_HEAD`, `NEW_COMMIT`, round 1's and round 2's branch, and the round-2 `WRITTEN` answer.
3. **Docstrings**:
   - `tests/orchestrator/nothing_left/conftest.py` now says that it's Make for a change whose
     rebuild isn't built, so a scripted Make stands in.
   - In `src/sds/make/__init__.py`, "Takes in" now says the head is read at Make in each round,
     including a round rebuilt because the default branch moved.

### New tests (14 collected)

`tests/make/stage/rebuilt/test_the_stage.py` (the real `MakeStage`, given a hand-built record at Make
in the rebuilt round 2):
- `test_round_2_is_the_rebuilt_round`: `where_it_stands` gives Make, round 2, and `rebuilt_rounds == (2,)`.
- `test_round_1s_head_reply_doesnt_answer_round_2`: the record holds a reply to the head read from
  round 1, and the stage still asks the head read again in round 2.
- `test_each_call_in_round_2_is_asked_by_its_own_name_on_the_new_head`: the head read, spec form,
  start, install, close, write, and removal are each asked under the call's own name. None is a
  "try 2". Each ask equals the expected one built from round 2 and the new head.
- `test_each_call_in_the_quiet_end_is_asked_by_its_own_name_on_the_new_head`: the lock read is
  asked at the new head, and then the removal.
- `test_no_ask_in_round_2_names_round_1s_base_or_branch`: no ask holds round 1's base or round 1's
  branch (D-141).
- `test_the_rounds_write_names_round_2_and_its_message`: the write asks for work-1, round 2, on the
  new head, with the message "SDS's update for work-1, round 2".
- `test_a_write_reply_naming_round_1s_branch_isnt_read_in_round_2`: a written reply on round 2's
  branch gives `MADE`. The same reply naming round 1's branch is read as couldn't check, and the
  write is asked again as try 2.
- `test_a_written_commit_gives_made_on_the_new_head`: `MADE`, with candidate
  `(NEW_COMMIT, NEW_HEAD)`. The contract checks find no problem.
- `test_once_the_launch_is_removed_make_is_done_on_the_new_head`: Make's done line names the new
  commit and the new base.
- `test_the_approved_version_at_the_new_head_ends_the_work_quietly[removed]` and `[already gone]`:
  `NOTHING_NEEDED`, with `ALREADY_AT_THE_APPROVED_VERSION`, naming the new base and saying the
  launch was removed or was already gone (D-165).
- `test_another_version_at_the_new_head_is_stuck_on_the_lock_read`: the work is stuck on `LOCK`,
  with `LOCK_STUCK_LINE`.
- `test_round_2_places_no_model_call`: every call the stage gives back in round 2 is a `ModuleCall`.

`tests/make/stage/rebuilt/test_rule_37.py`:
- `test_rule_37_make_for_an_update_in_the_rebuilt_round_places_no_model_call` runs **at the
  conveyor level**. The handoff allowed this test at the stage level instead; it runs on the conveyor
  because the existing `Making` flow and `release_fails_once_with_the_fact` were enough, with no new
  infrastructure.
  - The real `MakeStage` runs round 1 on the conveyor. Scripted Verify and Release follow, and
    Release fails in round 1 saying the default branch moved. The conveyor itself writes the move
    into Make in round 2.
  - The budget is `Budget(attempts=3, cost=0)`. The test asserts that this budget refuses a model
    call at round 2's place, so placing a model call would stop the work.
  - In round 2, Make reads `NEW_HEAD` and runs to its done line. Results:
    - Make's lines are DONE in rounds 1 and 2.
    - The `Made` entries are round 1 on `HEAD` and round 2 on `NEW_HEAD` with `NEW_COMMIT`.
    - No `ModelCall` was placed, and there is no `Stopped`.

## Tests and checks run

- `uv run pytest -q tests/make`: 327 passed (313 before this change, plus 14 new).
- `uv run pytest -q tests/make tests/orchestrator` without a database: every test that doesn't need
  PostgreSQL passed. The 23 errors were the PostgreSQL tests, with `SDS_TEST_DATABASE` unset.
- `pytest --collect-only` with `SDS_TEST_DATABASE` set: **16,642 tests collected** on `55911ff`
  (16,628 on `54b5c7d`, plus 14). The final `make check` ran in CI on the PR. Its figures are below.
- Ruff check and format: clean on every changed file.
- `code-standards risk --repo .`: **normal**, so `vendor-review` wasn't needed.
- `/code-review` (medium, the branch's commits): no correctness bugs, and three nits.
  - The branch test showed only the retry. I added a control: the same reply on round 2's branch
    gives `MADE`.
  - `made()` could build a candidate with no commit. It now asserts the write has a commit.
  - `round` shadows the built-in. I kept it: the source names this field `round` on `StartAsk`,
    `RoundAsk`, and every entry, and the helpers take the same name.
- Local `make check` on `e02ca9c` with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_574`:
  `recorded failures: 0 failed`, `areas: passed (1253 files of code)`, `words: passed (1262 files)`,
  `secrets: passed (1497 files, and 3124 versions of files and 247 commits)`,
  `secret files: passed`, `pins: passed`, and `exception text: passed`. It ended with
  `all checks: failed: tests`, because this machine's PostgreSQL asks for a password over TCP
  (`fe_sendauth: no password supplied`). The record conftest also refuses a socket address. I
  didn't change the server's authentication or use a credential, so the PostgreSQL tests ran only
  in CI; the CI figures are below. Every other test ran locally (see above).
- Test database: `sds_test_hq_w_574`. I created it for this run and dropped it after.

## Files changed

- `tests/make/stage/conftest.py`: the helpers.
- `tests/make/stage/rebuilt/conftest.py` (new).
- `tests/make/stage/rebuilt/test_the_stage.py` (new).
- `tests/make/stage/rebuilt/test_rule_37.py` (new).
- `tests/orchestrator/nothing_left/conftest.py`: docstring only.
- `src/sds/make/__init__.py`: docstring only.
- This report.

Commits: helpers (`4e65448`), tests (`e67b4cc`), docstrings (`b72adb3`), review fixes to the tests
and helpers (`55911ff`), and this report.

## Self-review

- Every new test passed at the base, so Make for Update behaves correctly in a rebuilt round. None
  hit a stop point. No source changed except the one docstring. No existing assertion changed. No
  failure is recorded.
- Each call's name, the round-2 message, the branches, and the heads are written out in the tests,
  not read from the code under test. The branch strings are `round_branch`'s output for `work-1`,
  copied as literals.
- Each step test builds its own fresh `rebuilt_round_2` record, so no test changes another's state.
- Small choices I made:
  - `requested` and `proposed` got no round parameter. Both are always round 1, the round where the
    work arrived and was approved, including when Make runs in round 2. A parameter no caller uses
    would be dead code (build quality 6).
  - I didn't parameterize the `BRANCH` and `WRITE_ANSWERS` constants. The round-2 written answer is
    in the rebuilt conftest.
  - The record helper lives in the Make stage's conftest, beside `AtMake`. The fixture is in
    `rebuilt/conftest.py`.
  - `NEW_HEAD` is `"c" * 40`. The existing `OTHER_HEAD`, `"b" * 40`, already means something else in
    the retry tests.
- `make/__init__.py`'s "Takes in" wasn't false. It said "read at Make" without saying "in each
  round". I added the wording the handoff gives, because without it the docstring was incomplete.

## Concerns

- The local PostgreSQL here won't accept a password-free TCP connection, so the PostgreSQL tests
  couldn't run in this worktree. They run in CI. Nothing in this change touches the record.
- `AtMake.made()` used to record the fixed `CANDIDATE`. It now builds the candidate from the write's
  commit, on the record's head. For round 1 the result is identical.

## Rules followed

- **5 (the flow runs one way):** round 2 starts at Make, reached through Release's failed line. No
  test returns to Decide, and the record helper writes only forward moves.
- **6 (every stage is accounted for):** the rebuilt round's record shows every stage's line in
  round 1. The tests show Make in round 2 ends with a line: done, "nothing was needed", or stuck.
- **11 (the record names who acted):** the hand-built entries name the instance, the client, and the
  module, as the conveyor does. On the conveyor, the `Made` is the module's.
- **21 (work never waits silently; retry is safe):** round 1's replies don't count as round 2's
  tries. Each call in round 2 is asked under its own first name, and a reply that can't be read is
  asked again as try 2.
- **23 (a secret goes from the store to the thing that uses it):** no test value is a credential.
  The launch's asks carry no secret.
- **25 (a module acts only on what its work names; a delete says what it deletes):** the round-2
  removal names the launch it deletes. No round-2 ask names round 1's branch or base.
- **28 (SDS only adds to the record):** round 2's entries are added after round 1's. Round 1's
  entries are kept unchanged, round 1's branch is never named again, and nothing is moved by force
  (D-141).
- **30 (everything from outside is checked):** a write reply naming round 1's branch isn't read in
  round 2. It's couldn't check, and the write is asked again.
- **34 (Make can't change what Verify checks):** doesn't apply. Make for an update runs only the
  install, and the tests touch no check.
- **35 (the Warden's stop outranks everything):** not changed. The conveyor test runs with no stop
  and shows that none was added.
- **37 (a model's work has a budget):** shown at the conveyor level. With a budget that refuses any
  model call, Make for an update in the rebuilt round runs to its done line with no `ModelCall`
  placed and no stop. The stage-level test also shows every call is a `ModuleCall`.

## Build qualities

1. **Every fact has one home:** the round-2 values live once, in `rebuilt/conftest.py`. The round-1
   helpers gained a parameter, not copies.
2. **"Couldn't check" is never "fine":** a reply naming the wrong round's branch is read as couldn't
   check and asked again, never as written.
3. **One part does one job:** `rebuilt_round_2` builds the record, `AtMake` builds the round's
   replies, and each test proves one thing.
4. **Parts talk through a stated contract, and something checks it:** each returned outcome is put
   through `contract_problems`, and each call's ask is built through that call's contract.
5. **Tests prove behavior, and they run:** 14 new tests, all running, all on the real `MakeStage`.
6. **Nothing dead stays:** no parameter was added that no caller uses.
7. **A document says what the code does:** the nothing-left docstring and `make/__init__.py`'s
   "Takes in" now say what's true.
8. **A standard that matters is checked by a machine:** doesn't apply. No new standard.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** no test value is a real credential, and nothing
  logs.
- **Code Brain 4 (never silently swallow an exception):** no test catches and ignores an exception.
- **Code Brain 3 (structured JSON logs):** doesn't apply. This change adds no logging.

## CI

`make check` on PR #216 (run 49105370033), commit `e87288a`: `all checks: passed`.
- `tests: passed (16642 tests collected, 16642 passed …)`
- `recorded failures: 0 failed`
- `areas: passed (1253 files of code)`
- `words: passed (1262 files)`
- `secrets: passed (1497 files, and 3125 versions of files and 249 commits)`
- `secret files: passed`, `pins: passed`, `exception text: passed`
