Outcome: done

# B6f: a client's request is drafted by the model in a running instance

## What I built
- **Wired (item 1).** In `wiring.py`, the model station is `DraftStation(model, outside.model, outside.record, size_limit=..., tries=..., clock=clock, others=ModelLoop(...))`. A new wiring test sends a request through the wired instance, with a fake model, and finds a stored `Proposed` and its tasks.
- **Tasks in the record (item 2).** A new entry kind, `BrokenDown` (version number, tasks). The conveyor adds it before `Proposed`, by the same actor, so a step run again after it is a repeat (tested). The `Proposed` row and the fingerprint are unchanged; a test pins that the version's body and fingerprint hold no tasks. Make reads the tasks from the record (`change._tasks_of`) into a new `tasks` part of `AttemptAsk`, and the model's brief lists them. A version with no breakdown (the Warden's, or one kept before this change) gives Make no tasks. An attempt ask placed before this change, with no `tasks` key, reads as having none.
- **Tries from the record (item 3).** Every send of the draft call adds a `DraftTried` entry (try number, cost, and a `Refusal` or null for a draft it handed on), before any reply goes back. The station counts a round's tries from these and keeps no state in memory. After a restart, or after the conveyor failed to keep a reply, no try is given again. A reply's cost is the sum of every send in the round.
- **A retry says why (item 4).** After a refused try, the ask is followed by `AGAIN` with the `Refusal`'s fixed words, never the reply. `Refusal` moved to `propose/refusals.py` and gained `MODEL_COULDNT_CHECK`. The task check is shared from `propose/tasks.py`.
- **`propose_draft_tries` (item 5).** A setting from 1 to 3 (`propose/draft_tries.py`). 3 is the code's ceiling, so the setting can only narrow. It's in `THE_INSTANCES_SETTINGS`, the dev example settings (3), and the settings table in `docs/operations/dev-coolify-secrets-and-settings.md`.
- **Item 6.** A test that `secret_ids_of` raises `KeyError` for an unknown name. The module docstring now names `record_password` and states the `KeyError`.
- **Item 7: `SECONDS` raised from 1200 to 1500 (the fallback).** A test checks that it leaves 5 minutes inside the job's `timeout-minutes` (30).

## Item 7: where the time goes
Measured locally with `--durations`:
- The 19.6k ordinary tests take about 100 s.
- `tests/checks/test_make_check.py` takes about 425 s. Its 73 proofs each run a whole `make check` in a copy, about 4 s each (about 8 s with real pyright). The clean-tree proof takes about 130 s, because it runs the whole suite again.
- In CI, the tests step took 811 s on #265's passing run, and hit 1200 s on the failing one.
- `pytest-xdist -n 4` brought the suite from 6.5 to 5.2 min. Free memory on this host dropped to 167 MB, and 6 `make check` proofs failed. The report plugin would also need reworking for workers (collection, the xfail-at-teardown read, `-k` detection), so I didn't adopt it.
- The real fix is in the proofs: run `own_checks`' independent checks concurrently, or let the proofs share one synced copy. Both are outside this handoff's files.

## Checks run
- Local Postgres (a private trust-auth cluster on port 5629, removed after): record, instance, propose, make, orchestrator, end_to_end, and the dev kit's settings tests, 7535 passed.
- `make check` on the reviewed tree: every check passed (tests: 19709 collected, 19709 passed; recorded failures: 0).
- Final local `make check` on the head: 19717 of 19719 passed. Neither failure was from the code. The clean-tree proof's nested pyright was killed for memory on this host (exit 247), and tests and every other check passed in that copy. The copy-contents proof saw this report, which I wrote during the run. CI (#266): `make check` passed in 14m0s, and the three image builds passed.
- `/code-review` (medium): 5 findings. I fixed the docstring and the single number, and added the re-run test. The other two are concerns below.
- `code-standards risk`: high-risk (secrets: `secret_id_settings.py`, which got a docstring note and a test). `vendor-review` ran Claude and Codex (agy off by configuration), with 3 findings kept and none dropped. Both seats found that a good reply was outside the try count; fixed (every send is now a try). A pre-change attempt ask was unreadable; fixed and tested. Refused tries' cost is never budgeted; kept as a concern. I didn't rerun the vendor review on the fixes.

## Concerns
- **Refused tries' cost.** When all tries are refused, their cost sits in `DraftTried` entries, but the budget (`orchestrator/budget.py`, out of scope) never counts it. This predates the change. A follow-up could have the budget count `DraftTried` costs, and the reply count only its own send.
- **Deploying needs the new setting.** Every instance's settings file needs `propose_draft_tries`, or the instance refuses to start (rule 20). The dev example has it; the live dev instance's file must get it before this is deployed.
- **Tests and code landed together.** I wrote the station's rule 20/21/32 tests and the record tests first, and saw them fail, but each commit holds tests and code together.

## Calls
- **Tasks as a new entry kind, not a `Proposed` field.** That leaves the version's row equal to its stored content, as the record's fingerprint test expects, so the stop point isn't reached.
- **Every send is a try, the handed-on draft included.** This bounds paid sends even when the conveyor can't keep a reply.
- **`propose_draft_tries` has no default.** No setting has one, so the "default 3" is the code's ceiling and the dev value.
- **The retry text is one turn: the ask, then `AGAIN`.** I didn't replay the model's turn, since its reply is never echoed.
- **The breakdown is named by the version's number (1).** A Warden-written version has none.

## Rules followed
- 5: Nothing moves work backward. The station only replies at Propose; Make only reads tasks.
- 6: Propose's done line and the Warden case are unchanged. A work out of tries waits at Propose, with its `DraftTried` entries saying why.
- 21: Tries are counted from the record. Tests cover a restart, a reply the conveyor didn't keep, a step run again after `BrokenDown`, and exhausted tries waiting for the time limit.
- 30: Each reply is read by `read_draft` before use. A retry carries only fixed words. Make's ask reader stays strict, and an old ask reads as having no tasks.
- 34: Tasks only add to what Make's model is told. No check Verify runs reads them.
- 11: `BrokenDown` is by the draft's writer (a model or the Warden); `DraftTried` is by the model.
- 28: Both entries are added through `Record.add`. Repeats are no-ops, and conflicts raise (tested in memory and on PostgreSQL).
- 13: The station holds no credential, and the model is sent fixed words, the request, and refusal words.
- 22: The model only drafts. The conveyor writes the version and its tasks from the stored reply.
- 37: Make's budget is unchanged. A draft's cost rides on its reply (see Concerns).
- 19, 26: The station gets only the record of work (to read and add) and the adapter. No app reaches the instance.
- 23: `DraftTried` and the logs hold fixed words and numbers, never a reply. The record's secret screen covers both new kinds (`tests/record/test_rule_23.py`).
- 14, 15: The tries are a setting every instance has. No per-instance code.
- 20, 32: `propose_draft_tries` is read and checked at start and refused by name. It allows 1 to the code's 3 (tests in `tests/propose/station/`).
- 33: No dependency added (xdist was tried and removed). The lock is unchanged.
- 35: Unchanged. The conveyor reads the Warden's stop before any station.

## Standards followed
- Code Brain 3: logs go through structlog's JSON to stdout.
- Code Brain 4: nothing is swallowed. A record failure in the station raises out to the conveyor.
- Code Brain 5: no reply, request body, or credential is logged or recorded.
- BWS: no secret is touched. The `secret_id_settings.py` change is a docstring note and a test.
- Memory: I ran the touched areas locally. The full suite ran locally once; CI is the judge.
