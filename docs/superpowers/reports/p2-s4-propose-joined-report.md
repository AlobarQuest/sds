Outcome: done

# Report: join Propose to the conveyor (p2-s4-propose-joined, W-410)

PR: https://github.com/AlobarQuest/sds/pull/51, branch `hq/p2-s4-propose-joined`, from `origin/main`
`3e6a9b2`. Not merged.

## What I built

- **Propose's stage**, `src/sds/propose/stage.py`, `ProposeStage`:
  - With no proposal version in this round, it gives back `Outcome.CALL` with a `ModelCall`. The call's
    name is `DRAFT_CALL` ("draft a proposal"). Its ask is `ASK`, which is fixed words naming each of
    `DRAFT_PARTS`, `FLAG`, and each case for the Warden, then a blank line and the `Requested` entry's
    text.
  - With a `Proposed` in this round, it gives back `Outcome.DONE` with the line
    `proposal version <number> is in the record`. It gives back no `names` and no facts, and reads only
    the entry's number.
  - With no `Requested` entry, it raises `OtherWorkNotSettledError`, whose message is "<work>: what
    Propose takes in for other work isn't settled".
  - `request_of` is the one place the request is found, for the stage and for the conveyor. The client and
    the member come only from it.
  - `SIZE_CHECK` is the module actor, `Actor(MODULE, "the size check")`, declared once.
- **The conveyor's draft read**, in `src/sds/orchestrator/conveyor.py`. `_draft_to_read` and `_read_draft`
  sit in `step()` after `_ask` and before `_run`; `_ask` is unchanged. The step fires only when all of
  these hold:
  - The work is at Propose.
  - `place.proposed` is None.
  - A `Replied` to `DRAFT_CALL` is in this round.

  A request that came to the Warden is answered earlier in `step()`. The step calls
  `read_draft(reply.data, client=, member=, size_limit=)` and adds one entry through `_keep`:
  - `Drafted`: `Proposed` number 1, by the `Replied`'s actor. The step answers `RAN`.
  - `ToTheWarden` by a model: `CameToTheWarden` by the `Replied`'s actor.
  - `ToTheWarden` by a module: `CameToTheWarden` by `SIZE_CHECK`. Both answer `CAME_TO_THE_WARDEN` with
    the entry's `said`, and every later step answers the same.
  - `Refused`: `_stop` with `the draft is refused: <Refusal value>`. The `Replied` stays in the record, and
    the docstring states how this differs from `_ask`'s refusal.
- **The size limit is passed in.** `Orchestrator.size_limit` is a required value. `__post_init__` checks it
  with `check_size_limit`, which is `draft.py`'s `_check_limit` made public so the check has one home. A
  refusal names `proposal_size_limit`. It isn't wired into any instance's declarations.
- **`Place.proposed`** is the `Proposed` at the work's stage and round, read from the record.
  `place.proposed_here` is shared with the stage. `_came_to_the_warden` became the generic `_here`, which
  both use.
- **Area statements**: Propose's says the stage is joined, and what it takes in and gives out.
  The orchestrator's says it takes the size limit's value and reads Propose's draft.

## Scope amendment (from HQ's answer to my question)

HQ allowed one argument, `size_limit=3`, at the `Orchestrator(...)` call in each of these files. Nothing
else in them changed:

- `tests/record/test_the_conveyor_on_the_record.py`
- `tests/instance/conftest.py`

## Tests and checks run

- `make check` locally, with `SDS_TEST_DATABASE` set to my own database, `sds_test_hq_w_410`: `all checks:
  passed`. Lint, format, types, tests, areas, words, secrets, and secret files all passed.
  The recorded-failures list keeps only rule 2's listed test.
- CI on PR #51 (run 47248690213): `make check` passed. The tests check ran from 02:04:35 to 02:13:33, about
  9 minutes, under the 15-minute revisit line.
