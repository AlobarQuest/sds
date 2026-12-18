Outcome: done

# B6d: Propose's model draft for a client's request

## What I built
- **The stall.** Propose's stage already placed a "draft a proposal" model call, and the conveyor already reads a stored draft. But the instance's one model station is Make's `ModelLoop`, which raises on any call that isn't at Make.
- **`src/sds/propose/draft_station.py`, `DraftStation(actor, model, record, *, size_limit, others)`.** It takes Propose's draft call and sends `SYSTEM` (fixed words, shipped in the release, rule 14) plus the call's ask through the model station's adapter (`TalksToAModel`, which alone holds the credential). It reads the reply with `read_draft`, using the request's client, the member, and the size limit, so it reaches the same answer the conveyor will.
  - A draft, or a case for the Warden, becomes the reply, as the model, with the cost of every send.
  - A refused reply, or the adapter's couldn't check, is couldn't check: no reply yet, and the next step sends again, up to `MOST_TRIES` (3) for each work's round. After that it sends no more, the work waits at Propose, and Propose's time limit raises the alert.
  - Model calls at other stages go to `others`, which is Make's loop.
- **`draft.py`.**
  - The draft gains a `tasks` part: one or more texts, each given once. `Drafted.tasks` carries them beside the version, never in it, so the fingerprint doesn't cover them (D-112). They're read after the size count, so an over-limit draft always comes to the Warden as too big.
  - What the draft may touch is limited to `REQUEST_KINDS` (a file path, a named setting, a database), declared in `what_it_may_touch.py`. A secret or an app, the kinds only a module writes, is now refused (`NOT_A_REQUESTS_KIND`).
- I updated the docstrings of `propose/__init__.py` and `model_station/__init__.py`. I made no change to `model_station/` code: its contract already served.
- **The one call that wires it** (`src/sds/instance/wiring.py`, in `Stations(...)`): `model=DraftStation(Actor(ActorKind.MODEL, settings.value_of(MODEL_NAME)), outside.model, outside.record, size_limit=settings.value_of(SIZE_LIMIT), others=ModelLoop(...as today...))`.

## Checks run
- Tests were committed before the code (`d7f91cf`, then `9c22a69`). I fixed two review findings in `b2c9b4d`, and merged `origin/main`, which had no new commits.
- `tests/propose` and `tests/orchestrator/propose`: 724 passed. They include the flow test `tests/orchestrator/propose/test_the_draft_station.py`. It uses a fake model with the real Propose and Decide stages: a request reaches a stored proposal version 1 that waits for the client at Decide; a flagged or over-limit draft comes to the Warden; a bad reply waits after 3 sends and is past its limit later.
- `make check` against `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_623`: lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and secret names all passed, with recorded failures 0. Tests failed: 19421 collected, 18211 passed. As earlier reports found, the local Postgres refuses the test role (`fe_sendauth: no password supplied`). A full pytest run on the final commit sorted the failures from JUnit output: 18213 passed, 1202 failed on the database connection, and 8 more are database-bound too. Those 8 are 5 migration-command tests answering couldn't check (exit code 3), 2 health checks that couldn't reach the database, and the `make check` self-test. None of the failures is in `propose/` or `model_station/`. Both end-to-end tests pass. CI is the judge of the database tests.
- `code-standards risk`: normal. `/code-review` (medium) gave 4 findings. I fixed 2 (the request is now read before the send; the tasks are now read after the size count) and left 2 as concerns below.

## Concerns
- **The tasks aren't stored on their own.** The conveyor writes `Proposed(version=...)` only, so `Drafted.tasks` reaches no record entry. The tasks survive only inside the stored model reply (`Replied`), where `read_draft` can read them again. Storing them for Make needs an entry field in `orchestrator/` and `record/`, which I'm not allowed to change. This is a follow-up.
- **Rule 37.** The handoff says the model station enforces rule 37's budget. The conveyor does, and only for model calls at Make (`Budget.refuses_a_model_call`). A Propose draft's cost goes on its reply, so it is counted in the work's cost, but the only cap at Propose is `MOST_TRIES`. A send whose reply is never used (all 3 refused) is logged with its cost but never reaches the record.
- **The tries are counted in memory.** After a restart, a call with no stored reply gets its 3 tries again, as `ModelLoop` does today. The station's three dicts are never emptied while the instance runs.
- **Retries are fresh.** A retry sends the same conversation again; it doesn't tell the model why the last reply was refused.

## Calls
- **The router.** The station sends non-Propose model calls on to `others`, so wiring changes one call. A separate by-stage router would need `orchestrator/`.
- **Tries per step.** One send per step, with the tries spread across steps (as Release's couldn't-check asks are), not a loop inside one call.
- **`MOST_TRIES = 3` is a constant in `propose/`.** A setting would need `instance/`.
- **Tasks are required, at least one.** A breakdown with no step means nothing.
- **Secret and app kinds are refused in a draft,** following the existing comments that a request never touches either.
- **The record is read through a narrow `ReadsEntries` protocol,** because the station only reads.

## Rules followed
- 5: Nothing here moves work backward. The station only replies to Propose's call.
- 6: Propose still writes its done line, or a came-to-the-Warden entry. A bad reply leaves the work waiting at Propose, where the record shows the call with no reply.
- 21: The same call gives the same reply and sends nothing. Tries are capped, then the work waits and the time limit raises the alert. Tests: `tests/propose/station/test_rule_21.py`.
- 25: The station acts only on the call it's given: one work and round, the request's own text. It deletes nothing.
- 30: Every reply is checked by `read_draft` before it's replied (schema, closed kinds, the request's kinds, 262144-byte cap, tasks). The conveyor checks it again. Tests: `tests/propose/station/test_rule_30.py`, `tests/propose/draft/test_rule_30.py`.
- 11: The reply is by the model's actor; a too-big case is by the size check (a module); a flag is by the model.
- 28: The station adds nothing to the record, and the conveyor only adds.
- 13: The station holds no credential. Only the adapter does, and the model is sent only fixed words and the request.
- 22: The model only drafts or flags. The prompts never ask for a kind of change, an approval, a dependency, or a setting, and a draft naming one is refused. Tests: `tests/propose/station/test_rule_22.py`, plus a flow test where words claiming approval still wait for the client.
- 12: Not touched. The adapter reads the client's own key, as before.
- 23: Logs carry the work, the round, the try, the cost, and fixed-word reasons, never the reply. Tests: `tests/propose/station/test_rule_23.py`.
- 35: Unchanged. The conveyor reads the Warden's stop before any stage or station runs.

## Standards followed
- Code Brain 3: logs go through structlog's structured JSON to stdout.
- Code Brain 4: no exception is swallowed. The `ValueError` from a task's check becomes a named refusal, with a comment, and nothing else is caught.
- Code Brain 5: no reply text, request body, or credential is logged.
- BWS secret handling: no secret is touched, and the credential stays in the adapter.
