Outcome: done

# Report: a module's call that couldn't check is asked again (p2-s4-ask-again, W-441)

Branch `hq/p2-s4-ask-again`, from `fdbd78c`. The handoff stopped once on existing test assertions
(`p2-s4-ask-again-question-answered.md`); HQ's answer 1 kept my five defaults, with conditions, and
this build follows it.

## What I built

- **One home for a call's tries** (`src/sds/orchestrator/this_round.py`):
  - `TRIES = 3`, declared once, with HQ's choice in its comment.
  - `try_name(name, number)`: the first try keeps the call's name; try 2 and 3 are
    `"<name>, try <n>"`. A number outside 1 to `TRIES` raises `ValueError`.
  - `tries(given, name) -> Tries`: the latest try's reply in this round and the next try's name
    (None once `TRIES` tries have replies), worked out from the record alone.
  - `Tries.asked_again(its_own_couldnt_check)`: the next try's name only when the latest reply is
    by the module itself (rule 16), the stage reads it as the module's own couldn't check, and a try
    is left.
  - `this_round.reply` is removed: nothing uses it (build quality 6).
- **Verify** (`src/sds/verify/stage.py`): the files read and the locked-versions read use `tries`.
  Every check runs on each read's latest reply. A failed check still fails the round (D-110) and
  still ends D-124's work. Only where the stage would otherwise raise `CouldntCheckError` does it
  give back the next try, the files read first, then the locked-versions read, with the same ask.
  After the last try it raises as before.
