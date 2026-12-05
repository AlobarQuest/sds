Outcome: done

# Build report: p2-s4-release-merge

Release's stage, up to the merge's reply (D-98; rules 10, 25, 27). Worker W-440, branch
`hq/p2-s4-release-merge`, from `origin/main` at `2ec4057`. `origin/main` hadn't moved when I last
fetched it.

## What I built

- **`src/sds/release/stage.py`: `ReleaseStage`.** It follows the stage contract (`Given` in,
  `Returned` out), like `VerifyStage`, and runs these steps in order:
  1. **Acceptance by door (choice 2, rule 10).** The stage reads `place.door`. Work someone asked for
     needs `place.accepted`, which is the client's `Accepted` in this round, after Verify's line.
     Work something happened to start needs an `AcceptedByCheck` in this round. Neither kind stands in
     for the other. A door that can't be read raises `NotAcceptedError` with `DOOR_UNREAD`.
  2. **This round's candidate (choice 3).** It reads `this_round.candidate`. A `None` result (Make
     needed nothing) raises `NOTHING_MADE`. Verify's line in this round must be done, or the stage
     raises `VERIFY_NOT_DONE`.
  3. **Refused by name, with no call (choice 4).** The stage refuses a candidate with no commit
     (`NO_COMMIT`), a candidate with a statement (`A_STATEMENT`), and a work with no member
     (`NO_MEMBER`, read through `place.first_entry`). Each raises `NotReleasableError`.
  4. **The call (choice 5).** Until this round's reply is in the record, the stage gives back one
     `ModuleCall`. Its fields are `name=PUT` (a fixed constant), `module="github"`,
     `ask=put_call.ask(Made's commit, Made's base)`, `may_act_on=(member,)`, and `may_delete=()`.
  5. **The reply (choice 7).** Each row in the following list raises a named error class with a fixed
     message that names the work and the case. No message names the reply's text.
     - A reply that isn't by the module itself raises `NotByTheModuleError` (rule 16).
     - An unreadable reply, or one about another candidate or `verified`, raises `CouldntCheckError`.
       Its message carries `put_call`'s fixed reason.
     - `acted_on` must be `(member,)` for done and already there, and `()` for refused and couldn't
       check. Anything else raises `ActedOnError`.
     - Done and already there raise `NotBuiltError(AFTER_THE_MERGE)`.
     - `Why.BRANCH_MOVED` raises `NotBuiltError(BRANCH_MOVED)`.
     - `Why.GITHUB` raises `NotBuiltError(GITHUB_REFUSED)`, which waits on D-127.
     - Couldn't check raises `NotBuiltError(NOT_RETRIED)`.
     - `Why.CANDIDATE` raises `BrokenGuaranteeError`.
- **`src/sds/modules/github/put_call.py`.** It holds `ask`, `asked`,
  `reply(candidate, verified, answer)`, and a strict `read_reply(text, candidate, verified)`, shaped
  like `files_changed_call.py`. It reuses `_call_json`, `a_commit`, and `files_changed_call.MODULE`.
  - The reply holds `candidate`, `verified`, and `answer` by value. Done and already there add
    `commit`. Refused adds `why` by value. The reply never holds `PutAnswer.reason`.
  - `read_reply` gives back a `PutAnswer` whose reason is in SDS's words: the case's value for
    refused, and `COULDNT_PUT` for couldn't check. Any other shape raises `CouldntCheck` with a fixed
    reason.
- **`src/sds/orchestrator/this_round.py` (the shared module of choice 3).** It holds
  `MakesLineError`, `candidate`, `reply`, and `by_the_module`, moved from `verify/stage.py` with
  identical bodies and identical messages. Verify imports them, and its behavior and tests are
  unchanged. `verify/stage.py` re-exports `MakesLineError` because existing tests import it from
  there.
- **Docstrings.** `release/__init__.py` keeps its "Takes in" and "Gives out" lines verbatim and adds
  what this piece builds. `modules/github/__init__.py` names `put_call`.

### Small choices I made (the model leaves them open)

- **The call's name is `put_call.ASKED`** ("the candidate put on the default branch"). This keeps
  one home for the text.
