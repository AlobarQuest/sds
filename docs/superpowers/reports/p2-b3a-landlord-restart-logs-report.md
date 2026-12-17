Outcome: done

# B3a: the landlord's restart and read-logs asks (W-609)

## What I built
- **Restart** (`POST /v1/restart`, `{resource, ask_id}` → `202` echo, or `403`): restarts one app on the asking client's list. The journal records the ask (`restarts/<client>.<ask id>.json`) just before Coolify is asked, and again once Coolify started the restart. Asking again with the same ask id answers started and restarts nothing. An ask left unfinished is couldn't check every time it's asked again. One client's restarts take turns.
- **Logs** (`POST /v1/logs`, `{resource, lines}` → `200 {resource, logs}`, or `403`): reads one app's or database's container logs. Lines are capped by `SDS_LANDLORD_LOGS_LINES` (default 1000), and the reply by `SDS_LANDLORD_LOGS_BYTES` (default 256 KiB), keeping whole lines. The text goes only into the reply.
- **Callers** in `identity_and_secrets/`: `landlord_restart.py` (`RestartCaller`) and `landlord_logs.py` (`LogsCaller`), each its contract and its caller. Each reply is checked whole, and anything else is couldn't check. Log text comes back as a `LogText`: only `reveal()` gives the text, its `repr` gives a line count, and it can't be pickled, copied, or written as JSON. An `Asker` in `landlord_replies.py` sends one ask for both callers.
- **Coolify** (`coolify.py`): `restart`, `app_logs`, `database_logs`. **Fold-in:** a repeat create for a de-listed client is now refused (`create_asks.py` checks the list before the journal).
- Docs: the dev settings table and `deploy/dev/landlord.environment.example.toml` have the two new settings.

## Coolify endpoints (from Coolify's API docs and its `openapi.json`)
- Restart: `POST /api/v1/applications/{uuid}/restart` → `200 {message, deployment_uuid}`. The adapter needs a non-blank `deployment_uuid`.
- Logs: `GET /api/v1/applications/{uuid}/logs?lines=N` and `GET /api/v1/databases/{uuid}/logs?lines=N` → `200 {"logs": "<text>"}`. `lines` is at most 10000, which is also the contract's `MOST_LINES`.
- Not confirmed without the dev Coolify (R6 checks these):
  - Whether the dev Coolify's version uses POST for restart; older v4 releases used GET.
  - Whether `deployment_uuid` is always present; the spec doesn't mark it required.
  - The database logs endpoint, which the fetch read only from summaries of the spec.
  - Whether logs need the token's `read:sensitive` ability (see concerns).

## Checks
- `make check`: lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and recorded failures all passed. Tests: 18,799 collected, 17,610 passed. Every failure needs `SDS_TEST_DATABASE`, which the local Postgres can't serve, as earlier reports found, plus the make-check self-test that sees those. CI must prove them. The rule-33 test no longer fails on main.
- New and changed tests: `tests/landlord tests/identity_and_secrets/landlord`, 3301 passed.
- `code-standards risk`: high-risk (secrets paths).
- `vendor-review`: Claude and Codex ran; agy is off by configuration. One finding, cited by both seats: the restart was recorded only after Coolify was asked, so a lost reply could restart twice. I fixed it (pending record first) with a test.
- `/code-review` (medium): four nits.
  - Fixed: a blank last line could cut the logs to nothing (test added).
  - Documented: an unfinished ask id stays couldn't check, so the caller uses a new one; restart records are kept.
  - Kept as the handoff asked: a de-listed client's repeat create is refused.

## Concerns
- **Coolify token scope:** Coolify's logs endpoints need the token's `read:sensitive` (or root) ability. The runbook's `landlord-coolify-token` has "read, write, and deploy". Until the Warden decides whether to widen it, I haven't changed the runbook. Without it, logs are couldn't check, which is safe.
- A restart whose Coolify call failed in a way that can't have queued anything (for example a 4xx) still leaves its ask id couldn't check. `VendorFailed` doesn't tell "no answer" from "refused". B3b must make a new ask id after a 503.
- `restarts/` records are never pruned (a few bytes each).

## Calls
- Ask id shape: a lowercase DNS label (a uuid fits). This reuses `is_a_name`, so there's no second shape.
- An ask id asked again for another app is `400`, since an ask id names one ask.
- Logs reply has no "cut" flag; the contract says the landlord may give fewer lines.
- Lines and bytes caps live in `settings.py` (`LogsCaps`), with `Landlord.logs_caps` required. I wired `__main__` and the test conftest; W-605's PR is on main, so I could edit them.
- I added a rule-18 test to the existing `tests/landlord/creates/test_rule_18.py` for the fold-in, since a rule's test lives in its `test_rule_<n>.py`.
- `is_a_name` is now a `TypeGuard[str]` (it narrows types for pyright; no behaviour change).

## Rules followed
- 5: no flow change; these are landlord asks outside the stages.
- 6: not applicable; no stage record is written by this piece.
- 21: a repeat restart with the same ask id answers the same and restarts nothing; an unfinished one never restarts again; logs are a read, safe to repeat. Tests: `hosting_asks/test_rule_21.py`.
- 25: each ask acts only on the one named app or database. A restart deletes nothing.
- 30: the landlord checks each body (`hosting_asks/test_rule_30.py`); the adapter checks Coolify's replies; the callers check the landlord's replies (`restart_logs/test_rule_30.py`).
- 9, 36: not applicable here; B3b (Watch and report's restart) uses these asks.
- 11: not applicable; the callers write no record. B3b's record names the actor.
- 28: no record rows are touched.
- 12: each ask is for the asking client's own resources only.
- 18: refusals for another client's resource, a name not on the list, a de-listed client, and a de-listed client's repeat restart or create (`hosting_asks/test_rule_18.py`, `creates/test_rule_18.py`).
- 23: log text never reaches a landlord log line, a caller's log, a repr, or anything that can be serialized. The credential appears only in the Authorization header (`hosting_asks/test_rule_23.py`, `restart_logs/test_rule_23.py`).
- 35: not applicable; the stop switch isn't touched.

## Standards followed
- Code Brain 5: log lines name the ask, client, resource, and status, never logs, bodies, or headers.
- Code Brain 4: every except is commented "Not swallowed" and answered as couldn't check or None.
- Code Brain 3: the landlord's existing JSON-lines `log` to stdout.
- Infra Brain 2, 591–593: no secrets, tokens, or `.env` files; test credentials are made-up and assembled at run time.
- Infra Brain 3: no images added; the example settings keep their digest pins.
- Infra Brain 211: PR against `main`.
- Roads linting-formatting, ci-gate, testing-strategy: ruff and pyright are clean; tests were written and committed before the code.
- Secrets quickstart: no secret handling changed; the landlord credential is still read at each ask.
