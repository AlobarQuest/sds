Outcome: done

# Report: the stuck entry (step 4, Release; D-127, piece 1b)

Worker W-474, branch `hq/p2-s4-release-stuck-entry`, base `09290bf`. `origin/main` hadn't moved at
the final merge.

## What I built

- **The entry (choice 1).** `Stuck(Entry)` in `src/sds/orchestrator/entries.py`: frozen,
  keyword-only, by an instance only, with one field, `call_name`, which is also its `name`.
  `__post_init__` refuses any stage but Release ("work is stuck only at Release") and a blank or
  non-text call name ("a stuck entry names the call whose reply refused"). A `said` property gives
  the one text both the step and the alert use: the stage and the call name, and that GitHub's
  reason is in the record. It holds no words of GitHub's and doesn't read the reply.
- **The record checks what it names (choice 2).** `src/sds/record/stuck_check.py`
  (`refusal_of_stuck`), beside `reply_check.py`. It refuses a `Stuck` when the record holds no
  `Replied` of its call name at the same work, stage, and round, with the fixed reason "it names no
  reply in the record at its work, stage, and round". `PostgresRecord.add` calls it beside
  `_check_reply` and raises `RefusedStuckError` (in `record/errors.py`). The tests' `InMemoryRecord`
  makes the same check.
- **Storage (choice 3).** No migration. `Stuck` is in `KINDS` with no body: its call name is the
  row's `name`, so it's kept once. `every_kind` has one `Stuck`, after its own `Called` and
  `Replied` at Release, round 3.
- **The place (choice 4).** `Place.stuck` is the last `Stuck` at the work's current stage and
  round. `_ended` is unchanged: it stops only at `Stopped`, so a `Closed` after a `Stuck` already
  counts. A test shows that work reads as closed.
- **The conveyor (choice 5).** `StepKind.STUCK`, in `Step.alert`'s set. `Orchestrator.step`
  answers it after cancelled, closed, stopped, finished, and the Warden's stop, beside
  `came_to_the_warden`. Both answers moved into one helper, `_waits_for_the_warden`, because the
  extra branch took `step` past Ruff's complexity limit (C901). I moved the code rather than
  suppress the finding.
- **The alarm (choice 6).** `Condition.STUCK` ("stuck"). `STEP_CONDITIONS` maps `StepKind.STUCK` to
  it, and `_from_step` reads `place.stuck` and raises `StepNotInRecordError` when the record lacks
  it. The title is "Work stuck at Release: <work>". The message is "<work> is stuck at Release:"
  followed by `Stuck.said`. The key comes from the caller's `AlertSetup` (work and condition
  alone), as for every condition.
- **Limits (choice 7).** The test passed with no change, so `limits.py` is untouched.
- **Rule 11's count (choice 8).** 16 to 17.

### Scope HQ added in answer to my question

HQ answered five items (my question, answered in
`docs/superpowers/reports/p2-s4-release-stuck-entry-question-answered.md`), and I built them as
answered:

1. `tests/instance/test_rule_2.py`: `StepKind.STUCK: "stuck"` is added to the expected dict in
   `test_rule_2_the_existing_conditions_are_unchanged`. Nothing else in that test changed.
2. `src/sds/record/errors.py`: `RefusedStuckError(RecordError)` is added beside
   `RefusedReplyError`.
3. `src/sds/record/postgres_record.py`: this is the file "that file" meant. The `Stuck` check is
   beside `_check_reply`, and in `tests/orchestrator/conftest.py`'s `InMemoryRecord`.
4. `src/sds/orchestrator/record.py`: one sentence is added to `Record.add`'s docstring. Nothing
   else in that file changed.
5. `src/sds/record/conformance.py`: `_a_stuck_naming_no_reply_is_refused` is added to `POINTS`. It
   keeps a reply of the same call name at Make, so a record that matches on the name alone fails
   it. `tests/record/test_conformance.py` gains four broken records that the point fails: one
   skips the check, one matches the name anywhere, one repeats the call name, and one keeps the
   refused entry. These are new cases, and no existing assertion changed.

## Tests and checks

- **`make check`:** `all checks: passed`, with 8,893 tests collected and 8,893 passed (base 8,814:
  79 more). `recorded failures: 0 failed`, words passed, and areas passed. I ran it on the final
  tree, with the report committed. The timing-only test didn't fail, so it needed no rerun.
- **CI:** the PR's `make check` job on `6de232a` (run 47705047412) passed, with 8,893 tests
  collected and `all checks: passed`.
- **Tests before code.** I wrote the tests for choices 1 to 9 first, and they failed with
  `ImportError: cannot import name 'Stuck'` before the code existed. The four broken records in
  `tests/record/test_conformance.py` landed in the same edit as the conformance point HQ added. I
  then took the point out of `POINTS`, and all four failed ("9 points", passed). With the point
  back, all four pass.
