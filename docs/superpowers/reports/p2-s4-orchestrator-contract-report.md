Outcome: done

# Report: the orchestrator's contract

Worker: W-358. Handoff: `p2-s4-orchestrator-contract`. PR: [AlobarQuest/sds pull request 2](https://github.com/AlobarQuest/sds/pull/2), not merged.

- **CI:** [run 46520778712](https://github.com/AlobarQuest/sds/actions/runs/46520778712), on `722e539`, ends `all checks: passed`. The commits after it change this report only.
- **Tests collected:** 134 before, 861 after. The 727 added tests are all in `tests/orchestrator/`.
- **Stop points:** none reached. Each case the model doesn't state is refused by name, except one: what accepts work that the client didn't ask for. There I applied rules 5 and 10 as written, so the work waits (concern 1).

## What I built

Everything is in `src/sds/orchestrator/`: pure Python with no database, HTTP, schedule, clock read, or logging. Times are passed in.

| Point | Where | What it does |
|---|---|---|
| 1. Stages and order | `stages.py` | One enum, in order. `test_stages.py` holds the names and order to `sds.checks.areas` |
| 2. Given and given back | `stage_contract.py`, `entries.py` | A stage gets `Given` (the work, the stage, the round, the record's entries) and gives back one `Returned`: done, nothing was needed, failed, or "call this station", with its line. It has no way to name a next stage or to move work |
| 3. What's next | `next_move.py`, `place.py` | `where_it_stands` reads the place from the record's entries, with no counter kept anywhere else. `next_move` works out the next from the place and the outcome, or raises `UnstatedCaseError` with the case's name |
| 4. Time limits, repeats | `limits.py`, `entries.py`, `conveyor.py` | A limit is required for each of the seven stages. An entry's key is what it's about, so a repeat adds nothing and a conflicting entry raises |
| 5. Who acted | `actors.py`, `entries.py` | Five kinds. Each kind of entry says which of them may be its actor |
| 6. Stations | `calls.py`, `stations.py` | A stage gives back a call; the orchestrator records it, asks the stop, and asks the station |
| 7. The stop | `stop.py`, `conveyor.py` | A step reads the stop, then does at most one act. Anything but a clear answer holds the work |
| 8. The record | `record.py` | Two methods, `entries` and `add`. The in-memory one is in `tests/orchestrator/conftest.py` |
| 9. Conformance | `conformance.py` | `check_stage(stage, givens)` gives passed, failed, or couldn't check |

The area's `__init__.py` statement is more exact. No other area's statement, and nothing in `src/sds/checks/`, changed.

## The rule tests, and what each leaves

The commit `4186af3` holds the rule tests, before any code.

| Rule | What the tests here hold | What's left, and for which area |
|---|---|---|
| 4 | Work that stands nowhere can only go to Intake | That nothing starts work another way: Intake |
| 5 | Over every stage, outcome, acceptance, and round: work goes to the following stage, or a failed round goes to Make. Decide is entered once. Release waits for an acceptance of this round, after Verify's line, by a person at the client. (That last part is rule 10's wording, not rule 5's: a ruling on who accepts changes it without weakening rule 5) | How the client accepts, tied to a login and a fingerprint: Verify and Release (rules 10, 27, and 31) |
| 6 | Every stage has a line. An empty line is refused. A round that fails at Make gets a line at Verify | Whether a line is true: each stage |
| 11 | No entry without one of the five kinds. Only the instance moves, stops, or ends a stage. A reply from the wrong kind of actor stops the work | Proving who an actor is: identity and secrets. Storing it: the record |
| 21 | A limit for each stage; work past it answers that it is. Every step can be repeated from every point in the record | Sending the alert: the alert path. Asking on a timer: the instance. Calling a module twice without harm: each module |
| 22 | A stage isn't given what a model said, and five different model replies give the same history | That a module or person who's passed a model's words doesn't act on them as a decision: Modules and Decide. Merging: Release |
| 25 | A call names only what Intake or Propose named. What will be deleted is in the record before the call. A reply that says it acted on anything else stops the work | What a module really does, and not what it replies: Modules |
| 32 | Missing or bad limits and budgets, and a stop that can't be read, refuse | Every other setting: the instance |
| 35 | The stop is asked before every move, stage run, and station call, and it can be pulled at each act | The switch itself, and lanes: the instance, and the stages that have lanes |
| 37 | Attempts and cost are both enforced, at both sides of each boundary. Stopped work stays stopped | A model station that keeps to the limit it's told: Make |

No rule's test is skipped, marked, or failing (D-92). The "what's left" column names the tests still to be written.

## Choices I made where the model leaves it open

1. **A stage gives back its call.** It doesn't hold a station, so the stop is always asked between the two, and each call is in the record first.
2. **A stage can't read a model's words.** It can pass a reply on by its key, for example to a module that checks it. A stage that needs a decision from them needs a module or a person.
3. **A round that fails at Make** gets a line at Verify ("nothing was needed, because Make failed") from the instance. Verify isn't run.
4. **A stop by the budget is an entry,** and there's no way to start the work again or to raise its budget.
5. **`attempts` bounds two things, each on its own:** rounds, and model calls at Make. Rule 37's stage is Make, so a model call elsewhere has no budget.
6. **Work stays at Verify until it's accepted,** so the wait uses Verify's limit. Work at exactly its limit isn't past it. A new round restarts the limit. Stopped or held work is still past its limit.
7. **What a piece of work names** comes only from Intake and Propose. A module call can name nothing.
8. **A person asked to stand in for a module keeps that call,** even if the module is built before they reply.
9. **Results of a stage are always the instance's.** A person, module, or model is the actor on the reply.
10. **A refused step isn't added to the record.** It's worked out again each time, and it's always an alert. A reply that breaks the contract is different: it adds a stop, without the reply's contents, because they could hold a secret. So the record doesn't keep the refused reply.
11. **A stage or station that raises** raises an error that names it. Nothing is added, and the call can be placed again.
12. **The instance's stop is asked about the stage the work is at,** so a move into a stopped stage happens, and then nothing there runs.

13. **A held step isn't an alert,** even when the stop can't be read. The work shows as past its limit later, and the step's reason says why at once. The Warden may want an unreadable stop to be an alert itself.

### Cases refused by name

Acceptance isn't one of these: work with no acceptance waits (concern 1).


- A failure at Intake, Propose, Decide, Release, or Watch and report. A client who refuses is among these.
- Make or Release done when Decide decided nothing. Make's candidate isn't live then, but for Release this is found after it acted.
- Verify checked nothing when Make made a candidate.
- A stage that isn't joined, and a call that no station takes.

## Version 1's findings

| Finding | Answer |
|---|---|
| ORCH-070 (ORC-090, ORC-092) | Ruled out here. There's no command that names a target. The only return is to Make, through the budget (`test_rule_5_only_a_failed_round_goes_back_and_only_to_make`, `test_rule_37_a_larger_budget_does_not_start_stopped_work_again`) |
| ORCH-032 (ORC-074, ORC-089) | Partly. Every stage has a limit whoever holds the work, and held, waiting, and stopped work all answer (rule 21's tests). Left: the alert path, and the timer that asks (the instance). Claims aren't built |
| ORCH-009 (ORC-084) | Not ruled out here. The only approval-like thing the contract takes is an acceptance whose actor is a person at the client, and it doesn't prove that person. Left: Decide, and identity and secrets |
| ARCH-002 (ORC-074) | Not ruled out here. This contract holds no credential and no claim. Left: identity and secrets, and the landlord. Question 2 stays open |
| ORCH-010 and ORCH-019 (found while reading, P3) | ORCH-010: where work stands is read again at each step. ORCH-019: claims aren't built |

ORC-089's lesson, that a limit has to cover every wait, is in rule 21's tests. ORC-090's (one writer, one event, safe repeat) is in the conveyor. I read only the index rows for detail rules 7, 28, and 122, so I don't say what this contract does about them. Whoever builds claims has to.

## Proofs

Twenty-six mutations, each made in place and restored from git. **All twenty-six made a test fail.** In the first run two survived; I added a test for each (names from any stage, and a stop that isn't kept). Five of them:

| Mutation | Failing tests (of 716 in the first run) |
|---|---|
| Verify's failure returns to Decide | 14, first `test_a_round_that_fails_at_verify_goes_round_again` |
| The stop check is dropped | 123, first `test_rule_21_work_that_is_held_by_the_stop_has_a_limit` |
| An unknown kind of actor is accepted | 5, first `test_rule_11_nothing_else_is_an_actor` |
| Release doesn't wait for acceptance | 8, first `test_release_waits_for_acceptance` |
| A stage reads what a model said | 7, first `test_rule_22_a_stage_is_not_given_what_a_model_said` |

The conformance check passes seven kinds of meeting stage, and fails 33 broken ones in its table (more are tested alone) on the point it names. A second test shows that the conveyor refuses each of those 33 with the same point. Couldn't check covers a stage that raises, no givens, and a given for another stage.

Other checks:

- `make check`: every answer passed, locally and in CI, on the final code.
- `/code-review` (medium): six findings. Four fixed or documented (facts with an empty value, a call's `passes`, the instance's type, and stopped work's limit, which I kept and tested). Kept: a time before the arrival raises, since None means all is well; and the conformance check's reason shows the error's message, as `run_check` does. It's for tests.
- `code-standards risk`: normal, so `vendor-review` wasn't needed.
- Security scanner (`--category security`): no BLOCK and no WARN, and one INFO finding.

## Files changed

`src/sds/orchestrator/` (15 files: `__init__`, `actors`, `budget`, `calls`, `conformance`, `conveyor`, `entries`, `limits`, `next_move`, `place`, `record`, `stage_contract`, `stages`, `stations`, `stop`), `tests/orchestrator/` (15 files with `conftest.py`), and this report.

## Self-review

The longest module is `conveyor.py`, at about 250 lines. `stage_contract.py` and `entries.py` are about 165 each.

- **Concurrent steps** are safe by key only if the record's `add` is one act, which `record.py` states. The record's handoff has to test it.
- **The code was written after its rule tests,** but the tests also changed as the code did: the test file helpers, one weak assertion, and the two surviving mutations.
- **A task** (a piece of one work) isn't in the contract. The model's rounds are on the work.

## Concerns

1. **Acceptance for work the client didn't ask for.** Rule 5 gates Release without exception, and rule 10 names the client. So work under a directive or a house rule (a nightly backup, a restart, a security patch), and a reported fact with nothing to accept, waits at Verify for a person at the client, then answers that it's past its limit. The Warden needs to say what accepts those before Release is built. The history (`plan/review/MODEL.md`) says "For work the client must see first, Release doesn't start until the client accepts the result". The model has no such qualifier, so the contract has none. This is the first thing to settle.
2. **A failure outside Make and Verify,** and what follows a stop. The model says SDS and the Warden may retry failed work, and doesn't say where it goes. The case is refused by name.
3. **Rule 37 and model calls outside Make** have no budget. The model uses inference at other stages.
4. **The lane part of rule 35** isn't in this contract: the conveyor asks by stage, because no lane exists.
5. **Rule 1's part:** the conveyor refuses a Make or Release that was done with nothing decided, but only afterward. Decide and Release must hold it before.
6. **The words "round", "call", "reply", "place", "entry", and "line"** are used in code in their ordinary sense or from the model's own sentences. None is in the glossary. If the Warden wants any of them there, or renamed, it's a rename only.
7. **No standard covers** idempotency or background jobs (both unpaved).
8. **The model changed while I worked** (G-124, sds-hq `975ad590`, 22:05 UTC). I built to the earlier text, and I read the difference at the end. Nothing here contradicts it:
   - The client accepts in Change Manager, which writes to the record. The contract reads an acceptance from the record, by a person at the client, so it fits.
   - Change Manager adds an answer to the record directly. The contract reads a `Replied` entry from there too, but the check that the right kind of actor answered (`reply_problem`) runs only on a reply that comes through a station. Until the record's one path runs that check, a reply added there from the wrong kind of actor counts. The record's handoff has to hold this.
   - A refusal is final for its proposal version, and unanswered work is reminded and expires. The contract doesn't have either: a refusal at Decide is still refused by name, and the model doesn't say where the work goes after one, or after it expires. This is for Decide.
   - Change Manager becomes an area. `test_stages.py` allows it anywhere after the seven stages in the list.

Where this repository's `CLAUDE.md` touches a rule, it doesn't disagree with any.

## Rules followed

| Rule | Answer |
|---|---|
| 1, 2, 7, 8, 31 | Decide's. The conveyor refuses a change that nothing decided (concern 5), and takes an acceptance only from a person at the client. The rest doesn't apply yet |
| 4, 5, 6, 11, 21, 22, 25, 32, 35, 37 | See the rule tests table |
| 30 | A reply and a stage's return are checked before use; the rest is each module's and Intake's |
| 9, 10, 16, 27, 34, 36 | Verify's, Release's, or Make's. An acceptance counts only for its round, and only after Verify's line. No entry can be skipped |
| 13, 23 | A model's call holds only text. No secret is used. A refused reply's contents aren't in any reason |
| 18, 24 | Don't apply: no credential |
| 20 | The orchestrator checks its settings when it's made, and names each |
| 28 | The record's interface only reads and adds. The rule's test is the record's |

| Build quality | Answer |
|---|---|
| 1 | One home each: stages and order, who may act, what problems a stage has (shared by the conveyor and the check), what a repeat is |
| 2 | The conformance check gives three answers. A stop, limit, or time that can't be read never reads as fine |
| 3 | 15 modules, each with one job |
| 4 | The contract, and the check of it |
| 5 | 727 tests, all run |
| 6 | No unused code. Ruff reports none |
| 7 | The area's statement matches |
| 8 | `make check` |

## Standards followed

| Standard | Answer |
|---|---|
| Code Brain 4 | Two deliberate catches. The stop's becomes a held step with its error type, with the reason inline. The conformance check's becomes couldn't check with the error. Elsewhere the error is raised again from the original |
| Code Brain 5 | Nothing is logged. Reply contents aren't in a step's reason |
| Code Brain 3, 10 | No logging, so no structlog |
| Code Brain 6 | No `print` |
| Code Brain 7 | Each raised error names the work, the stage, and the call |
| Code Brain 68 | Cascades in `next_move`, `budget`, and `reply_problem`; unmatched cases are refused by name |
| Infra Brain 211 | The PR is against `main` |
| Infra Brain 2, 591, 592, 593 | No secret, `.env`, or token |
| code-standards `STANDARDS.md` | Followed. No `noqa` or `type: ignore` |
| Code Brain 8, 9, 11, 238; Infra Brain 1, 3 to 6, 212, 1032 | Not applicable, as the handoff says |
| Roads `idempotency`, `background-jobs`, `versioning` | Unpaved, as the handoff says |
