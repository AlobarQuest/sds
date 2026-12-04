Outcome: done

# Report: Decide joined to the conveyor, for an approval by the client

Worker W-414. Handoff: `state/handoffs/p2-s4-decide-joined.md` (sds-hq). Branch `hq/p2-s4-decide-joined`, from
`a296237`. PR: https://github.com/AlobarQuest/sds/pull/53 (not merged).

## What I built

Decide's stage, joined beside Propose, built with the waiting mechanism HQ chose. For work the client asked for, it
asks the client and waits for their answer. On an approval of the stored version, it writes Decide's done line naming
the client, and `next_move` moves the work to Make.

- **`src/sds/decide/stage.py` (new).** `DecideStage` meets `StageContract` and reads only `Given.entries`. It works in
  the following order:
  1. **Door.** It reads the door through `answering.door_refusal`. A door that can't be read raises
     `CouldntCheckError`. Something-happened work raises `SomethingHappenedNotSettledError` (D-118).
  2. **Stored version.** It reads the stored `Proposed` of the round (`place.proposed_here`, at Propose). If none is
     stored, it raises `CouldntCheckError`.
  3. **Answer.** It finds the `Answered` under that version's number in the round and judges it with
     `answering.standing_of`. An answer with no standing raises `CouldntCheckError`, and so does an answer in the
     round to a version that isn't stored.
  4. **No answer.** If a reply to its call is in the round, it raises `ReplyIsNotAnApprovalError`. Otherwise it gives
     back `PersonCall(name=APPROVAL_CALL, of=PERSON_AT_THE_CLIENT)`.
  5. **Fingerprint.** If the answer's fingerprint isn't the one computed from the stored version, it raises
     `NotTheStoredVersionError`.
  6. **Refusal.** A refusal raises `RefusalNotSettledError` (D-119).
  7. **Approval.** It gives `Returned(DONE, "the client approved proposal version N",
     facts=(APPROVED_BY.said(Approval.THE_CLIENT),))`.

  No error message repeats an answer's reason. `APPROVAL_CALL = "approval"` is declared once, as `DRAFT_CALL` is.
- **`src/sds/orchestrator/place.py`, `_unanswered` only.** A `Called` counts as answered once an `Answered` is in the
  record at the same stage and round, if the call is at Decide, is a `PersonCall`, and has
  `of=PERSON_AT_THE_CLIENT`. The new helper `_asks_the_client_at_decide` keys on these three and not on the name, so
  there's no import of `sds.decide`. Imports added: `ActorKind`, `PersonCall`, `Answered`. Nothing else changed.
- **`src/sds/decide/answering.py`.** I moved the door check out of `version_to_answer` into
  `door_refusal(place)`, a shared helper, so the path and the stage read the door in one place. `version_to_answer`
  calls it and behaves as before.
- **`src/sds/decide/__init__.py`.** The statement adds one sentence: the stage is joined, and on the client's approval
  of the stored version it gives out Decide's done line naming the client. The sentence saying that what it gives out
  when nothing approves isn't settled is kept.
- **No changes** to `conveyor.py`, `next_move.py`, `entries.py`, `kind_of_work.py`, `stage_contract.py`, the
  workflow, the `Makefile`, `recorded_failures.toml`, or any shared test fixture.

## Tests and checks run

- **Tests before code.** Commit `84e099a` holds the tests alone. The stage, `place.py`, and `answering.py` changes come
  after it, in `6caad85`.