- **New tests**, each modelled on the came-to-the-Warden ones:
  - `tests/orchestrator/stuck/`:
    - Rule 11: only an instance raises the entry, and every other actor is refused.
    - Rule 22: a model can't write the entry, and it holds only `call_name`, with none of the
      reply's words.
    - Rule 28: the same entry again adds nothing. Another under the same call name conflicts. A
      new call name in the same round is added. The key is the call name.
    - Rule 21: past Release's limit it's raised, and a second step is the same and adds nothing.
    - Rule 35: the Warden's stop holds stuck work, and the stop is asked first.
    - The entry: the stage and blank-name refusals, and `said`.
    - The conveyor: the step's kind and reason, that Release doesn't run, a stop answered first,
      a close after the stuck entry reading as closed, `Place.stuck` as the last entry, and none
      from another round.
  - `tests/record/test_stuck.py`, on both the in-memory record and PostgreSQL: the round trip, a
    row with no body, a row at another stage that can't be read, an entry added after its reply,
    and choice 2's refusal for each of five places. It also covers a reply of another work, a
    refusal that doesn't repeat the call name, nothing kept after a refusal, and a repeat.
  - `tests/instance/stuck/`: the condition, the key `sds:work:work-a:stuck`, the title and
    message, none of the reply's or the step's words in the alert, and `StepNotInRecordError` as
    couldn't check. Rule 21 is covered too: the work is also past its limit, still raised 30 days
    on, and a second pass sends the same alerts.
- **Mutations.** Each one was applied, run, and reverted:

  | Choice | Mutation | Caught by |
  |---|---|---|
  | 2 | `stuck_check` compares the stuck entry's own round, not the reply's | `tests/record/test_stuck.py::test_one_that_names_no_reply_in_its_place_is_refused[...-a reply in another round]` (in memory and PostgreSQL) |
  | 4 | `_ended` returns None at a `Stuck`, as at a `Stopped` | `tests/orchestrator/stuck/test_the_conveyor.py::test_a_close_after_it_takes_effect` |
  | 5 | `step` answers stuck work before reading the Warden's stop | all three tests in `tests/orchestrator/stuck/test_rule_35.py` |

- **`code-standards risk`** (against `origin/main`): the verdict is `normal`, so I didn't run
  `vendor-review`.
- **`/code-review` (medium) on `main...HEAD`.** It returned four findings:
  - **Stuck work can't be closed through `closing.py`.** Not changed: the handoff leaves closing
    stuck work through a route, and `CantClose.STOPPED`, out of this piece, for the retry piece.
  - **`Place`'s docstring and `closing.py`'s "nothing raises stuck" docstring.** The `Place` claim
    is what `_ended` does, and a test shows it. `closing.py`'s docstring is 1c's by the handoff.
  - **The check doesn't confirm that the reply is a GitHub refusal.** Not changed: choice 1 makes
    that 1c's to decide.
  - **A badly wrapped line in `alarm.py`'s docstring.** Fixed.
- **Test database:** `sds_test_hq_w_474` on the local PostgreSQL 16.

## Files changed

- **Source:**
  - `src/sds/orchestrator/entries.py`: `Stuck`.
  - `src/sds/orchestrator/place.py`: `Place.stuck` and `_last_here`.
  - `src/sds/orchestrator/conveyor.py`: `StepKind.STUCK`, `Step.alert`, and
    `_waits_for_the_warden`.
  - `src/sds/orchestrator/record.py`: one docstring sentence.
  - `src/sds/record/stuck_check.py`: new.
  - `src/sds/record/postgres_record.py`: `_check_stuck`.
  - `src/sds/record/errors.py`: `RefusedStuckError`.
  - `src/sds/record/bodies.py`: `_stuck`, and the `KINDS` entry.
  - `src/sds/record/samples.py`: `_stuck` in `every_kind`.
  - `src/sds/record/conformance.py`: the new point.
  - `src/sds/instance/alarm.py`: `Condition.STUCK`, the map entry, the `_from_step` branch, and
    docstrings.
- **Tests:**
  - New: `tests/orchestrator/stuck/` (a conftest and seven files), `tests/record/test_stuck.py`,
    and `tests/instance/stuck/` (a conftest and two files).
  - Changed: `tests/orchestrator/conftest.py` (the in-memory check),
    `tests/record/test_conformance.py` (four broken records), `tests/orchestrator/test_rule_11.py`
    (the count only), and `tests/instance/test_rule_2.py` (one line).
- **Docs:** this report, and the answered question.

## Self-review

- **One home for each fact.** `Stuck.said` is the one text for the step's reason and the alert's
  message. GitHub's words stay in the `Replied`. The check's reason is one constant.
- **What didn't need code.** Choice 4's closed-after-stuck read and choice 7's limit both needed no
  code. Their tests pass on what `_ended` and `limits.past` already do, and choice 4's mutation
  shows its test guards the behaviour.
- **The secret screen.** `Stuck` holds only fields every entry holds, plus a call name, and the
  screen covers both. `test_rule_23`'s every-string and every-kind tests run on the new sample.
- **Small choices the model left open:**
  - `said`'s wording.
  - The sample's place (Release, round 3).
  - Storing the call name as the row's name with no body.
  - The name `refusal_of_stuck`.
  - The test directories `tests/orchestrator/stuck/` and `tests/instance/stuck/`.
  - The `_waits_for_the_warden` helper.

