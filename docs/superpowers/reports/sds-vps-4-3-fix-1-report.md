Outcome: done

# Each feature runs only while it's on: fix round 1

Replaces #344 and holds all its commits, with `main` taken in.

## Built
- **Main taken in.** In every conflict, main's restart lane and alerts stand: one resolved alert each time an app comes back, and one alert book in order. #344's features are added around them.
- **A down app is told while the Warden's stop is set.** The restart lane is now one that only alerts under the stop. It reads health and gives its `AppDown` and `AppBack`. It asks the stop itself, last and right before each restart: with anything but clear, the alert says SDS doesn't restart the app while the stop is set, missing, or can't be read. Nothing is added to the record. The first run after the stop is cleared restarts an app that's still down, on the same alert.
- **A created app that's deployed and now down** is told apart from one never deployed by the record of work (`deployed_before`). Onboarding then answers couldn't check for Deploy and proposes nothing until the app is up. Only an app with no recorded deploy is "not deployed yet".
- **The two release pages name each other.** `release-of-sds.md` says the release's entry is added before its first step. `server-run.md` and `onboarding.md` say what changed.

## Checks
- `make check`, whole, before this report was added: `all checks: passed`; 23,527 tests collected, 23,527 passed. With the report in place, every check but the tests was run again, and passed.
- The new tests were run before the code they guard, and failed.
- `/code-review` and, since `code-standards risk` says high-risk (a test file's name from #344), `vendor-review`: Claude and Codex finished, agy is off by configuration. None of their findings is about this round's change; they're under Concerns.

## Concerns
All of these are #344's behavior, which I left as reviewed. The first two were reproduced by a test outside the repository; the rest weren't.
- **For HQ to decide:** the restart lane doesn't ask whether an app was ever deployed, so one that onboarding created can be told as down, and restarted, before its first deploy. #344's report named this too.
- **For HQ to decide:** `deployed_before` counts a deploy once Release is done with it. One that was asked and whose running commit was never confirmed doesn't count, so onboarding and the health read before the merge still take that app as not deployed yet.
- An app the landlord created earlier, or didn't create, keeps its push-deploy setting, so a merge with Deploy off may still deploy it.
- With Update off, a known vulnerability isn't reported, beside house rule 7.
- A rollback goes to the commit before the merge, which may not have been deployed if Deploy was off for a while.
- Whether a created app was deployed is read from every work, on each read of its Release part.
- A health reply that isn't of the module's shape, on the last try before a first deploy, is taken as couldn't check.
- A work that can't be tied to a member counts as a deploy of every app, and the reason doesn't name it.

## My calls
- `only_alerts` keeps its name, and now covers a lane that asks the stop itself before it acts: the smallest form, with no second switch in the runner.
- Under the stop the lane also tells of couldn't check and of restarts past their limit, since telling is all they are.
- A deployed app that reports no running commit is couldn't check whatever its health address answers, so an outage never asks the client to turn Deploy off.
- #344's guess that an app had answered before (`_answered_before`) is removed: the record answers it now.
- A record of deploys that can't be read stops onboarding as couldn't check.
- The release's entry is added before step 1 of the release page, since a server gets only an approved release.

## Rules followed
- 4: a restart still enters only at Intake's door.
- 5, 6: no stage, line, or order of the flow changes.
- 21: an app down under the stop is told at once, and its restart follows once the stop is cleared.
- 25: nothing here deletes, and a restart names its one app.
- 30: health and running-commit replies are checked by their modules as before.
- 9, 10, 27, 36: rollback, both acceptances, the fingerprint match, and the hold are unchanged.
- 11, 28: no new kind of entry or field; under the stop the lane adds nothing.
- 18, 19, 26: no new access: onboarding reads the instance's own record.
- 23, 24: no secret is read, moved, or logged.
- 14, 15, 33: no client's own code, no new install step, no new dependency.
- 35: with the stop set or unreadable, nothing is restarted or started, also when it's set while the lane looks (`restart/test_rule_35.py`, `down_apps/test_rule_35.py`).
- `creates`, `unread`, and `replaces` stay unwritten, and `last_release.toml` isn't edited.

## Standards followed
- Code Brain 3: no new log line; what exists stays JSON on stdout.
- Code Brain 4: no exception is newly caught.
- Code Brain 5: the new messages hold fixed words only.
- Infra Brain 591, 592, 593: no BWS token in a file, in history, or inline.
- `STANDARDS.md` and this repository's `CLAUDE.md`: followed, with no new suppression.

Outcome: done
