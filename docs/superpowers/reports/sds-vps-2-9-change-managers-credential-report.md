Outcome: done

The instance puts Change Manager's credential back by itself when its container is replaced (part 1 of 2).

## What I built

- **A lane** asks Change Manager's own check every `credential_check_every` seconds (60-3600, default 300). Failed, and only failed, places the store's value again through the landlord's place ask, then goes by a fresh check.
- **A file that isn't there is failed,** with nothing sent. One that can't be read, or an instance that doesn't answer, stays couldn't check and places nothing. In a rotation, a missing file after the new value is placed is now failed; a test holds that.
- **It never works against a rotation.** Nothing is placed from the switch's recorded ask until that rotation ends, or while the record can't be read. The put-back and the switch share one turn, so they never place at once.
- **Alerts:** one for each way it failed, open until the check passes. A check that hasn't passed for `credential_check_time_limit` seconds (60-3600, default 900) is raised too.
- **The Warden's stop** is asked right before the place. The heartbeat covers the lane, which runs off the runner's loop.
- **Docs:** `server-run.md` and the instance's operations pages say this, and that a new Change Manager still needs the kit's run for its settings file.

## Checks

- `make check` on the final code: `all checks: passed`, with 22,645 tests. An earlier full run failed on three end-to-end tests that didn't expect the lane's ask. They now join the real Change Manager at its host, and its check passes there.
- The missing-file test failed on `main` and passes now. I broke 13 guards on purpose in copies: the tests caught 12, and caught the last once I strengthened the rotation test.
- `code-standards risk`: high-risk. `/code-review`: 6 findings, 4 fixed and 2 kept, listed below.
- Vendor review, three rounds, Claude and Codex (agy off by configuration): Codex gave 6 findings. 5 are fixed, 4 of them with tests and 1 in the runbook; 1 is a call below (the 3-minute wait). The last fix, a log line for a place that raises, came after round 3, so only its test and the checks cover it.
- Proved with fakes and local processes only, never against a real server.

## Concerns

- No record entry says a credential was placed again: that needs a new kind of entry, so each place is in the JSON log only.
- A cleared alert closes in the instance's book. As for every alert today, alert-hub is sent no "resolved".
- `deploy/server/server.example.toml` wasn't mine to change, so it doesn't list the two new optional settings.
- A rotation that stopped after its switch holds put-backs until a person closes it. The time limit's alert and the runbook say so.
- How long a check hasn't passed is kept in memory, so a restart counts again.

## My calls

- A process's first switch, and one after a place with no answer, waits 3 minutes: that place may still land, and the landlord can take up to 140 seconds over one. The first wait counts from the switch's ask, not the process's start, since a new process is wired while the old one may still place. So a process's first rotation is always 3 minutes slower.
- The turn is a lock in the process, not a record entry: one instance runs one runner.
- Time under the Warden's stop counts toward the limit once checks resume: simpler, and errs toward telling.
- Both settings stop at 3600 seconds, so neither can turn the lane off.
- The report lane's slots went from 5 to 6, so a reporter that hangs holds back no other.

## Rules followed

- 5, 6: the same value put back changes nothing, so it's no work through the flow. No stage changes.
- 21: a check past its limit is raised, and placing again is safe.
- 25: the lane places one named file and deletes nothing.
- 30: the landlord's and Change Manager's replies go through the existing checked callers.
- 9, 10, 27, 34, 36: don't apply. No candidate, acceptance, Make command, or rollback is touched.
- 16: a fresh check decides, not the landlord's word; a rotation still checks both values.
- 11: each place's log line names the instance as who acted.
- 28: nothing is added to, edited in, or removed from the record.
- 12, 18: it reads its own client's store, and asks the landlord for its own client's container.
- 19: the instance asks Change Manager; no member's app gains a way in.
- 23: the value goes from the store to the place ask alone; a test looks for it in the logs.
- 26: the lane gets the landlord's place ask, not the landlord caller.
- 14, 15, 33: the same code for every instance, no new step to create one, and no new dependency.
- 20, 32: both settings are checked at the start, have ranges, and can't turn the lane off.
- 35: the stop is asked right before the place, and a held run isn't a heartbeat failure.
- Build qualities 1-8: one shared turn and one shared check, three answers compared with `is`, a test for each behavior, and documents that match.

## Standards followed

- Code Brain 3: JSON log lines through the logging sds already uses.
- Code Brain 4: the one caught error is justified inline, logged by type, and counts as a rotation under way.
- Code Brain 5: no value, fingerprint, or error text is logged.
- Infra Brain 212: Change Manager's host is asked over HTTPS, as before.
- Infra Brain 591-593: no secret in a tracked file, in history, or in configuration.
- `STANDARDS.md` and `CLAUDE.md`: followed, with no new suppression comment and no disagreement with a rule found.