- Collected tests: 4,598 before, at `3e6a9b2`; 4,654 after (+56).
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium) gave three nits. The following section covers each.

The tests the handoff asks for are in the following files:

| The handoff asks | Test |
|---|---|
| A drafted reply adds `Proposed` 1 by the model, Propose's line is done, and the work moves to Decide | `tests/orchestrator/propose/test_the_draft_read.py::test_a_drafted_reply_adds_proposal_version_1_and_the_work_moves_to_decide` |
| A flag adds `CameToTheWarden` by the model; `step` answers `CAME_TO_THE_WARDEN` | `test_the_draft_read.py::test_a_flag_brings_the_work_to_the_warden_called_by_the_model`, `test_rule_11.py` |
| A list over the limit adds it by the size check | `test_the_draft_read.py::test_a_list_over_the_size_limit_...`, `test_rule_11.py::test_rule_11_too_big_is_by_the_size_check_a_module` |
| A refused draft stops the work, with no reply text in the reason, and the `Replied` is kept | `test_rule_30.py`, `test_the_draft_read.py::test_a_refused_draft_stops_...` |
| Two drafts that differ only in text give back the same `Returned` | `test_rule_22.py::test_rule_22_two_drafts_that_differ_only_in_their_text_give_back_the_same`, `tests/propose/stage/test_the_stage.py` |
| Each step repeated at a later `now` adds nothing and raises nothing | `test_rule_21.py` (drafted, flagged, too big, and refused) |
| A reply with a secret's shape is stopped by the screen | `test_rule_23.py` (each sample shape) |
| Work with no `Requested` is refused by name | `test_the_draft_read.py::test_work_with_no_request_is_refused_by_name`, `test_the_stage.py` |

All of these paths are under `tests/orchestrator/propose/` unless the row gives another path.
`test_rule_20.py` there proves the orchestrator refuses a size limit the setting doesn't allow, by name.

## Files changed

- `src/sds/propose/stage.py` (new)
- `src/sds/propose/__init__.py`
- `src/sds/propose/draft.py`: `_check_limit` renamed to `check_size_limit`.
- `src/sds/orchestrator/conveyor.py`
- `src/sds/orchestrator/place.py`
- `src/sds/orchestrator/__init__.py`
- `tests/orchestrator/conftest.py`: `Flow.size_limit = 3`, passed to the orchestrator.
- `tests/orchestrator/propose/`: `conftest.py`, `test_the_draft_read.py`, and `test_rule_11.py`,
  `test_rule_20.py`, `test_rule_21.py`, `test_rule_22.py`, `test_rule_23.py`, and `test_rule_30.py` (new).
- `tests/propose/stage/test_the_stage.py` (new)
- The two amended files in the scope amendment section.

## Self-review

- `/code-review` nit: "the version is always number 1". This is on purpose. A second version at Propose is
  left out of the handoff, and Propose's round is always 1, because rounds rise only at Make. I made no
  change.
- `/code-review` nit: "other callers lack `size_limit`". `grep 'Orchestrator('` over `src/` finds none.
  The only callers are the three test sites, all updated. I made no change.
- `/code-review` nit: Propose's statement said the size limit is something "no instance reads yet". I
  reworded it to say the orchestrator's caller gives the value.

## Small choices I made

- **No request: a raised error, not a refused `Returned`.** `contract_problems` gives only its own fixed
  words, so a refused `Returned` can't carry the name. `OtherWorkNotSettledError` is the cause of the
  conveyor's existing `StageRaisedError`. The conveyor's draft read uses the same `request_of`, so it
  raises the same error.
- **The draft step's answer.** It answers `RAN` after `Proposed`, and `CAME_TO_THE_WARDEN` at once after a
  flag or the size check. No `StepKind` was added.
- **Names.** The draft call is `"draft a proposal"`, and the module actor is `"the size check"`. The stop
  reason is `the draft is refused: <Refusal value>`.