- **Error classes by kind.** I used one class for each kind of case (`NotAcceptedError`,
  `NotReleasableError`, `NotByTheModuleError`, `CouldntCheckError`, `ActedOnError`,
  `BrokenGuaranteeError`, `NotBuiltError`), with a fixed module constant for each case's message.
- **Another round's reply.** `this_round.reply` reads only this round's replies. A reply of an
  earlier round never answers this round's call, and a later round's reply never answers an
  earlier round's call (both directions are tested in `test_rule_27.py`), and the stage gives back this round's call instead.
  The record keys a `Replied` by its round, so a reply "from another round" can't be this round's.
  The raise that choice 7 asks for therefore applies to a reply naming another candidate or
  `verified`, which is what a reply to another round's call names.
- **Check order.** The stage checks acceptance, then the candidate (nothing made, Verify's line
  done), then the commit, then the statement, then the member.
- **A second `Made` in one round.** The record refuses it, because `Made.name` is the fixed `MADE`,
  so a second `Made` has the first one's key and `entries.is_repeat` raises `ConflictError`. A test
  pins this (`test_the_record_refuses_a_second_candidate_in_one_round`). I didn't need to ask.
- **The conveyor tests use only someone-asked work.** A `Happened` first entry makes the conveyor's
  Propose write the fact's version, which needs the member's record and declared texts that the
  shared `Flow` doesn't hold. The hand-built `AtRelease` covers work something happened to start,
  for both doors.

## Tests and checks run

- **After moving Verify's reads to `this_round`.** Verify's tests passed unchanged: 450 passed in
  `tests/orchestrator/verify` and `tests/verify`.
- **TDD.** I watched the `put_call` tests fail at collection before the module existed, and the
  Release tests fail before the stage existed.
- **Mutations.** I restored `src/` after each, and `git status` showed it clean.
  1. Accepting an `AcceptedByCheck` for asked-for work made
     `tests/release/test_rule_10.py::test_rule_10_asked_for_work_needs_the_clients_acceptance` fail
     (both parameters).
  2. Writing `reason` into the reply data made 37 tests fail. They include
     `tests/modules/github/put/test_rule_23.py::test_rule_23_a_reply_never_holds_the_answers_reason`,
     `tests/release/test_rule_23.py::test_rule_23_no_error_holds_the_writes_reason`,
     `tests/release/test_rule_23.py::test_rule_23_the_record_never_holds_the_writes_reason`, and
     `test_put_call.py::test_a_refusal_comes_back_with_its_case_in_sds_own_words`.
  3. Dropping the round filter on `AcceptedByCheck` made
     `tests/release/test_rule_10.py::test_rule_10_the_checks_acceptance_of_an_earlier_round_doesnt_count`
     fail.
- **`make check` locally.** I ran it with
  `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_440` on the committed tree, and it ended
  with `all checks: passed`. The lines from that run:
  - `tests: passed (6491 tests collected, 6491 passed …)`. That's the 6,326 at `2ec4057` plus
    the 165 new tests.
  - `recorded failures: 0 failed`
  - `areas: passed (454 files of code)`
  - `words: passed (462 files)`
- **`code-standards risk`.** The verdict was `normal`, so `vendor-review` wasn't required and I
  didn't run it.
- **`/code-review` (medium).** It returned four findings. I changed no code for any of them; my
  reasoning is under "Self-review".
- **CI.** The lines from the PR's CI log are in "CI on the PR".

## CI on the PR

PR #78, run `47502976788`, on commit `1d18dd9`, job `make check` passed in 5m26s. The lines from
its log:

- `tests: passed (6491 tests collected, 6491 passed …)`
- `recorded failures: 0 failed`
- `areas: passed (454 files of code)`
- `words: passed (462 files)`
- `all checks: passed`

The only change after that run is this section of the report.

## Files changed

