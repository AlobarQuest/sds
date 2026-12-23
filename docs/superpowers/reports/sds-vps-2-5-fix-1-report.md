Outcome: done

# The Warden's stop holds a lane that writes, and a late refusal is still answered

This holds every commit of #317 and replaces it. #317's own report is `sds-vps-2-5-alerts-report.md`, corrected here.

## What I built

- **The exposed credentials' lane is held under a stop**, set or unreadable, its alert included. It adds an entry each time it tells, so it acts. Once the stop is lifted, it tells as before.
- **No other lane passes a stop but the client's secrets' ages lane.** I read it: it reads when each secret last changed, gives reports, and adds nothing to the record. It's the only lane still marked `only_alerts`.
- **A refusal that comes after the grace is kept** for the next pass, as a late "sent" already was (`SenderOffTheLoop`). The alert in fixed words then goes, and the refused one isn't sent again.
- **The book remembers that the alert was refused** (`AlertBook`). Keeping the late refusal wasn't enough by itself: a condition still open is raised again in each pass, and the book put the refused alert back in place of the fixed one before its answer was known. Now the fixed one stands on the key until alert-hub takes it.

## Faults confirmed first

Seven new test cases failed before the code changed: the lane told under a set stop and under a missing stop file, a lane marked `only_alerts` added an entry, and the late refusal was lost, both in the sender alone and with the book (raised once, raised in every pass, and raised twice in a pass).

## Checks

- `make check`, run whole once, before the last merge of `main`: failed, 22,115 of 22,116 tests passed, every other check passed. The one failure was mine: a test that compares the tree with a copy of it met this report, added during the run.
- After each later merge of `main`, I ran the suite in two halves side by side, not the whole command. After the first, 22,173 and 75 passed. After the second, 22,414 passed, and 74 of 75: the test that runs `make check` on a clean copy failed, by the race below. It passed when run again by itself.
- `code-standards risk`: normal. `/code-review` (low) of this change: no findings.
- CI: its result is in the PR's description only.

## Concerns

- #317's other concerns still stand, and are in its report.
- A lane's run already under way when the stop is set finishes, as on `main`, so an exposure's telling can be added just after. No new run starts.
- While a stop holds, the Warden and the client aren't told of a new exposure. That follows from holding the lane.
- **A test on `main` fails now and then:** `test_one_holds_it_at_a_time_and_the_next_takes_it_once_its_let_go` in `tests/record/test_runner_lock.py`. PostgreSQL frees the runner's lock just after the connection closes, so the next take can come too early: 13 of 1,153 tries here, by at most 1.4 ms. A real runner tries again. It isn't this piece's code, so I left it.

## My calls

- `only_alerts` stays a mark on the lane, held by a test that wires the real lanes with an exposure and old secrets due. A lane added later needs its own due condition in that test.
- While the fixed words wait to be taken, any alert raised on that key is answered by them, even one worded differently. Why: one alert for each key at a time, and the log says why the first was refused.
- Merging `main` met one conflict, in `src/sds/intake/npm_updates.py`, which isn't mine: I kept #317's control flow and `main`'s new name for the locked version.
- One test's name said "refused" but its sender couldn't be reached. I renamed it, and added one for a real refusal.

## Rules followed

- 4, 5, 6, 9, 36: no way in, stage, line, rollback, or hold changes.
- 11, 28: a telling still names the instance; no entry is changed or removed, and none is added under a stop.
- 14, 15, 20, 32, 33: no setting, start, or pin changes beyond #317's one setting, `alert_again_after`.
- 19, 23, 26: no new access; no secret is in an alert, a log line, or the record.
- 21: the alert in fixed words arrives, and a late answer is never asked for twice.
- 24: an exposure is told as soon as no stop holds the lane.
- 25: only alerts are sent, to alert-hub's one path.
- 30: alert-hub's reply is still checked by its module before its answer is used.
- 35: a lane that writes is held by any stop; a stop that can't be read holds it too.

## Standards followed

- Code Brain 3: JSON lines on stdout through structlog, unchanged.
- Code Brain 4: no new caught exception; a refusal is logged with its reason.
- Code Brain 5: no secret, token, or body is logged.
- Infra Brain 3, 6: no image or migration changes.
- Infra Brain 2, 591-593: no secret in a tracked file; tests use made-up values.
- STANDARDS.md and CLAUDE.md: no suppression comment, and no disagreement with a rule found.
