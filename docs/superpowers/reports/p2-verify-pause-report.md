Outcome: done

# p2-verify-pause: Verify's pause between tries of the member-checks read

## What I built
- **One `PausedReads`**, moved to `src/sds/orchestrator/paused_reads.py`, with a `pausing` filter (default: every call). `watch_and_report/read_pause.py` keeps only its setting and its check.
- **Verify's pause** (`src/sds/verify/member_checks_pause.py`): `member_checks_read_pause`, with no default, 0 reading at once, and a ceiling of 900 s. `check_the_member_checks_pause_fits` refuses unless `TRIES` pauses are below `verify_time_limit`, naming both. The wiring wraps the GitHub station in `PausedReads`, pausing only the member-checks read's tries at Verify (`is_a_member_checks_read`).
- **The reason in the alert:** a member-checks reply of couldn't check now carries its reason when it's one of the read's fixed reasons (`TOLD`, for example "a required check hasn't completed at the commit"). Verify's `CouldntCheckError` is a new `SaysWhyError` (`orchestrator/says_why.py`) whose typed `why` names each read check that couldn't check, with its reason. The runner's "step raised" alert and log line add those reasons after the error's type.
- The setting is in `THE_INSTANCES_SETTINGS` (now 62), in the dev example (`30`), and on the operations page. `wardens_view` was already on that page.

## Checks run
- lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, secret names: all passed.
- Tests against a scratch PostgreSQL: instance, end_to_end, verify, and orchestrator/verify: 2516 passed. orchestrator, modules/github, watch_and_report, landlord/dev_kit, and release: 6375 passed. checks: 1042 passed. An earlier run with no database had 1 failure among 484 database errors. Its output was cut off, so I can't name the failure, and it didn't come back once the database was there. CI's full `make check` passed on the PR (#274).
- `code-standards risk`: normal. `/code-review` (medium) gave five findings. I fixed one (a loop guard in `why_raised`). The rest are below.

## Concerns
- **Deploy order:** the instance refuses to start without `member_checks_read_pause`. The dev `/etc/sds/settings.toml` needs it (`30`) in the same deploy, or S15 won't restart.
- **"The record" in point 4:** when a stage raises, the conveyor writes no entry. So the reason goes to the alert and the JSON log. The member-checks replies in the record now hold the fixed reason for each try.
- **Outside the owned list:** `modules/github/member_checks_call.py` (the reason in the reply), `instance/runner.py` (the alert text), and the new `orchestrator/says_why.py`. Point 4 needs them.
- **Review findings left open:** `why` relies on each read's reason being fixed words. I checked every source by hand, but no machine check enforces it. `PausedReads` keeps the first-asked time of a call that's never asked again; this predates the change. The pause applies to try 1 too ("before each try"), so every Verify waits one pause before its first read.
- Replies written before this change, with no reason, still read as `COULDNT_READ`.

## My calls
- I pause by Verify's own try names (`try_name(MEMBER_CHECKS, n)`), not by parsing the ask, which would need a swallowed `ValueError`.
- `why` takes only the read checks' reasons (all fixed words). The statement and kind checks are left out, since their reasons could name what a check found.
- The setting sits under `src/sds/verify/`, next to its stage. The `PausedReads` rule 21 test moved with its class to `tests/orchestrator/paused_reads/`.

## Rules followed
- 5, 6: nothing flows back, and Verify's lines are unchanged. A read that never settles still raises.
- 9, 10, 27: the member's checks must still pass on the candidate's exact commit. The pause doesn't change the answer.
- 11, 16: only the GitHub module's own reply is read. A person's stand-in is still couldn't check.
- 14, 15: one setting every instance has, set in the kit's example file and on the operations page.
- 19, 25, 26, 33: no new access, no act, and no dependency. The pause wraps the existing station.
- 20: no default. A missing setting refuses at start, naming it (`instance/start/member_checks_pause/test_rule_20.py`).
- 21: tries are spaced by the pause and fit below `verify_time_limit`, and the alert says why (`orchestrator/verify/test_the_member_checks_pause.py`, `instance/run/test_rule_21.py`, `orchestrator/paused_reads/test_rule_21.py`).
- 23: alerts and logs carry only SDS's fixed reasons, never an error's text. A test shows a marker in the error text doesn't appear.
- 28: each try's call and reply is added. Nothing is edited.
- 30: `read_reply` refuses a reason outside `TOLD`, or one that isn't text.
- 32: the ceiling is 900 s. A value over it refuses, naming the setting.
- 34: the pause is a setting. Make can't change it or what Verify checks.
- 35: the Warden's stop is read before any station is asked. That's unchanged.

## Standards followed
- Code Brain 3: `why` is a field on the same structlog JSON line on stdout.
- Code Brain 4: no new swallow. The runner's existing catch still logs and alerts.
- Code Brain 5: only the error's type and fixed reasons are logged, never error text or a secret.
- BWS secret handling: no secret touched.
- Low-RAM host: I ran the touched areas in parts, and left the full suite to CI.