- `src/sds/release/stage.py` (new)
- `src/sds/release/__init__.py` (docstring)
- `src/sds/modules/github/put_call.py` (new)
- `src/sds/modules/github/__init__.py` (docstring)
- `src/sds/orchestrator/this_round.py` (new: the shared module of choice 3)
- `src/sds/verify/stage.py` (imports the moved reads; behavior unchanged)
- `tests/release/` (new): `conftest.py`, `test_the_stage.py`, `test_the_write_reply.py`, and
  `test_rule_10.py`, `test_rule_16.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`,
  `test_rule_27.py`, and `test_rule_30.py`
- `tests/modules/github/put/` (new): `conftest.py`, `test_put_call.py`, `test_rule_23.py`, and
  `test_rule_30.py`. These sit in a sub-directory because `tests/modules/github/test_rule_23.py` and
  `test_rule_30.py` already exist and aren't mine to change.
- `docs/superpowers/reports/p2-s4-release-merge-report.md` (this report)

## Self-review

`/code-review` returned four findings, and I kept the code as built for each:

1. **"Done accepts any commit, not only the candidate's."** I'm not adopting this one.
   `writer._settle` answers `PutAnswer(DONE, tip)`, where the tip holds the candidate and can be a
   later commit, so requiring `commit == candidate` would refuse an answer the writer really gives.
   Done and already there both raise `NotBuiltError` here, so no commit is used yet. I raise this
   under "Concerns" for the deploy piece.
2. **"Already there could reasonably act on nothing."** Choice 7 sets `(member,)` for both done and
   already there, so I followed it.
3. **"The `MakesLineError` re-export."** Existing tests (`tests/orchestrator/verify/test_rule_6.py`
   and `test_the_stage.py`) import it from `sds.verify.stage`, and I can't edit them. The
   `as MakesLineError` alias is the explicit re-export, and it adds no copy: it's the same class
   (`test_verify_raises_the_same_error_for_makes_line`).
4. **"A reply that raises each time never progresses."** This is the intended behavior. The work
   stays at Release until its time limit raises it (rule 21), and
   `test_rule_21_a_kept_reply_raises_each_time_with_no_second_call` shows that no second call
   goes out.

## Concerns