## Concerns

- **Closing stuck work.** Until the retry or close piece lands, the Warden can't close stuck work
  through the close route: `closing.refusal_to_close` refuses work that didn't come to the Warden
  at Propose. The alert keeps firing (rule 21) until then. The handoff leaves this out on purpose,
  and `/code-review` flagged it as important. I'm listing it so the next piece picks it up.
- **The client's read route.** `may_accept` in the client's read route doesn't read `stuck`. A
  `Stuck` comes at Release, after acceptance, so I don't expect a problem. I didn't check it,
  because it's outside this piece's files.
- **Concerns the standards don't cover.** None found.

## Rules followed

- **Rule 5 (the flow runs one way).** Stuck work stays at Release. Nothing moves it back, and the
  step adds nothing.
- **Rule 6 (every stage is accounted for).** No stage line is skipped or faked. Stuck work has no
  Release line yet, and the retry or close piece accounts for it.
- **Rule 9 (a breaking change can be rolled back).** Doesn't apply: nothing is merged or rolled
  out here.
- **Rule 10 (two acceptances).** Doesn't apply: acceptance is unchanged.
- **Rule 11 (the record names who acted).** `Stuck.by_whom` is the instance alone. The tests refuse
  every other kind of actor, and the kind count is 17.
- **Rule 14 (instances differ only in settings and secrets).** No instance-specific code.
- **Rule 15 (one repeatable process creates an instance).** Doesn't apply.
- **Rule 18 (no instance holds the full hosting credential).** Doesn't apply: no credential is
  touched.
- **Rule 19 (a member's app can't reach its instance).** Doesn't apply.
- **Rule 21 (work never waits silently).** Stuck work is an alert step, is raised as its own alarm
  condition, and stays past its limit. A step or alarm pass run again does no harm, and tests
  cover each.
- **Rule 22 (a model decides nothing).** A model can't write the entry, and it holds no reply text.
  Tested.
- **Rule 23 (a secret goes from the store to its user).** The alert copies none of the reply's
  words, and the screen covers the new kind through `every_kind`.
- **Rule 25 (a module acts only on what its work names).** Doesn't apply: no module is called. The
  entry only names a call already in the record.
- **Rule 26 (each part has only the access its job needs).** No access changes. The new check only
  reads the entries `add` already reads, under its lock.
- **Rule 27 (Release puts live the exact candidate).** Doesn't apply: Release is unchanged.
- **Rule 28 (SDS only adds to the record).** The entry is only added. A repeat adds nothing, a
  different entry with the same key conflicts, and a refused entry leaves nothing kept. Tested on
  both records.
- **Rule 30 (outside input is checked).** The record checks that the entry names a reply that's
  there. The entry reads nothing from outside.
- **Rule 33 (everything an instance runs is pinned).** No dependency or pin changed.
- **Rule 35 (the Warden's stop outranks everything).** The stop is read before stuck work is
  answered, and the mutation shows the tests catch the reverse order.
- **Rule 36 (a rolled-back change is held).** Doesn't apply.

## Build qualities

1. **Every fact has one home.** `Stuck.said` is the one text for the step and the alert, GitHub's
   words stay in the `Replied`, and the refusal's reason is one constant.
2. **"Couldn't check" is never "fine".** A stuck step the record doesn't hold gives couldn't check,
   never nothing to raise. Tested.
3. **One part does one job.** `stuck_check.py` is one function, and the conveyor's two Warden waits
   share one small helper.
4. **Parts talk through a stated contract, and something checks it.** `Record.add`'s docstring
   states the refusal. The conformance point checks it on any record, and four broken records show
   that the point fails them.
5. **Tests prove behaviour, and they run.** 79 new tests are collected and pass. Three mutations
   are each caught.
6. **Nothing dead stays.** No unused code was added.
7. **A document says what the code does.** The docstrings of `Place`, the conveyor, the alarm,
   `StepNotInRecordError`, and `Record.add` are updated. `closing.py`'s docstring is 1c's by the
   handoff.
8. **A standard that matters is checked by a machine.** The new refusal is checked by the
   conformance point and the tests.

## Standards followed

- **Code Brain 4 (never swallow an exception).** Each refusal is raised by name: `ValueError` with
  fixed messages for the entry, `RefusedStuckError` for the record, and `StepNotInRecordError` for
  the alarm. Nothing is caught and dropped.
- **Code Brain 5 (never echo secrets or request bodies).** The alert and the refusals copy no text
  of the reply, and the record's refusal doesn't repeat the call name. Tests assert both.
- **Code Brain 3 (structured logs).** No log line is added.
- **Road `notifications` (a stable key).** The key comes from the caller's `AlertSetup` and is the
  work and the condition alone (`sds:work:work-a:stuck` in the tests). A second pass sends the same
  alert.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff lint, format, and types
  pass, and `make check` passes. The C901 finding was fixed by moving code, not suppressed, and no
  suppression comment was added.
