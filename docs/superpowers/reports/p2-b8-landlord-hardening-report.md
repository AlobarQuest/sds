Outcome: done

# B8: the landlord's open edges

**Fixed** (each with a test that failed first; tests committed before code):
1. `launch_network.py`, fixed. A refusal or time out counts as the rule only when the same probe on Docker's `bridge` network (outside the range) connects. Anything else is couldn't check, and the network is removed.
2. `reaper.py`, fixed. It acts only on a launch, probe, control, or network named as the landlord names them (`launch-<32 hex>`, `probe-`/`control-` + that) with its label. One with an unreadable expiry is left and logged, never taken as expired.
3. `launch_steps.py`, fixed. A step whose effect is unknown is kept with `"unknown": true`: any run answered couldn't check (exec dropped or raised), or a write Docker failed once it began writing. Every later step and read of that launch is then couldn't check (`launches.unsettled`). A write that failed before writing leaves later steps free.
4. `launch_read.py`, fixed. The second pass checks each path's mode and blob id against the first. A change between the two passes is couldn't check.
5. `launch_start.py`, fixed. A launch with a step done is never rebuilt. If its container stopped, the answer is couldn't check and everything is left for the reaper at its time limit. If its container went, the answer is gone (410), and its record is kept with its steps and marked ended. A start stopped before any step is rebuilt as before, and its record is no longer rewritten.
6. `place_secret.py`, partly fixed (see concerns). `id` exiting 126 or 127 is answered by an explicit `Answer` with the fixed reason `NO_ID`, not raised. Nothing is placed. The status stays 503, because the contract has no refusal for it.
7. `backups.py`/`r2.py`/`docker.py`, fixed in part. R2's list now pages with `continuation-token`, up to `MOST_PAGES` (100); a truncated page without a token fails. `execute_into` now attaches stderr and keeps its last 4 KiB (`ERRORS_CAP`), never written out. A failed dump's reason is `pg_dump exited N` plus one fixed phrase from `FAILURES` (connect, permission, version), never stderr's text. Memory: **not changed, listed**. Streaming the upload needs `Outbound.send` to take a stream, and `Outbound` is in `identity_and_secrets`.
8. `create_asks.py`/`created.py`/`coolify.py`/`journal.py`, fixed. A create Coolify refuses outright (`NothingMade`: 400/401/403/404/422, or never sent) removes its record, which frees the name and share. On a retry, an unfinished create is finished with the uuid Coolify holds under its name in the client's own project and environment (`GET /api/v1/projects/{uuid}/{env}`, rule 18). If Coolify holds none there and `SETTLE` (5 min) has passed since `asked_at`, the record is removed and the create runs again. Before then, or if the lookup fails, it stays held (couldn't check).

**Checks**
- `pytest tests/landlord`: 710 passed. `ruff check` and `ruff format` pass. `pyright` on `src/sds/landlord`, `tests/landlord`, `tests/fakes`, and `tests/end_to_end`: 0 errors. The words check passes.
- Local `make check`: lint, format, areas, secrets, secret files, pins, image pins, exception text, and secret names pass. Words passed after a reword. Types and tests couldn't check: pyright and pytest were killed (exit 247/−9) on this 5 GB machine.
- `tests/end_to_end` isn't run locally: the local Postgres needs a password I don't have. CI's `make check` on PR #259 **passed** (20m10s): types passed, and all 19,439 tests passed, the end-to-end test among them.
- `code-standards risk`: high-risk (secrets: `place_secret.py`).
- `/code-review` (medium) gave 10 findings. 3 are fixed: the unknown-effect flag in item 3, the went-container case in item 5, and the deadline check inside an stderr frame. 2 aren't bugs: every second-pass path is in the first pass, and 100 pages is about 27 years of nightly keys. The rest are concerns below.
- `vendor-review` (Claude and Codex seats; agy is off by configuration): 3 findings, none dropped, all labelled `cited`. Each became a failing test first, then a fix. (1) The lookup searched every resource Coolify holds, so it could adopt another tenant's: it's now scoped to the client's project and environment. (2) An empty list was trusted right after a timeout (Claude and Codex): it now counts only after `SETTLE`. (3) A page with no `IsTruncated` was read as the last: it now fails.

**Concerns**
- Item 8: an empty lookup counts as "nothing made" only 5 minutes after Coolify was asked. A POST still committing after that would still give a second resource. A record written before this change has no `asked_at` and counts as settled. Adoption trusts the name within the client's own project and environment.
- Item 1: the control assumes `bridge` reaches the server's probe port. If the host blocks bridge→host on that port too, no launch can start; it fails closed, with that reason logged. R6 must confirm this on the dev Coolify.
- Item 6: needs `Refusal` (in `landlord_replies`) and `landlord_place` in `identity_and_secrets` to gain a refusal such as `no_process_user`; then the landlord answers 403 with it. That Docker's exec gives 126/127 for a missing `id` is unproven until R6.
- Item 2: a landlord-named item with an unreadable expiry is logged every 30 s and never reaped. It holds a /28 until a person removes it.
- The Coolify environment endpoint (and its `applications`/`postgresqls` keys) and the `NOTHING_MADE` statuses are Coolify's documented API, not yet run against the dev Coolify.

**My calls**
- Control on Docker's own `bridge`: the simplest network outside the reserved range that needs no setting.
- Item 3: a step is flagged unknown, rather than judged by its status, so a write that changed nothing doesn't strand the launch.
- Item 5: a stopped launch is couldn't check (its files still stand). A launch whose container went is 410 (nothing can continue it).
- Item 6: 503 with a fixed reason, within today's contract, rather than editing `identity_and_secrets`.
- Item 7: three fixed failure phrases, first match wins. The memory change is left and listed.
- Item 8: a settled retry that finds nothing creates in the same ask, as a new ask does. `SETTLE` is 5 minutes, ten times the adapter's 30 s limit.

**Follow-ups:** the item 6 refusal in `identity_and_secrets`; streaming dumps once `Outbound` takes a stream; R6 checks of the bridge control, exec 126/127, and Coolify's lists.

## Rules followed
- 5: doesn't apply; nothing moves between stages.
- 6: doesn't apply; the landlord is outside the flow.
- 9, 10, 27, 34, 36, 37: don't apply; no Verify, Release, or model work.
- 11: log lines still name the client and resource.
- 18: every change acts only for the asking client's own launch, app, or created name.
- 21: a retried start, step, or create does no harm. Unfinished creates are finished on retry, and stopped launches are never rebuilt over their steps (`test_rule_21`).
- 23: pg_dump's stderr never reaches a log line or reason (`backups/test_rule_23`).
- 25: the reaper removes only what its label and name say is its own, and names each before removal (`test_rule_25`).
- 28: nothing in a launch's record is erased on a start. The landlord's journal isn't SDS's record.
- 30: R2's pages, Coolify's lists, the read's second pass, and Docker's stderr frames are each checked before use.
- 35: unchanged.

## Standards followed
- Code Brain 3: logs stay JSON lines on stdout.
- Code Brain 4: nothing is swallowed. Each new `except` re-raises, returns couldn't check, or logs.
- Code Brain 5: no stderr text, value, or credential is logged. Reasons are fixed text.
- BWS standards: no secret is added. Tests use made-up values.
