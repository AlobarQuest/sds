Outcome: done

# Report: work that comes to the Warden at Propose (D-101), and D-114's wording in the cancel

Worker W-404. Branch `hq/p2-s4-came-to-the-warden`, from `2117234`. PR: AlobarQuest/sds#46 (open, not
merged). I merged `origin/main` (sds #43 and #45, no overlap with these files) before the final push, and
`main` hadn't moved again when CI finished.

## What I built

1. **The entry, `CameToTheWarden`** (`src/sds/orchestrator/entries.py`), named from the model's
   sentence. It holds:
   - **The case:** `CaseForTheWarden`, a closed set of three in one home: `TOO_BIG` ("too big"),
     `TOO_VAGUE` ("too vague"), and `NOT_OFFERED` ("not offered"). `case_named(value)` reads a case
     from its words, such as a model's flag or a row's body. Anything else is refused with one fixed
     message, "a case for the Warden is too big, too vague, or not offered", which repeats nothing
     it was given (rule 30). The entry itself refuses any case that isn't a `CaseForTheWarden`
     member, including the bare text "too big".
   - **Who called it:** the entry's actor. `by_whom` is a model or a module. Following HQ's choice,
     nothing restricts which case a module may call.
   - **No free text.** Following HQ's choice, there's no note.

   It's added at Propose only; any other stage is refused. **Its key** is
   `(CameToTheWarden, work, Propose, round, "")`, keyed as `Cancelled` is. The same entry added
   again, at any later time, adds nothing. Another case, or another caller, at the same work and
   round is a `ConflictError`, and what's kept stays as it was. A property, `said`, gives the case
   and who called it, from nothing a client typed: "the request is too big, called by a model
   model-1".
2. **The record keeps it** (`src/sds/record/bodies.py`, `KINDS`). Its body is `{"case": <words>}`,
   read back through `case_named`. A row at any stage but Propose, or with a case that isn't one of
   the three, raises `UnreadableEntryError`, and the refusal doesn't repeat the case. `samples.py`
   adds one to `every_kind` (at Propose, round 3, by a module, not offered), so every conformance
   point and the record's rule tests cover the new kind. No migration was needed: the `entries`
   table has no constraint on `kind`.
3. **`Place` reads it** (`src/sds/orchestrator/place.py`). `Place.came_to_the_warden` is the entry
   at the stage and round where the work stands, or `None`. A record that holds one at another
   stage gives couldn't check, never a pass. The record can't read such a row back, so the
   conveyor's read raises, and the alarm answers couldn't check for the work. A test shows each
   half.
4. **The conveyor holds it** (`src/sds/orchestrator/conveyor.py`). I added
   `StepKind.CAME_TO_THE_WARDEN` ("the work came to the Warden"), beside `WAITING`; `Step.alert` is
   true for it. `step`'s order is unchanged, with this check added after the Warden's stop:
   cancelled, stopped, finished, the Warden's stop (rule 35), then this, before any line, call, or
   run. Its reason is the entry's `said`. Propose writes no line for it, and nothing moves the work
   to Decide.
5. **The alarm raises it** (`src/sds/instance/alarm.py`). I added
   `Condition.CAME_TO_THE_WARDEN` ("came to the Warden") to `STEP_CONDITIONS`. Its key and severity
   come from `AlertSetup`, as the other conditions' do, and it fires only. It's said from the
   record's entry, as a stop is: the title is "Work came to the Warden at Propose: `<work>`", and
   the message is "`<work>` came to the Warden at Propose: the request is `<case>`, called by
   `<kind>` `<name>`". A step that says the work came to the Warden, when the record doesn't hold
   it, raises `StepNotInRecordError`, and the work gives couldn't check. `limits.py` needed no change: it
   counts from arrival at Propose, so past Propose's limit the work is also raised as
   `PAST_LIMIT`.
6. **The client's cancel still works on it.** The tests pass with no change to `cancelling.py`'s
   logic: such work came in through the "someone asked" door, with no approval at Decide.
7. **D-114's wording.** `CantCancel.NOT_SETTLED` is now `CantCancel.NOT_APPROVED_AT_DECIDE`.
   Its text is "work that came in because something happened, with no approval at Decide, isn't the
   client's to cancel; they refuse it at Decide". The module docstring states the rule and cites
   D-114. Behavior and every answer's shape are unchanged. `tests/orchestrator/test_cancelling.py`
   names the new member, and its docstring and one test name no longer say the model doesn't
   settle it.
8. **Rule 11's kind count** in `tests/orchestrator/test_rule_11.py` went from 10 to 11. Nothing
   else in that file changed.
9. **The instance area's statement** (`src/sds/instance/__init__.py`), by HQ's scope amendment
   (build quality 7): one sentence now reads "Work past its limit, refused, stopped, or that came to
   the Warden, is sent as one firing alert." Nothing else in the file changed. The handoff didn't
   list the file, so I asked HQ first, and HQ said yes.
10. **The orchestrator area's statement** (`src/sds/orchestrator/__init__.py`) gained one paragraph.
   It says what the entry is, how the conveyor answers such work, that the work stays under
   Propose's time limit, and that the Warden's act isn't built.

## Tests and checks

- **`make check` locally** (macOS, PostgreSQL 16, test database `sds_test_hq_w_404`) on the head
  `6121c71`, after merging `origin/main` (sds #43 and #45), ended `all checks: passed`. Lint,
  format, types, tests, areas, words, secrets, and secret files all passed. Recorded failures: 1,
  rule 2's listed test only, as before. An earlier run on the last code commit before the merge,
  `6f1f26e`, also passed.
- **CI** on PR #46 at `6121c71` passed, ending `all checks: passed`, with words and secrets passing.
  - **Tests check time in CI:** 13 minutes 51 seconds (22:03:42 to 22:17:33 UTC), under the
    15-minute revisit line but close to it. The whole job took 14 minutes 30 seconds. On `6f1f26e`,
    before the merge, the same check took about 10 minutes 35 seconds, so the runners' speed
    varies.
- **Collected tests:** 4,209 before (at `2117234`, measured locally before I edited); 4,316 on
  `6f1f26e`, which is 107 new tests; and 4,379 at the head, which adds the tests from sds #43 and
  #45 on `main`.
- **Tests written before the code:** commit `8126055` holds the tests alone, and they failed (for
  example, rule 11's count assertion), before commit `c9319e5` added the code.
- **Mutations**, each run against the committed code and then reverted with `git checkout`:

  | Mutation | What failed |
  |---|---|
  | An unknown case is kept: `case_named` returns `None` in place of refusing, and the entry's case check is removed | 18 of 41 tests in `test_rule_30.py` and `tests/record/test_came_to_the_warden.py`, including `test_rule_30_the_entry_holds_only_one_of_the_three['too big']` and `test_a_row_with_a_case_that_isnt_one_of_three_cant_be_read_and_isnt_repeated` |
  | Such a work is moved to Decide: the conveyor calls `_move(work, Stage.DECIDE, …)` in place of answering | 18 of 58 tests in `tests/orchestrator/came_to_the_warden/`, including the rule 5, rule 22, and rule 21 tests |
  | No alert is raised for it: `condition_of` returns `None` for this step | 10 tests in `tests/instance/`: four of the five new rule 21 tests, and the six alert-message tests |
  | The Warden's stop is asked after it: the check moves ahead of `read_stop` | 3 tests in `came_to_the_warden/test_rule_35.py` |

- **`code-standards risk`:** `normal`, so `vendor-review` wasn't required and wasn't run.
- **`/code-review`** (medium, `main...HEAD`): five findings. The following section gives each
  finding and what I did about it.

## Files changed

- `src/sds/orchestrator/entries.py`: `CaseForTheWarden`, `CASE_REFUSED`, `case_named`, and
  `CameToTheWarden`. No other class changed.
- `src/sds/orchestrator/place.py`: `Place.came_to_the_warden`, and `_came_to_the_warden`.
- `src/sds/orchestrator/conveyor.py`: `StepKind.CAME_TO_THE_WARDEN`, `Step.alert`, the check in
  `step`, and the module docstring.
- `src/sds/orchestrator/cancelling.py`: the rename, its text, and the module docstring.
- `src/sds/orchestrator/__init__.py`: the area's statement.
- `src/sds/instance/__init__.py`: one sentence, by HQ's scope amendment.
- `src/sds/instance/alarm.py`: the condition, its branch in `_from_step`, and the docstrings.
- `src/sds/record/bodies.py` and `src/sds/record/samples.py`.
- Tests:
  - New directory `tests/orchestrator/came_to_the_warden/`: `conftest.py`, `test_rule_5.py`,
    `test_rule_11.py`, `test_rule_21.py`, `test_rule_22.py`, `test_rule_28.py`, `test_rule_30.py`,
    `test_rule_35.py`, and `test_the_conveyor.py`.
  - New files `tests/orchestrator/cancel/test_came_to_the_warden.py` and
    `tests/record/test_came_to_the_warden.py`.
  - Changed files `tests/instance/test_rule_21.py`, `tests/instance/test_alarm.py`,
    `tests/orchestrator/test_cancelling.py`, `tests/orchestrator/test_rule_11.py` (the count only),
    and `tests/record/test_rule_23.py`. In that last file, `CaseForTheWarden` joins the enumerations
    whose words a row may hold as fixed text.
- This report.

`limits.py`, `secret_samples.py`, and `conformance.py` needed no change. Each conformance point and
the secret-shape point read `every_kind`, so they cover the new kind as they stand.

## Self-review

`/code-review` gave five findings. I checked each against the code and the handoff:

1. **Important, reported and not changed: work through the "something happened" door that comes
   to the Warden can't be cancelled, and the refusal says "refuse it at Decide", which the work
   can't reach.** That's true if such work ever holds this entry. The entry has no way to read the
   door, and the model's sentence is about a *request*, which comes through the "someone asked"
   door. The model gives the way out: "The Warden may close work that came to them". The Warden's
   act isn't built, by the handoff's choice. I listed it under concerns instead of changing
   `cancelling.py`, which the handoff limits to the rename.
2. **Nit, by design: a late entry at Propose after Propose's line holds the work.** Item 3 puts
   the check before any stage line. `test_it_holds_the_work_even_when_propose_has_a_line` pins it.
3. **Nit, by design: an entry for a place the work has left is ignored.** Item 2 says "at its
   current stage and round". `test_rule_5_an_entry_added_after_the_work_left_propose_doesnt_bring_it_back`
   and `test_where_it_stands_leaves_out_an_entry_where_the_work_no_longer_stands` pin it. It's
   listed under concerns.
4. **Nit, fixed with a test: the caller's name goes into the alert.** The record screens every
   string of a row, `by_name` included. I added
   `test_a_caller_named_with_a_secrets_shape_is_refused_and_not_repeated` in
   `tests/record/test_came_to_the_warden.py`, run on both records with every secret shape. So an
   entry whose caller's name holds a secret's shape is never kept, and the alarm says only what was
   kept.
5. **Nit, fixed: the alarm's module docstring had a broken line wrap.** I rewrapped it. The split
   `raise` is Ruff's own format, and the format check passes.

## Scope amendment

The handoff didn't list `src/sds/instance/__init__.py`, and its statement no longer said everything
the alarm sends. I stopped and asked HQ (the question file). HQ said yes to changing that one
sentence to the proposed text, and nothing else in the file (build quality 7). I made that change in
`6121c71`.

## Concerns

- **The tests check's time in CI is near the revisit line.** It took 13 minutes 51 seconds at the
  head, against 10 minutes 35 seconds for the same tests before the merge. This change adds 107
  quick tests; the variance looks like the runner's, but the next few pieces may cross 15 minutes.
- **Work that something happened to start, and that came to the Warden.** Nothing stops a module
  or model from flagging such work. Its client can't cancel it (D-114), and it can't reach Decide,
  so only the Warden's act, which isn't built, ends it. Until then it raises its alert on every
  pass. HQ might want the future Propose station to flag only requests, or the Warden's act built
  before the station.
- **An entry added after the work left Propose has no effect,** and no alert says so. The handoff's
  "at its current stage and round" decides this. If the future Propose station can add the entry
  after Propose's line moves the work on, HQ might want that case raised.
- **The alert's title holds the work's id,** as every existing alarm condition's does. A work is
  named from the request's own name, which the caller gives. The alert repeats no text a client
  typed in the request.
- **Standards.** Code Brain 3 (structured logs) doesn't apply: this adds no logging. Nothing here
  touches a concern the handoff's standards don't cover.

## Choices I made, which the handoff left open

- `CaseForTheWarden` for the closed set, and `case_named` for reading it. "Case" is the model's own
  word in D-101's sentence, and no glossary word is coined.
- `StepKind.CAME_TO_THE_WARDEN` and `Condition.CAME_TO_THE_WARDEN`.
- `CantCancel.NOT_APPROVED_AT_DECIDE`, in place of HQ's example `NOT_APPROVED_YET`. Work that
  Decide failed is refused too, and "yet" would suggest an approval to come.
- The step's reason and the alert's message come from `CameToTheWarden.said`, which is the one
  home of that wording.
- The tests live in a sub-directory, `tests/orchestrator/came_to_the_warden/`, as sds #44's cancel
  tests do, so `tests/orchestrator/test_rule_11.py` changes only by its count.

## Rules followed

- **Rule 1, no change without a decision:** this adds no path to change a member. Work that came to
  the Warden never reaches Decide.
- **Rule 2, SDS acts alone only where something covers the act:** such work waits and is raised as
  an alert; SDS doesn't close it or send it on.
- **Rule 4, one front door:** nothing enters here; the entry is added to work that already entered
  at Intake.
- **Rule 5, the flow runs one way:** `came_to_the_warden/test_rule_5.py` shows that the work never
  goes on to Decide from Propose, whatever Propose would say. It also shows that an entry added
  after the work left Propose doesn't bring it back.
- **Rule 6, every stage is accounted for:** Propose gets no line while the work waits for the
  Warden; the entry is its account. The Warden's act, which isn't built, decides what follows.
- **Rule 7, only the client approves:** nothing here approves. The model's flag decides nothing.
- **Rule 8, house rules:** unchanged. `cancelling.py` still refuses a cancel of work a house rule
  approved.
- **Rule 9, a change that breaks the app never rolled out:** doesn't apply; nothing reaches Verify
  or Release here.
- **Rule 10, two acceptances:** doesn't apply; nothing reaches Verify or Release here.
- **Rule 11, the record names who acted:** `came_to_the_warden/test_rule_11.py` shows the entry is
  by a model or a module and refuses anyone else. It also shows the conveyor's answer names the
  caller's kind and name, and the count of kinds is 11.
- **Rule 13, a model never holds a secret:** doesn't apply; no model is called.
- **Rule 14, instances differ only in settings and secrets:** no instance-specific code.
- **Rule 15, one repeatable process:** doesn't apply.
- **Rule 18, no instance holds the full hosting credential:** doesn't apply.
- **Rule 19, a member's app can't reach its instance:** doesn't apply.
- **Rule 21, work never waits silently:** `came_to_the_warden/test_rule_21.py` shows the work stays
  under Propose's limit and that a repeated step adds nothing. The rule 21 tests in
  `tests/instance/test_rule_21.py` show one firing alert under one stable key per work and
  condition, the same key when the alarm runs again, and `PAST_LIMIT` as well past the limit. They
  also show couldn't check when the record doesn't hold it or can't be read.
- **Rule 22, nothing a model returns decides:** `came_to_the_warden/test_rule_22.py` shows a model's
  entry moves nothing, adds no proposal and no line, runs no stage, and calls no station. It also
  shows the entry holds nothing but its case.
- **Rule 23, a secret never appears in a log or the record:** the entry holds no text. The record
  refuses a caller's name with a secret's shape (new test). The alert says only the work, the case,
  and the caller's kind and name, never the request's text (`tests/instance/test_alarm.py`).
- **Rule 24, an exposed secret is dealt with at once:** doesn't apply.
- **Rule 25, a module acts only on what its work names:** the alarm reads the record and sends only
  through the caller's sender, as before.
- **Rule 26, least access:** no change to access.
- **Rule 27, Release puts live what Verify checked:** doesn't apply.
- **Rule 28, SDS only adds to the record:** `came_to_the_warden/test_rule_28.py` and
  `tests/record/test_came_to_the_warden.py` show, on both records, that a repeat adds nothing. They
  also show that another case or caller in the same place is a conflict that leaves what's kept as
  it was, and that the conveyor adds nothing for such work.
- **Rule 30, everything from outside is checked:** `came_to_the_warden/test_rule_30.py` shows the
  three cases, and an unknown case refused by name with nothing repeated. That holds both through
  `case_named` and in the entry. The record test shows a row with an unknown case can't be read,
  without repeating it.
- **Rule 31, an approval is proven:** doesn't apply; nothing here approves.
- **Rule 33, everything is pinned:** no dependency added.
- **Rule 35, the Warden's stop outranks everything:** `came_to_the_warden/test_rule_35.py` shows a
  stopped or unreadable switch holds the work before it's answered, and that the stop is asked
  first.
- **Rule 36, a rolled-back change is held:** doesn't apply.
- **Build quality 1:** the three cases have one home, `CaseForTheWarden`, and the wording of the
  case and caller has one, `CameToTheWarden.said`.
- **Build quality 2:** a row at another stage, or a step the record doesn't hold, gives couldn't
  check.
- **Build quality 3:** each change is a small function or branch.
- **Build quality 4:** the record's conformance check covers the new kind through `every_kind`.
- **Build quality 5:** 107 new tests, and four mutations each make some fail.
- **Build quality 6:** `NOT_SETTLED` is gone; nothing dead stays.
- **Build quality 7:** the orchestrator and instance areas' statements, and the docstrings of the conveyor, alarm, and cancel
  modules, say what the code does.
- **Build quality 8:** `make check` runs every new test.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** no new `except`. An unreadable entry
  raises `UnreadableEntryError`; the alarm's existing handler turns it into couldn't check, named
  by the error's type.
- **Code Brain 5 (never log secrets or full request bodies):** no answer, alert, or refusal repeats
  text a client typed. The case's refusal is a fixed message. The record refuses a caller's name
  with a secret's shape.
- **Code Brain 3 (structured JSON logs):** not applicable; this adds no logging.
- **Road `notifications`:** the new condition's key comes from `AlertSetup` from the work and the
  condition alone, with no time or counter. A test shows a second run sends the same key.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format, Pyright,
  and the tests pass in `make check`, locally and in CI. The tests prove behavior through the real
  conveyor and alarm, with scripted stages and a made-up alert-hub.