- **Collected tests:** 4,987 at `a296237`, 5,032 after (45 more).
- **`make check`**, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_414`:
  - On `ad8af30`, it failed. `tests/checks/test_make_check.py`'s proofs that use cut-down copies failed, because the
    Decide conftest imported `tests.decide.conftest` (see Concerns). Fixed in `682dae9`.
  - On `682dae9`, it gave `all checks: passed`: lint, format, types, areas, words, secrets, and secret files passed;
    `tests: passed (5031 tests collected, 5030 passed)`. Rule 2's listed test is the only recorded failure.
  - `04b0b4e` adds one rule 5 test after that run; it passes on its own, and CI ran the whole check on the final
    head (following line).
- **Control.** My first control run of `make check` on the clean tree was contaminated: I wrote the new test files
  while it ran, and it collected them before the stage existed. I didn't rerun it. As the control I used `main`'s CI
  run at `a296237`, which passed.
- **CI on the final head `56aae90`** (run 47276313698): `all checks: passed`,
  `tests: passed (5032 tests collected, 5031 passed)`, matching the local count. Rule 2's test is the one not passed.
- **The tests check's time in CI:** 10m10s on the second attempt at `56aae90` (run 47276313698, attempt 2: the
  `types:` line at 06:04:38.1Z, the `tests:` line at 06:14:47.6Z). That's under the 15-minute revisit line. The first
  attempt at the same commit took 15m17s, and `main` at `a296237` took 11m28s (run 47268515753). The same code took
  10 to 15 minutes, so the runner varies by about five minutes. The 45 new tests take 0.35s locally, PostgreSQL test
  included. See Concerns.
- **Recorded failures:** rule 2's listed test only, still failing for its listed reason; the list is unchanged.
- **Mutations.** Each one was run on the committed tree, then restored with `git checkout`:

  | Mutation | Tests that failed |
  |---|---|
  | DONE without an answer | at least 12 (output was cut at 12), across rules 1, 6, 21, 31, and 35 |
  | DONE on a refusal (refusal check removed) | 3: rule 1's refusal test and both refusal stage tests |
  | Fingerprint compare skipped | 2: both cases of rule 1's mismatched-fingerprint test |
  | `place.py` ignores whose call it is | 1: `test_an_answer_doesnt_end_a_call_to_the_warden` |

- **`/code-review`** (medium) on the branch: no correctness findings and four nits. I fixed two: rule 21's test
  counted every `Called` with a hard-coded `1 + 1`, and `SomethingHappenedNotSettledError`'s message had no verb. The
  other two are behavior the handoff specifies, listed under concerns.
- **`code-standards risk --repo .`:** `normal`, so `vendor-review` wasn't run.

### Tests added

- `tests/orchestrator/decide/conftest.py`: the real `ProposeStage` and `DecideStage` on the flow, a person station
  with no reply, and the client's answers through `add_an_answer`, with a login checker that knows one token. The
  token is built at run time.
- Rule 6: the done line names the client, and the move to Make comes after it.
- Rule 1: no answer, a refusal, and a mismatched fingerprint (kept before or after the call) never reach Make.
- Rule 31: the line comes from the client's answer and after it, names the version and not the reason, and the call is
  of a person at the client.
- Rule 7: a person station's `Replied` raises `ReplyIsNotAnApprovalError`. A client's answer after such a reply still
  approves. A Warden's reply to the client's call stops the work. An `Answered` by any other kind of actor can't be
  built.
- Rule 21:
  - While the work waits, three later steps add nothing, and the person station is asked each time.
  - `past_limit` gives `None` at the limit and Decide one second past it.
  - Every step after the answer, run again later, adds nothing twice (answer kept before the call, and after it).
- Rule 5: an answer sent after Decide's line is refused. A refusal added by hand after the line, under another number, is kept and changes nothing. In both cases the line and the move stand.
- Rule 35: `STOPPED` and `UNREADABLE` hold waiting work even after the client answers. Nothing is added, and no station
  is asked.
- `test_the_stage.py`:
  - The call is made once.
  - The answer ends the call, and the next step writes the line, then moves to Make.
  - An answer kept before the first run means no call, and the line comes at once.
  - A refusal, kept before or after the call, raises its error and adds nothing.
  - Something-happened work raises its error; its entries come from scripted Intake and Propose.
  - Couldn't check for the door, the stored version, an answer to a version that isn't stored, and an answer with no
    standing.
  - The same given gives back the same.
- `test_the_wait.py` (`place.py`):
  - The client's call is answered by an `Answered` of its round, either answer, in either order.
  - It isn't answered by an `Answered` of another round.
  - A call to the Warden, a model call at Decide, and a call to the client at Make aren't answered by one.
- `tests/decide/test_decide_on_the_record.py`, end to end on PostgreSQL: request, Propose's version, the client's
  approval through `add_an_answer`, Decide's line naming the client, and the move to Make, in that order.

## Files changed

- `src/sds/decide/stage.py` (new), `src/sds/decide/answering.py`, `src/sds/decide/__init__.py`.
- `src/sds/orchestrator/place.py`: `_unanswered`, the new `_asks_the_client_at_decide`, and three imports.
- New tests: `tests/orchestrator/decide/` (`conftest.py`, `test_rule_1.py`, `test_rule_5.py`, `test_rule_6.py`,
  `test_rule_7.py`, `test_rule_21.py`, `test_rule_31.py`, `test_rule_35.py`, `test_the_stage.py`,
  `test_the_wait.py`) and `tests/decide/test_decide_on_the_record.py`.
- Nothing in `tests/orchestrator/` outside `decide/`, and nothing in `tests/record/`.

## Self-review

- The stage never calls a station and never adds an entry. Its only output is a `Returned` or a named error, which the
  conveyor surfaces as `StageRaisedError` with the error as its cause, as with `OtherWorkNotSettledError`.
- The approval's one home is the `Answered`. The line is written only from it, and the stage reads no approval from a
  `Replied`.
- No new `Outcome`, entry kind, migration, or import cycle.

### Small choices

The model leaves these open, so I made them:

1. **Order of checks: fingerprint before refusal.** A refusal whose fingerprint isn't the stored version's raises
   `NotTheStoredVersionError`, because an answer not tied to the stored version isn't about it at all.
2. **An answer and a reply together.** If the person station replied to the call and the client's `Answered` came
   later, the `Answered` gives the line. The stage raises `ReplyIsNotAnApprovalError` only while no answer is kept.
   Tested in rule 7.
3. **"The answer can't be read" means two cases.** An `Answered` in the round is to a version that isn't stored, or
   the kept answer has no standing under `standing_of`. The add-an-answer path can't produce either; a hand-built
   record can.
4. **The call's words.** Its ask is `"Approve or refuse proposal version N."`, fixed words and the number only.
5. **The shared helper.** I moved the door check into `answering.door_refusal`; the handoff allows sharing a helper
   there.

## Concerns

- **A stray `Answered` ends the client's call.** As the handoff specifies, `_unanswered` doesn't judge the `Answered`
  that ends the call: not its number, its fingerprint, or its standing. A hand-built answer to another version, or one
  with a wrong fingerprint, ends the wait. The stage then raises on every step and never asks the client again. The
  path can't add such an answer, so only a hand-built record reaches this case. Tests pin it as couldn't check, or as
  the named error. Raised by `/code-review`.
- **A station's reply raises until the client answers.** If the person station replies to the call, every step raises
  `ReplyIsNotAnApprovalError` until the client's `Answered` arrives. The handoff asks for the raise. I didn't make the
  work go back to waiting, because that would need a second call name or a change to `next_move`. Raised by
  `/code-review`.
- **`Place`'s docstring.** It still says "`unanswered` is a call with no reply". With this change, an `Answered`
  also ends a call to the client at Decide. The handoff says to change nothing else in `place.py`, so I documented the
  rule on `_unanswered` and left `Place`'s sentence as it is. HQ may want it reworded in a later piece.
- **A refusal raises on every step**, until D-119 is answered: `StageRaisedError` from each `step()`. That's the
  handoff's choice, and the alerting this needs belongs with rule 2's pending piece.
- **A second copy of the test login checker.** `tests/orchestrator/decide/conftest.py` has its own `KnowsOneToken` and
  `WHO_ANSWERED`, the same as `tests/decide/conftest.py`'s. My first version imported them, and `make check`'s
  cut-down copies broke: they keep the orchestrator area's conftests and leave out `tests/decide/`. In those copies,
  lint, types, and the tests check failed, so `tests/checks/test_make_check.py`'s proofs that use cut-down copies
  failed. No other file failed. Propose's conftest keeps its
  own builders for the same reason. It's test-only duplication of about ten lines, kept against build quality 1 because
  of the copies.
- **The tests check's CI time crossed the 15-minute revisit line once.** The first attempt at `56aae90` took 15m17s,
  and a rerun of the same commit took 10m10s. The runner's spread, about five minutes, is as large as the headroom
  under the line, so one run doesn't show where the check stands. This change adds 0.35s.
- **Standards the handoff doesn't cover:** none came up. The piece adds no logging.

## Rules followed

- **Rule 1 (no change without a decision).** Work reaches Make only after a done Decide line, and the stage writes one
  only from the client's approval of the stored version. No answer, a refusal, or a mismatch never reaches Make.
  Tested in `test_rule_1.py`.
- **Rule 2 (act alone only where something covers it).** This piece's wait is rule 2's case: nothing covers the work,
  so it waits for the client. As the handoff says, the alert stays a recorded failure.
  `test_rule_2_work_nothing_covers_waits_and_raises_an_alert` still fails for its listed reason, and the list is
  unchanged. Directives and house rules are left out (D-118).
- **Rule 5 (the flow runs one way).** An answer sent after Decide's line is refused, and the line and the move stand.
  Tested in `test_rule_5.py`.
- **Rule 6 (every stage accounted for; Make needs a done Decide line naming what approved it).** The done line carries
  `APPROVED_BY.said(Approval.THE_CLIENT)`, and the move to Make follows it. The stage writes no "nothing was needed".
  Tested in `test_rule_6.py` and on PostgreSQL.
- **Rule 7 (only the client approves).** Only an `Answered`, which only a person at the client can make, approves. A
  person station's `Replied` raises, and a Warden's reply stops the work. Tested in `test_rule_7.py`.
- **Rule 8 (house rules).** Not touched: house rules at Decide are left out by the handoff.
- **Rule 11 (the record names who acted).** The stage adds nothing itself. The line is the instance's, and the
  `Answered` names the person the login checker named (sds #52).
- **Rule 21 (work never waits silently; retries are safe).** Waiting adds no line, a second step adds nothing, and
  every step run again later adds nothing twice. `past_limit` applies at Decide. Tested in `test_rule_21.py`.
- **Rule 23 (a secret never appears in the record or a log).** The call, the line, and every error hold fixed words,
  the work's id, and the version's number. None repeats an answer's reason. The test token is built at run time.
- **Rule 24 (an exposed secret is dealt with at once).** Doesn't apply: the stage reads no secret.
- **Rule 28 (SDS only adds to the record).** The stage adds nothing, and the conveyor only adds a `Called` and a
  `StageLine`.
- **Rule 30 (outside input is checked before use).** The answer is checked by the add-an-answer path before it's
  kept. The stage checks it again against the stored version's fingerprint and its standing before using it.
- **Rule 31 (an approval is proven, tied to identity and fingerprint, and its kind recorded).** The line comes only
  from the person's `Answered`, whose fingerprint must equal the stored version's. The line's fact says the approval
  is the client's. Tested in `test_rule_31.py` and `test_rule_1.py`.
- **Rule 35 (the Warden's stop outranks everything).** A stopped or unreadable switch holds waiting work, even after
  the client answers. Tested in `test_rule_35.py`.

## Build qualities

1. **One home.**
   - The door check is in `answering.door_refusal`, shared by the path and the stage.
   - The answer's standing comes from `standing_of`, reused and not copied.
   - The call's name is declared once.
   - The approval's home is the `Answered`.
2. **Couldn't check is never fine.** An unreadable door, stored version, or answer raises `CouldntCheckError`, never
   DONE and never a refusal.
3. **One part, one job.** The stage is 137 lines, with one function for each step.
4. **Stated contract.** The stage meets `StageContract`, and `contract_problems` checks each `Returned`.
5. **Tests prove behavior and run.** 45 new tests, and four mutations each make a test fail.
6. **Nothing dead stays.** Three guards can't be reached from any record. Each one stays for the reason given:
   - `place is None` in `_stored_version`. The stage runs only after a `Moved`, but `where_it_stands` is typed to
     give `None`, and the guard keeps that case couldn't check, never a pass.
   - `standing is None` in `_answer_to`. `standing_of` gives `None` only when nothing is kept under the key, and the
     answer passed to it is in the entries. The type allows `None`, so the guard names it as couldn't check.
   - `called.stage is Stage.DECIDE` in `place._asks_the_client_at_decide`. An `Answered` is always at Decide, and
     `_unanswered` already filters to one stage, so the check repeats that. The handoff asks for the key to name the
     stage, and the guard keeps the rule readable without knowing where an `Answered` can be.
7. **Documents say what the code does.** The statement and the module docstrings match the behavior.
8. **Checked by a machine.** No new standard is added.

## Standards followed

- **Code Brain 4 (never swallow an exception).** The stage catches nothing. Each case it can't settle raises a named
  error, and an unreadable fact raises `CouldntCheckError` with its reason.
- **Code Brain 5 (never log secrets).** The stage logs nothing, and no message repeats an answer's reason. The test
  token is built at run time.
- **Code Brain 3 (structured JSON logs).** Doesn't apply: the piece adds no logging.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`.** Ruff lint and format and Pyright pass in
  `make check`. CI runs the same `make check`. Rules 1, 5, 6, 7, 21, 31, and 35 each have a new rule test, written before the code. The other rules in the handoff need no new test, for the reasons in Rules followed.