- **Test helpers.** `tests/orchestrator/propose/conftest.py` has its own small draft builders. It doesn't
  import `tests/propose/draft/conftest.py`, because the make-check self-test's cut-down copy drops other
  areas' tests, and the import broke it. That makes the builders a near-copy of a test helper (build
  quality 1). Both are test code in separate areas.

## Concerns

- A stage that calls `DRAFT_CALL` again after a `Replied`, with no `Proposed`, can't happen through the
  conveyor, because the draft read comes first. If a record were made by hand, the contract would refuse
  the repeated call name, which is a `REFUSED` step.
- The ask's fixed words aren't a real prompt; a real model station and its prompt are left out of the
  handoff.
- The handoff's Standards section covers everything this change touches. No new logging was added.

## Rules followed

- **5 (the flow runs one way):** A drafted work moves forward from Propose to Decide through `next_move`.
  A refused draft stops the work, and nothing returns.
- **6 (every stage is accounted for):** Propose's line is `DONE`, `proposal version N is in the record`,
  once a version is there. Work that came to the Warden keeps the existing rule: no line until the Warden
  acts.
- **21 (a retry is safe):** The draft step checks `place.proposed` and the earlier
  `came_to_the_warden` answer before it reads. `Entry.at` isn't compared, so a repeat adds nothing.
  `test_rule_21.py` goes back to every point after the request at a later `now`, for all four answers.
  The record ends the same and nothing raises.
- **25 (a module acts only on what its work names):** No module is called. The size check is a mechanical
  count inside `read_draft` that acts on nothing. Its actor only names who called the case.
- **30 (outside input is checked):** The model's reply is read only by `read_draft`, which accepts a shape
  or refuses it. A refusal stops the work, with fixed words (`test_rule_30.py`).
- **11 (the record names who acted):** `Proposed` is by the model that replied. `CameToTheWarden` is by
  that model, or by `SIZE_CHECK`, a module (`test_rule_11.py`).
- **28 (only adds):** The draft step only adds one entry through `_keep`. Nothing is edited or removed.
- **13 (a model never holds a secret):** The ask holds fixed words and the request's text, which Intake
  stored through the secret screen. The `Called` entry is screened again before any station is asked.
- **22 (nothing a model returns decides):** The stage reads no model text, and
  `_without_a_models_words` is unchanged. `test_rule_22.py` shows that two drafts differing only in text
  give back the same `Returned`, and that the stage's given holds no reply data. A flag only brings the
  work to the Warden.
- **23 (a secret goes from the store to its user):** Every new entry goes through `_keep`. A draft with a
  secret's shape is stopped at its `Replied`, as before, and no reason repeats it (`test_rule_23.py`).
- **20 (settings are checked at start):** The orchestrator refuses a size limit the setting doesn't allow,
  naming `proposal_size_limit`, when it's built (`test_rule_20.py`). The instance's start-up check isn't
  wired; the handoff leaves that out.
- **32 (a setting only narrows):** `check_size_limit` uses `SIZE_LIMIT.allows`, which keeps the value
  between 1 and `MOST_ITEMS`.
- **35 (the Warden's stop outranks everything):** The draft step comes after `read_stop` in `step()`, so a
  held stage reads no draft.

## Standards followed

- **Code Brain 4 (never swallow an exception):** No `except` was added. A refused draft is a named
  `Stopped`, and work with no request raises a named error that the conveyor wraps and raises.
- **Code Brain 5 (never log secrets or bodies):** Nothing is logged. The stop reason is fixed words and
  the `Refusal` value, with no reply or client text (`test_rule_30.py` checks this). The no-request error
  names only the work's id.
- **Code Brain 3 (structured JSON logs):** Not applicable; this change adds no logging.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and Pyright pass, with no
  new suppression comments. CI's `make check` passed. The tests prove behavior through the conveyor with
  the existing `Flow` helpers.