- **Release** (`src/sds/release/stage.py`): the write uses `tries`. `Put.COULDNT_CHECK` from the
  module asks again with the same ask, `module`, `may_act_on`, and `may_delete`. After the last try
  it raises `CouldntCheckError` with `TRIES_USED` ("the GitHub module couldn't check the write in any
  of its 3 tries"). `NOT_RETRIED` and the `NOT_BUILT` table are gone. A later try's done or already
  there is read as before and stops at `AFTER_THE_MERGE`.

### How the stage tells the module's answer from an unreadable reply, at the source

No module's reply format changed.

- **Files read:** `files_changed_call.read_reply` returns `Read.COULDNT_CHECK` with reason
  `COULDNT_READ` only after the reply's shape, keys, base, and commit are checked
  (`_paths_in`). An unreadable reply, and one about another base or commit, gets a different fixed
  reason. Verify asks again only for `reason == COULDNT_READ`.
- **Locked-versions read:** `locked_version_call.read_reply` gives a side reason `COULDNT_READ`
  only after the shape, keys, name, base, and commit are checked (`_read`). An unreadable reply
  makes both sides couldn't check with another reason. Verify asks again when either side has
  `COULDNT_READ` (answer 3), and judges only the latest try: sides from different tries are never
  combined.
- **Write:** `put_call.read_reply` returns `Put.COULDNT_CHECK` only for a well-formed reply about
  the asked candidate and base; an unreadable one raises `CouldntCheck`, which Release raises by
  name as before. Release checks `acted_on` before it asks again, so a couldn't check that acted on
  something raises `ActedOnError`.
- A reply not by the module is never asked again: `Tries.asked_again` checks `by_the_module`
  itself, so this holds for every call that uses the helper.

### Every other finder of a call's reply (choice 6)

None was changed. Each still reads the right reply:

- `conveyor._draft_to_read`: reads Propose's model draft by `DRAFT_CALL`. No model call is asked
  again, and the first try keeps a call's name, so it's unaffected.
- `call.passes` keys (`EntryKey` holds the name): no stage passes on a Verify or Release reply.
  Every `passes` in `src/` is Make's or the record's samples. A key naming a try would name that
  try's own reply.
- `place._unanswered`: pairs a `Called` with a `Replied` of its name. Each try has its own name,
  so a try with no reply is the unanswered call, which the conveyor asks, as with a first call.
- `record/reply_check.py`: matches a reply to its `Called` by stage, round, and name; each try's
  reply finds its own call.
- `place._cost` and `_model_calls`: Make's model calls only.
- `decide/stage.py:229`: Decide's own approval call, outside this piece.
- `stage_contract.py:151`: still refuses a repeated name; each try's name is new in the round.

## Tests and checks run

- New tests, written before the code they guard (each failed first: an import error, then the
  seven predicted existing failures for Verify):
  - `tests/orchestrator/asking_again/`: `test_tries.py` (13), `test_rule_16.py`,
    `test_rule_21.py`, `test_rule_27.py` (2). Its `conftest.py` builds tries by hand; the work adds
    its door's first entry (`Happened`).
  - `tests/orchestrator/verify/asking_again/`: `test_asking_again.py` (24), `test_rule_16.py` (2),
    `test_rule_21.py` (3), `test_rule_25.py` (3, including the contract test), `test_rule_27.py`,
    `test_rule_28.py`. Its `conftest.py` adds the work's first entry.
  - `tests/release/asking_again/`: `test_asking_again.py` (13), `test_on_the_conveyor.py` (3),
    `test_rule_16.py`, `test_rule_21.py` (3), `test_rule_25.py` (2, including the contract test),
    `test_rule_27.py`, `test_rule_28.py`. `Releasing` adds its first entry, as before.
- The handoff's cases, each covered: next try's call with the same ask, `module`, and
  `may_act_on`; a repeat before the reply gives the same call; after `TRIES` the stage raises by
  name and makes no call; a later try's passing reply is judged (Verify's line, Release's read);
  each case of choice 3 raises with no call (person, unreadable, another base, commit, name, or
  candidate, also on a later try); an earlier round's tries don't count; every try's `Called` and
  `Replied` are kept; the write's second ask equals the first, and its already there is read as
  before.
- Answer 1's added case: work past its limit with a try placed and no reply is raised by
  `past_limit` (Verify and Release `asking_again/test_rule_21.py`). The alarm reads only the time
  at the stage, not whether the stage raised, so there's no silent wait.
- **Mutations** (then `src/` restored, checked with `cmp`):
  - `Tries.asked_again` without the `by_the_module` check: 3 tests fail (both rule-16 files).
  - The cap dropped (`try_name` unbounded, `tries` up to 99): 19 tests fail, among them every
    "after its last try" test in Verify and Release.
- `make check`, locally, with `SDS_TEST_DATABASE` on `sds_test_hq_w_441`: all checks passed; the
  following section gives its lines.
- `code-standards risk`: `normal`, so `vendor-review` didn't run.
- `/code-review` (medium): no bugs; three nits, under the self-review.

### Final `make check` (local)

From `make check` on this branch, exit 0. The CI log's lines are in the PR description.

- `tests: passed (6566 tests collected, 6566 passed)`: the 6,491 at `fdbd78c` plus 75 new tests
  (17 for the helper, 34 for Verify, 24 for Release; one Verify case moved to its own test).
- `recorded failures: 0 failed`
- `areas: passed (473 files of code)`
- `words: passed (481 files)`
- `lint`, `format`, and `types: passed (472 Python files)`; `secrets` and `secret files: passed`.
- `all checks: passed`

## Existing tests changed (answer 1), before and after

| Test | Before | After |
|---|---|---|
| `verify/test_rule_21.py::test_rule_21_a_kept_couldnt_check_reply_raises_each_time_with_no_second_call` | Raise twice after try 1; 1 call | Renamed `..._raises_each_time_after_its_last_try`; steps through `TRIES`, raise twice; `TRIES` calls |
| `verify/test_rule_21.py::test_rule_21_work_held_at_verify_by_couldnt_check_is_raised_past_its_limit` | Raise after try 1, then the alarm | Setup steps through the tries first; alarm assertions unchanged |
| `verify/test_rule_21.py::test_rule_21_a_kept_couldnt_check_locked_read_raises_each_time_with_no_second_call` | Raise twice; 1 locked call; 2 placed | Renamed `..._after_its_last_try`; `TRIES` locked calls; `1 + TRIES` placed |
| `verify/test_the_stage.py::test_a_files_read_that_couldnt_check_raises_by_name_and_adds_no_line[the module couldn't check]` | Raise after try 1 | Case removed from the table; new `test_a_files_read_the_module_couldnt_check_raises_by_name_after_its_last_try` steps through the tries, then raises by name, no line |
| `verify/test_a_dependency_update.py::test_a_side_that_couldnt_be_read_stays_at_verify_by_name` (2 cases) | Raise after try 1 | Steps through the tries, then the same assertions |
| `verify/test_rule_23.py::test_rule_23_no_error_repeats_a_dependencys_name_or_version` | Raise after try 1 | Steps through the tries, then the same assertions (no mark in the error or record) |
| `release/test_the_write_reply.py::test_a_write_that_couldnt_check_isnt_retried_yet` | `NotBuiltError(NOT_RETRIED)` | Renamed `test_a_write_that_couldnt_check_raises_by_name_after_its_last_try`; `CouldntCheckError(TRIES_USED)` after `TRIES` replies; `NOT_RETRIED` import removed |
| `release/test_rule_23.py` (both `RAISES` tests, case `couldn't check`) | `NotBuiltError` after one reply | `CouldntCheckError` after `TRIES` replies; still asserts the marker is in no error and no entry |

No other existing test failed. Harness changes, both allowed by answer 1:

- `tests/orchestrator/verify/conftest.py`: `try_number(known, name)` accepts only `try_name(known,
  n)` for `n` up to `TRIES` and raises on any other name. `read_by_try` and `locked_by_try` give a
  try its own text, or no reply for None. `files_calls`, `locked_calls`, and `calls_of` list every
  try. `through_the_tries` steps through the tries after the first. `locked_at` and
  `locked_answer` take `str | Read` for a side, which the type check needs.
- `tests/release/conftest.py`: `AtRelease.reply(..., name=PUT)` adds a reply to a named try. The
  `Releasing` station uses `try_number` (imported from the Verify harness, one home) and
  `answer_by_try`. `through_the_tries` is added.

## Files changed

- `src/sds/orchestrator/this_round.py`, `src/sds/verify/stage.py`, `src/sds/release/stage.py`.
- The test files and harnesses listed in the preceding sections.
- `verify/__init__.py` and `release/__init__.py` weren't changed: what they say still holds.
  Verify's "When a check couldn't check, it gives out an error by name" is still true after the
  last try. Release's "each answer raises an error by name" holds too.

## Self-review

- The three `/code-review` nits:
  1. Verify can ask a read again when another check (kind or statement) also couldn't check. That
     follows answer 2 ("only where the stage would otherwise raise"). It isn't wasted: a later
     try's read can still fail the round. The tries are bounded.
  2. The locked read is asked again when either side is the module's couldn't check, and sides
     from different tries are never combined. That's answer 3, proven by
     `test_sides_from_different_tries_are_never_combined`.
  3. A future call whose own name ends in ", try 2" would read as a try. No call is named that
     way. I left it; a check for it would be a guard against a case that doesn't exist.
- Small choices the model left open:
  - The try name format is `"<name>, try <n>"`.
  - The first call uses the call's name constant directly, which `try_name(name, 1)` equals by
    definition.
  - Verify collects its checks and its asked-again calls in a private `_Checked` value.

## Concerns

- No disagreement between a rule and a standard, and none between this repository's `CLAUDE.md`
  and a rule.
- The handoff said the existing records and tests "read the same". Eight existing tests pinned the
  old behavior; HQ withdrew that stop point for them (answer 1).
- `README.md` doesn't mention retries, so it didn't change.

## Rules followed

- **5 (the flow runs one way):** no try moves work; a try is a call at the same stage and round.
- **6 (every stage is accounted for):** every try's call and reply is in the record; no line is
  added or skipped.
- **21 (work never waits silently; a retry is safe):** the next try is worked out from the record,
  so a repeated step gives the same call (rule-21 tests). After the last try, the work stays at the
  stage, and the alarm raises it past its limit. A try with no reply is raised past the limit too.
  Asking the write again is safe because the writer answers already there for a landed merge.
- **25 (a module acts only on what the work names):** each try's call has the same `module`,
  `may_act_on`, and `may_delete` as the first, and passes `contract_problems`.
- **30 (everything from outside is checked):** each try's reply is read strictly, as before; an
  unreadable reply raises with no new call.
- **9 (a change that breaks the app can be rolled back):** not built here. Nothing after the merge's
  reply is in this piece.
- **10 (two acceptances):** unchanged; Release still checks its door's acceptance before any try.
- **16 (SDS checks a step done by hand):** a person's reply is never asked again
  (`Tries.asked_again` checks `by_the_module`); mutation-tested.
- **27 (Release puts live what Verify checked):** each try asks for the same candidate and base;
  an earlier round's tries never count (rule-27 tests).
- **34 (Make can't change what Verify checks):** unchanged; what triggers each read is still the
  approved version.
- **36 (a rolled-back change is held):** not built here. Nothing after the merge's reply is in
  this piece.
- **11 (the record names who acted):** each try's reply names the module or the person, as before.
- **28 (SDS only ever adds to the record):** each try is a new `Called` and `Replied`; the
  earlier entries are unchanged (rule-28 tests).
- **18 (no instance holds the full hosting credential):** not built here. No credential is
  touched; the landlord isn't in this piece.
- **23 (a secret never appears in a log or the record):** no error holds a reply's text or reason
  (Verify and Release rule-23 tests still pass, the Release one after the last try).
- **35 (the Warden's stop outranks everything):** unchanged; the conveyor checks the stop before
  any stage runs or any try is asked.

## Build qualities

1. **One home:** `TRIES`, `try_name`, and `tries` live only in `this_round.py`; no stage keeps a
   private finder. The harness's `try_number` has one home, the Verify harness.
2. **Couldn't check is never fine:** after the last try the stage raises by name; asking again
   never passes a check.
3. **One part, one job:** the helper finds tries; each stage decides what is its module's own
   couldn't check.
4. **A stated contract, checked:** each try's call passes `contract_problems` (two contract tests).
5. **Tests prove behavior and run:** both mutations make tests fail.
6. **Nothing dead stays:** `this_round.reply`, `NOT_RETRIED`, and `NOT_BUILT` are removed.
7. **Documents say what the code does:** the module docstrings of `this_round.py`, Verify's stage,
   and Release's stage describe the tries.
8. **A standard checked by a machine:** `make check` runs format, types, tests, areas, words, and
   secrets.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** no new `except`. Release's existing
  `except CouldntCheck` still raises again by name. After the last try each stage raises.
- **Code Brain 5 (never log secrets):** no logging added; errors carry fixed words only.
- **Code Brain 3 (structured JSON logs):** not applicable; no logging added.
- **Code Brain 7 (exceptions carry context):** `CouldntCheckError` names the work and the case
  (`TRIES_USED`, or the check names), never a reply's text.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff and Pyright pass; `make check`
  runs every gate; tests are behavior tests written first, with mutations.
