Outcome: done

# Long work doesn't hold up other work, up to date with main

This replaces #296: its work, merged with `main`, where #299 now sends a launch's start off the loop, and #302 has a rollback's default branch follow the app.

## What I built

- **The merge.** `Background` in `off_the_loop.py` runs everything that waits on something outside the instance: the model station, each module's station, each reporter that reaches outside, and alert sends. #299's change to `BackupsOffTheLoop` went with that class. Its start time limit and expiry changes stand as they are on `main`.
- **A lane for launch starts** (`STARTS`): one at a time, and a call never waits for it. A start can take 2,400 seconds, so in the lane other module calls share, four would hold up health reads and rollbacks.
- **Numbers at once:** 2 model calls, 1 backup or migrations' run, 1 start, 4 other module calls, 5 reports, 2 alert sends. A work never has two calls running. Other module calls, reports, and alert sends hold the loop for at most 5 seconds (`GRACE`); the rest never do.
- **The Warden's stop** is read in the model loop before each send, write, and command. Anything but clear ends the attempt as `Ended.STOPPED`, which isn't a failed round.
- **A request to end the process** is honored between works.
- **Work cancelled or closed during a call** waits for the reply and keeps it before going on. Closed work can have an earlier call that isn't asked again and a later one under way, such as a branch's delete, so each call with no reply is looked at. `conveyor.py`'s docstring keeps both changes' text.

## The calls, each with its longest time

R is `read_timeout` (120 s at most). A GET is tried 3 times: 3R + 4 s, 364 s at most. A Bitwarden call is 360 s at most.

| Call | Longest time |
|---|---|
| Model attempt at Make | 60 sends of 600 s (10 h), plus its commands, within the launch's time limit |
| Model draft at Propose | 600 s, plus a Bitwarden read |
| Migrations' run's ask; backup's ask; launch's start | 5,400 s; 4,800 s; 2,400 s |
| Other landlord asks | R each |
| Rotation step | several Bitwarden calls, a landlord ask, and a health read |
| GitHub and toolchain calls | a token ask (R), then several requests of up to 3R + 4 s |
| Health and running-commit reads | 3R + 4 s |
| npm report | the above for each member, and two registry reads for each dependency |
| Restart lane | 3 health reads for each member |
| Rotation, client ages, and exposure lanes | Bitwarden reads; an alert send for each exposure |
| Alert send | a Bitwarden read, plus R |

## Checks

- **`make check` here: `all checks: passed`**, on this code merged with `main` through #303 (21,609 tests collected, 21,609 passed).
- **CI:** its result is in the PR's description only.
- The new start tests fail with the lane taken out, and the new test of a later call under way (`close_waiting/`) fails when only the first call is looked at.
- `code-standards risk`: `normal`. `/code-review` (low), run again after #302 was merged in: no findings.

## Concerns

- **A start's expiry is judged from the pass's start time.** A reply is recorded at the time its pass began, and the expiry check allows 60 seconds. If a pass had already run longer than that when a launch was made and its reply kept, a good launch would read as couldn't check. `main` records replies the same way; I left it.
- **A process that ends in the middle of a send uses up the work's budget:** an unanswered send counts the most it was allowed (rule 37, as before). Nothing is sent twice, but the work stops for the Warden.
- **Closing or cancelling work doesn't end its attempt,** as before; only the Warden's stop does.
- **A slow alert** is logged as not known to be sent, even if it arrives later. One still waiting when the process ends is lost.
- **A timing test can fail on a busy machine** whatever a change does: `tests/checks/test_secret_files_check.py::test_a_lines_readers_take_time_that_grows_with_its_length`. It failed once in an earlier full run here, and in 2 of 5 runs alone. This piece touches neither it nor the code it times.
- **Two full runs here were stopped from outside** before their tests ended; at least once, other workers' checks stopped at the same moment. I don't know what stopped them.
- **CI's tests run close to their 1,500-second limit** (`pytest_check.py`). Recent `make check` steps took about 1,000 to 1,520 seconds in all, on `main` and on branches, so a slow runner gives couldn't check. This piece's first run did. Its own tests add only seconds.

## My calls

- `_held_by_a_station` became `_held_by_stations`, which gives every call with no reply, not only the first and the one `_still_asked` picks: one rule covers both.
- #296's own report stays as that piece's history; this one has the current figures.
- One work, one call at a time, across every lane. Each pass starts at the next work, so none is always last.
- No new setting; the numbers and the grace are constants.

## Rules followed

- 5: the flow's order is unchanged.
- 6: a reply that lands under the stop, or after a cancel or close, is kept. Tested.
- 11: a stopped attempt's reply is the model's, as any attempt's is.
- 13, 23: no secret goes anywhere new; errors off the loop are logged by type.
- 14, 15, 33: no setting, image, or start step changed.
- 19, 26: no part gained access; only the secret store station holds the landlord caller.
- 21: other works, lanes, and alarms run during an attempt or a start; a restart is clean. Tested.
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