- **`reply`'s signature differs from choice 6's wording.** It's `reply(candidate, verified,
  answer)`, not `reply(answer: PutAnswer)`. Choice 7 needs the reply to name its candidate and
  `verified`, and a `PutAnswer`'s `asked` is free text, so I pass the two commits in, as
  `files_changed_call.reply(base, commit, read)` does. I didn't treat this as a stop point.
- **Already there's `acted_on`.** Per choice 7, the stage requires `(member,)` for already there as
  well as done. The station piece must reply the same way, even when the write sent nothing.

- **A done answer's commit.** The writer gives the branch's tip for done after `_settle`, which may be
  a later commit than the candidate's. Rule 27 matches by the candidate's fingerprint, and the stage
  records nothing from the reply yet. The deploy piece needs to decide what it reads from done and
  already there: the candidate, never the tip, as HQ's scope notes say.
- **Rule 16's stage.** Rule 16 is listed for Verify, and Release reads a stood-in reply the same way.
  `this_round.by_the_module` is now the one home for that read.
- **Choice 7's "from another round" row.** I covered it by reading only this round's replies, as
  described under the small choices. If HQ meant a raise for a record that holds a reply of this
  call's name in another round, that case can't arise with the record's keys.
- **Standards.** None of the listed standards is left uncovered by this change.

## Rules followed

- **5 (the flow runs one way):** The stage gives back only a call, or raises. It names no next stage,
  and acceptance gates it at the start (`test_rule_10.py`).
- **6 (every stage is accounted for):** No answer here ends the stage, so the stage writes no line.
  Release reached with nothing made is refused by name, never given a nothing-needed line, because a
  restart's Release is a landlord ask (`test_release_reached_with_nothing_made_is_refused_by_name`).
- **9 (a change that breaks the app is rolled back):** Not built here. Rolling back and holding are
  left out on purpose (the handoff's "Left out").
- **10 (two acceptances):** The stage reads the door, and requires the client's `Accepted` for asked-for
  work and the `AcceptedByCheck` for other work, with neither standing in for the other
  (`tests/release/test_rule_10.py`, mutation 1).
- **11 (the record names who acted):** The stage adds no entry. A reply's actor is read, and only the
  module's own reply is used (`test_rule_16.py`).
- **16 (SDS checks a step done by hand):** A person standing in, or any actor but the module, raises
  `NotByTheModuleError`, whatever the reply says (`tests/release/test_rule_16.py`).
- **18 (no instance holds the full hosting credential):** Not built here. The station, the token, and
  the landlord's part are left out. The token never reaches this code.
- **21 (work never waits silently; a retry is safe):** The same `Given` gives the same call with a
  fixed name. A kept reply raises each time with no second call, so the stage's time limit raises
  the work (`tests/release/test_rule_21.py`).
- **23 (a secret never appears in the record):** The reply data never holds `PutAnswer.reason`, and no
  error or entry holds the reason or the reply's text (`tests/modules/github/put/test_rule_23.py`,
  `tests/release/test_rule_23.py`, mutation 2).
- **25 (a module acts only on what its work names):** The call's `may_act_on` is `(member,)` from the
  work's own first entry, and `may_delete` is `()`. It passes `contract_problems` for the work's own
  member and fails for another. A reply's `acted_on` must be exactly `(member,)` or `()` by answer
  (`tests/release/test_rule_25.py`).
- **27 (Release puts live the exact candidate Verify checked):** The ask names exactly this round's
  `Made` commit and base. An earlier round's reply never answers, and a reply about another candidate
  or `verified` is couldn't check (`tests/release/test_rule_27.py`).
- **28 (SDS only adds to the record):** The stage adds nothing. The record's refusal of a second
  `Made` in one round is pinned.
- **30 (everything from outside is checked):** `read_reply` is strict. Every other shape raises
  `CouldntCheck` in fixed words, and the stage raises it as couldn't check
  (`tests/modules/github/put/test_rule_30.py`, `tests/release/test_rule_30.py`).
- **34 (Make can't change what Verify checks):** Untouched. Verify's checks and behavior don't change,
  and the moved reads are identical.
- **35 (the Warden's stop outranks everything):** Untouched. The conveyor reads the stop before it
  places any call, and the stage has no way to call a station itself.
- **36 (a rolled-back change is held):** Not built here. Rolling back and holding are left out on
  purpose.

## Build qualities

1. **Every fact has one home:** I moved Verify's reads to `this_round`, not copied them. `MODULE` comes
   from `files_changed_call`, the call's name is `put_call.ASKED`, and the JSON reads reuse
   `_call_json`.
2. **"Couldn't check" is never reported as "fine":** An unreadable reply and the module's own couldn't
   check each raise by name. Neither is read as done.
3. **One part does one job:** `put_call` holds the call's text, `this_round` holds the round's reads,
   and the stage holds Release's order of checks.
4. **Parts talk through a stated contract:** The stage gives back a `Returned` that passes
   `contract_problems` (`test_rule_25_the_call_passes_the_contract_for_the_works_own_member`).
5. **Tests prove behavior, and they run:** The new tests are collected and pass, and both mutations
   fail them.
6. **Nothing dead stays:** I removed Verify's private copies, and every new name is used.
7. **A document says what the code does:** The module docstrings describe this piece's behavior,
   including where it stops.
8. **A standard that matters is checked by a machine:** `make check`'s lint, types, words, and areas
   checks ran and passed.

## Standards followed

- **Code Brain 4 (BLOCK), never swallow an exception:** I swallow nothing. `CouldntCheck` from
  `read_reply` is raised again as `CouldntCheckError`, with an inline "Not swallowed" comment, and
  every unbuilt case raises by name.
- **Code Brain 5 (BLOCK), never log secrets:** The change adds no logging. The reply data never holds
  a reason, and no error repeats a reply.
- **Code Brain 3 (BLOCK), structured JSON logs:** Not applicable. The change adds no logging.
- **Code Brain 7 (WARN), exceptions carry context:** Each error names the work and the case by a fixed
  constant, never a reply's text.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format and pyright
  pass. `make check` passes. Tests were written before the code, the rule tests follow the
  `test_rule_<n>_…` names, and nothing is skipped or recorded as a failure.
