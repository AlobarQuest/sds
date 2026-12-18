Outcome: done

# p2-o3: the onboarding command

## What changed
- **`sds-onboard`** (`src/sds/instance/onboard_member.py`, in `instance/` beside `sds-migrate-record`, because it is an instance entry point). It builds the instance's parts: the record, `CreateCaller`, and readers on a GitHub token from the landlord. The steps are in **`members_and_directives/onboard.py`**. Each run reads the record and does the next step, and running it again is safe (rule 21). Already onboarded: adds nothing. No proposal for this file: ask for Change Manager, run readiness, propose, stop. Unanswered: stop. Refused: stop. Approved: create each database, then the app, then write `Onboarded`. A proposal is "for this file" when its footprint matches and its "onboarding creates it" items are exactly what the file creates.
- **Footprint file**: a required `[creates]` table (`creates_from`). It holds the two networks and Change Manager's port and limits, plus, optionally, the app (branch, port, limits) and the databases to create. Change Manager's name comes from the `change_manager_container` setting (one home).
- **`Onboarded`** gains `features` (the features on) and `HowOnboarded.BY_THE_COMMAND`. Rows written by hand still read, with no features on. Those rows have no `features` key, so older readers can still read them.
- **Readiness (step 5)**: an app or database the footprint names but onboarding doesn't create is now a missing item, "…, which exists: taking it over is the Warden's decision (D-174)". Its answer is couldn't check. The landlord-list reader is removed, per HQ's call (no list ask).
- **Removed**: `onboard_by_hand.py` and its tests. The runbook's S12 onboarding step moved to a new **S13b**, which uses `sds-onboard` after Change Manager exists. `dev-test-member.md` gives the file with `[creates]`. The end-to-end test still onboards through the approval chain; only its wording changed.

## How to run it
In the instance's container: `/app/.venv/bin/sds-onboard --settings /etc/sds/settings.toml --footprint <file> --by "<the Warden's name>"`. The first run exits 4 and logs `approve_at`, the address of the member's onboarding page in Change Manager. After the client approves, run it again: it exits 0 with "onboarding's entry is on the record". Exit 2 means refused (the file, the settings, the landlord, the record, or the client) and exit 3 means couldn't check. Each exit logs one JSON line, with `reason` in fixed words.

## Checks
- Local `make check` with a throwaway PostgreSQL: **tests passed, 20297 collected, 20297 passed** (the end-to-end test included). lint, format, areas, words, secrets, secret files, pins, image pins, exception text and secret names all passed. `types` was couldn't check: pyright exited 247 with no output, which looks like it ran out of memory beside the tests on this host. Run alone on the final tree, pyright gives 0 errors. After the review fixes, I re-ran members_and_directives, instance/onboard, record and end_to_end: 1930 passed. CI runs the full suite.
- New and changed tests: 73 collected in `tests/members_and_directives/onboarding` and `tests/instance/onboard`, plus the readiness and `test_member_parts` updates.
- `code-standards risk`: normal. `/code-review` (medium) gave 1 important finding and 4 nits. I fixed the important one: a landlord ask or reader that raised escaped as a traceback; it is now couldn't check, named by the error's type. I also fixed the missing-`[creates]` message, the proposal-conflict reason, and two docstrings.

## Concerns
- **Deploy can never be on at onboarding.** A created app has nothing at its addresses yet. An existing app is couldn't check (step 5). Backups is on only when onboarding creates every database. Nothing reads `features` yet. In the dev run, the test member's app exists (S9), so its Deploy is off, and S15 still deploys it.
- **The Warden's stop (rule 35) isn't checked by the command.** The Warden runs it by hand, and the runbook runs it before S14 lifts the stop. The handoff doesn't say whether the stop should gate onboarding's creates.
- Proposing A, then B, then A again can't make A the latest proposal (O1's concern). The command refuses with "proposed before … change the file".
- The creates use the `read_timeout` setting. A slow Coolify create gives couldn't check, and a re-run is safe (B7 answers a repeat with the same resource).

## Calls
- `[creates]` lives in the footprint file, not in settings. The networks, ports and limits are given there.
- Change Manager is asked for only when proposing, since a proposal on the record means it already exists. "Approved" is read from the same entries `onboarding_approval` uses (`latest_proposed`/`answer_to`).
- Creates run databases first, then the app.
- Exit codes follow `sds-migrate-record` (2 refused, 3 couldn't check), plus 4 for "the client's answer is awaited".
- No GitHub token means couldn't check, and nothing is proposed. A proposal with every feature couldn't check would be no use to the client.
- `HowOnboarded.BY_HAND` stays, so rows already on a record still read.

## For HQ
- Decide whether the Warden's stop should gate `sds-onboard`.
- Decide whether, and when, Deploy can be on for a created app: a re-check after the first deploy, or the Warden's takeover decision.

## Rules followed
- 1, 2, 7: nothing is created for the member, and nothing is recorded as onboarded, without the client's approval (`test_rule_31`).
- 31: the approval is tied to the latest proposal's fingerprint. An approval of an earlier proposal onboards nothing (`test_rule_31`).
- 5, 6: onboarding sits beside the flow. No stage changed.
- 8: no house rule touched.
- 11: the proposal and `Onboarded` name the Warden from `--by` and say "by the onboarding command" (`test_rule_11`).
- 12, 18, 26: the creates go through the landlord, for this client alone. The instance holds no hosting credential.
- 14, 15, 33: one code path for every instance. The command is a console script in the pinned image, with no new dependency.
- 19: not touched.
- 21: every step is safe to re-run, and nothing is added or created twice (`test_rule_21`). The command never waits in a loop.
- 23, 24: no secret goes on the command line or into a log. The GitHub token stays in the reader. Errors are named by type.
- 25: it asks only for what the file and settings name (`test_rule_25`).
- 28: it only adds entries.
- 30: the file is checked whole before anything is asked (`test_rule_30`). Landlord replies are checked by `CreateCaller`.
- 35: not checked by the command. See Concerns.
- Build qualities: couldn't check never passes (2). The steps and the entry point are separate (3). The by-hand path is removed (6). The runbook matches the code (7).

## Standards followed
- Code Brain 3: structlog JSON on stdout, one line for each run.
- Code Brain 4: every `except` has a "Not swallowed" note and gives a named outcome.
- Code Brain 5: no token, header, body or row is logged. Reasons are fixed words.
- Infra Brain 2, 591–593 and BWS: no secret touched. The secrets check passed.
- Low-RAM host: I ran the full suite once locally (pyright crashed beside it) and left CI as the authority.
