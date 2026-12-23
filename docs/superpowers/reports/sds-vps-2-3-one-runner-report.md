Outcome: done

# One runner for each record, and entries that have the right time

## What I built

Both faults were on `main`. A failing test showed every entry of a pass with one time. That nothing stopped a second runner was read from the code, which had no lock: a quick two-runner probe before the build passed, so it didn't show a double call. With the new lock's refusal taken out, the new two-runner test fails.

- **One runner** (`record/runner_lock.py`, `instance/one_runner.py`). A runner takes a PostgreSQL session advisory lock on its own connection before its first pass, and holds it for its life. The two-number key can't meet the record's own locks. A second runner waits.
- **Losing the lock** (`instance/acting.py`). The lock is asked for before every request, Bitwarden call, model send, and entry, off the loop too. Once lost, each is refused and the process exits non-zero, so the hosting starts it again.
- **The web application** has its own parts with no such check, so it's ready while another container holds the lock.
- **Being asked to end.** The web server stops at once. Work under way and queued alerts finish, done replies are kept, then the lock goes. A model's attempt ends before its next send, with every send settled.
- **Times.** The runner's record gives each entry the time it's added. Steps, reporters, and the alarm each read the clock afresh, so limits count from the right entries.
- **The record's password** is never waited for on the loop past 5 seconds: the connection opens off the loop, and a later pass uses it.
- **Alerts.** Confirmed: an expiry's alert could be lost, since the next step ended the work. That step now waits until alert-hub has the alert, and the next runner raises it if this one couldn't.

## Checks

- `make check` here: `all checks: passed` (21,759 tests collected, 21,759 passed). An earlier full run failed on type errors in the new tests, since fixed.
- CI: its result is in the PR's description only.
- With the time, the wait for work under way, the kept replies, or the lock's refusal taken out, a new test fails each time.
- `code-standards risk`: `normal`. `/code-review` (medium): 6 findings, all fixed, among them a reply lost when its entry couldn't be added. It's now kept and given again.

## Concerns

- **A brief loss of the database now restarts the container,** the web application included. Before, passes raised alerts until it came back. While the record can't be reached, the waiting runner raises an alert after each time between passes.
- **How long an ending runner gets is the hosting's to say.** If it's killed in the middle of a send, that send counts its most (rule 37, as before).
- **A lock lost in the moment between the check and the act** can't be seen. The record's own checks and safe retries cover that.
- **An expired work stays at Decide while alert-hub is down.** Nothing changes for the client, and it's raised as past its limit.

## My calls

- A runner that loses the lock ends, and doesn't take it again: what it holds in memory may be behind.
- `wiring.py` (not mine) has three added lines: `Wired` holds the `Background`, so an ending runner can wait for it.
- Only the expiry needed the hold. Every other alert is raised again from the record, or by the next run, while it's still true. One about a passing error that's gone isn't.
- A wait for the lock is raised after 2 hours, longer than any one call may take.
- The server ends a silent client's session after about a minute, so a dead machine's lock isn't kept.
- The Warden's and the client's entries keep the time their request arrived.

## Rules followed

- 1, 2, 7, 8, 31: who approves, and how it's recorded, is unchanged.
- 5, 10: an acceptance is before its release in time as well as order. Tested.
- 6: replies done by the end of a runner are kept. Tested.
- 9, 27, 30, 36: rollback, fingerprints, checks on what arrives, and holds are unchanged.
- 11: every entry names the same actor as before.
- 14, 15, 33: no setting, image, or start step changed.
- 18, 19, 26: no part gained access; the runner's parts lose it with the lock.
- 21: one runner, safe retries, limits, and no silent wait. Tested.
- 23, 24: the password goes into one connection's parameters alone; no secret is logged.
- 28: entries are only added, and no old time is corrected.
- 35: the stop is read as before; losing the lock only ever stops more.

## Standards followed

- Code Brain 3: structlog JSON lines to stdout.
- Code Brain 4: every caught exception is logged or raised, with a comment saying which.
- Code Brain 5: logs name an error's type, never its text.
- Infra Brain 2, 591-593: no secret or token added.
- `STANDARDS.md`: no new suppression comments.
