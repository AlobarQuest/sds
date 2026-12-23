Outcome: done

# Long work doesn't hold up other work, and the Warden's stop ends it

## What I built

The fault was still on `main`: a test held a model's send, and the runner's pass waited for it.

- **`off_the_loop.py`** now runs everything that waits on something outside the instance: the model station, each module's station, each reporter that reaches outside, and alert sends. Fixed numbers run at once: 2 model calls, 1 backup or migrations' run (as before), 4 module calls, 5 reports, 2 alert sends. A work never has two calls running.
- **Quick answers stay in the same pass.** A module call, a report, or an alert send holds the loop for at most 5 seconds (`GRACE`); a model call, a backup, or a migrations' run never does.
- **The Warden's stop** is read in the model loop before each send, write, and command, and before asking again about a running one. Anything but clear ends the attempt as `Ended.STOPPED`; the round isn't failed, and Make goes on to the next attempt once the stop is lifted.
- **A request to end the process** is honored between works. That last pass alerts only for works it stepped to an alert.
- **Work cancelled or closed during a call** waits for the reply and keeps it before going on.

## The calls I found

R is `read_timeout` (10 s in the example settings, 120 s at most). A GET is tried 3 times: 3R + 4 s, so 34 s or 364 s. A Bitwarden call can wait its turn, log in, and read: 3 limits, so 90 s by default, 360 s at most.

| Call | Longest time |
|---|---|
| Model attempt at Make | 60 sends of 600 s (10 h), plus its commands, within the launch's time limit |
| Model draft at Propose | 600 s, plus a Bitwarden read |
| Backup's ask; migrations' run's ask | 4,800 s; 4,200 s |
| Other landlord asks | R each |
| Rotation step | several Bitwarden calls, a landlord ask, and a health read |
| GitHub and toolchain calls | a token ask (R), then several requests of up to 3R + 4 s |
| Health and running-commit reads | 3R + 4 s |
| npm report | the above for each member, and two registry reads for each dependency |
| Restart lane | 3 health reads for each member |
| Rotation, client ages, and exposure lanes | Bitwarden reads; an alert send for each exposure |
| Alert send | a Bitwarden read, plus R |

Still on the loop: reads and writes of the record, each statement bounded by the record's own limits, and the two parts that touch only the record (house rule 5's lane, and the read of how an attempt ended).

## Checks

- **`make check` in the PR's CI: `all checks: passed`**, on this code (20,883 tests collected, 20,883 passed).
- **The same command here: couldn't check.** Pytest passed its 1,500-second limit while other full checks shared the machine; the other 11 checks passed. Run in parts, every test passed here but two, which passed in CI: a timing ratio, which then passed 3 times out of 3 alone, and the clean tree's proof, where Pyright couldn't finish.
- New tests: `tests/instance/run/long_work/`, `test_off_the_loop.py`, and one for the restart lane. They use events, not sleeps.
- `code-standards risk`: `normal`. `/code-review` (medium) gave 5 findings, all fixed: a dropped alert, a lost reply on ended work, a work that could always be last in line, a raise not alerted under the stop, and kept results nobody would collect.

## Concerns

- **A process that ends in the middle of a send uses up the work's budget.** An unanswered send counts the most it was allowed, which is all the cost left (rule 37, as before). Nothing is sent twice, but the work then stops for the Warden. If it ends during a write or a command, Make goes on to the next attempt.
- **Closing or cancelling work doesn't end its attempt.** The attempt runs on until it ends, as before; only the Warden's stop ends it early.
- **A slow alert** is logged as not known to be sent, even if it arrives later. One still waiting when the process ends is lost.

## My calls

- One work, one call at a time, across every lane: the simplest reading of "never runs twice at once".
- Each pass starts at the next work, so none is always last to ask for a free slot.
- The restart lane reads the record after the app's health, since a deploy can now begin while it runs.
- The web application sends its alerts directly, since it never ran on the loop.
- No new setting; the numbers and the grace are constants.

## Rules followed

- 5: the flow's order is unchanged.
- 6: a reply that lands under the stop, or after a cancel or close, is kept. Tested.
- 11: a stopped attempt's reply is the model's, as any attempt's is.
- 13, 23: no secret goes anywhere new; errors off the loop are logged by type.
- 14, 15, 33: no setting, image, or start step changed.
- 19, 26: no part gained access; only the secret store station holds the landlord caller.
- 21: other works, lanes, and alarms run during an attempt; a restart is clean. Tested.
- 22, 30, 34: how a model's reply is read and checked is unchanged.
- 28: every row is still added through the record's one path.
- 35: the stop is read before each send, write, and command; unreadable is a stop. Tested.
- 37: a stopped attempt and each send count once; the cost limit is unchanged. Tested.

## Standards followed

- Code Brain 3: structlog JSON lines to stdout.
- Code Brain 4: every caught exception is logged or raised, with a comment saying which.
- Code Brain 5: logs name an error's type, never its text.
- Infra Brain 2, 591-593: no secret or token added.
- `STANDARDS.md`: no new suppression comments.
