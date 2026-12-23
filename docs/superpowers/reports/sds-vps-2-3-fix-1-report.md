Outcome: done

# A refused reply is given once

## What I built

This branch holds the one-runner change (sds #312) and this fix on top of it. Both faults were confirmed first, by tests that failed on #312's head:

- **Ended work.** Work cancelled or closed before Make while a call was out, whose late reply was refused, got one more `Stopped` entry on every pass. It happened for a reply that breaks the call's contract and for one that holds a secret's shape.
- **The Warden's retry.** After a refused reply stopped ended work at Watch and report, the retry was given the same refused reply, and the work stopped again.

A station off the loop now keeps a reply only until the record has dealt with it. `KeepsReplies` has one more method, `dealt_with`. The conveyor calls it once the reply's entry is added, or once the stop that refuses the reply is added. After that the same call is a new ask. When adding the entry or the stop raises, `dealt_with` isn't called, so the reply is given again and the call isn't made twice.

## Tests

- `tests/orchestrator/refused_reply/test_rule_21.py`: one stop over five passes, for a cancel and a close, for each kind of refused reply; the retry asks again and the work finishes; a reply whose entry couldn't be added is given again; so is a refused reply whose stop couldn't be added.
- `tests/instance/run/test_off_the_loop.py`: a reply that was dealt with isn't given again, and dealing with one call leaves another call's reply kept.

## Checks

- Before the fix: the four ended-work tests and the retry test failed. The three tests of a failed add passed, since #312 already did that.
- `make check` here: `all checks: passed` (21,810 tests collected, 21,810 passed). Only this report changed after it, and the words and secrets checks were run again on it.
- `code-standards risk`: `normal`.
- `/code-review` (medium): no new bug. It raised the lost answer under concerns, and that this report's results weren't filled in yet.
- CI: its result is in the PR's description only.

## Concerns

- If the database keeps a stop but its answer is lost, the refused reply is still kept. It's then refused once more: on the next pass for ended work, or after the Warden's retry, which has to be sent a second time. It ends there. The review raised this, and I left it, since it's rare and has an end.
- A retry after a refused reply makes the call again, so a model's call can be paid for again. A refused reply's own cost was never counted from its reply, as before.

## My calls

- An added entry drops the kept reply too, not only a stop. The record answers that call from then on, and nothing stays in memory.
- The conveyor tells the station, since only it knows that the add succeeded.
- The new method is part of `KeepsReplies`, so any station that keeps replies has to have it.

## Rules followed

- 5, 6: the flow and its lines are unchanged. A late reply is still kept, or its refusal is.
- 9, 10, 27, 36: rollback, acceptance, fingerprints, and holds are unchanged.
- 11: each stop and reply names the same actor as before.
- 13, 22, 23: no secret is held, logged, or recorded. A refused reply's stop names only the shape's kind. Tested.
- 14, 15, 33: no setting, image, or start step changed.
- 18, 19, 26: no part gained access.
- 21: a retry is safe and can succeed, and a failed add asks nothing twice. Tested.
- 25: what a call may act on or delete is checked as before.
- 28: entries are only added, and a refused reply no longer adds stops without end. Tested.
- 30: every reply is still checked before it's used.
- 35: the stop is read as before. Under it, a reply already sent for is still kept and nothing is sent.

## Standards followed

- Code Brain 3: no logging changed.
- Code Brain 4: no exception is caught that wasn't before; a failed add still raises.
- Code Brain 5: nothing new is logged.
- Infra Brain 2, 591-593: no secret or token added. The test's sample is joined when it runs.
- `STANDARDS.md`: no new suppression comments.
