Outcome: done

# Repeated reads have a limit

## What I built

- **The fault was still on `main`.** The runner's own test expected the npm reads on every pass, and with `main`'s wiring 7 of the 11 new waiting-read tests fail.
- **The npm reporter has a schedule**, `npm_read_every` (default 6 hours, from 60 seconds to a day). Before each read of a member, it adds one fact with no kind to the member's record: the dependencies are read now. That entry says when the member was last read, so a restart doesn't read early.
- **A read that waits past Watch and report's time limit slows down**, to `slower_read_every` (default 15 minutes, same range). `watch_and_report/slower_reads.py` is the rule's one home, in front of the running-commit station. The same answer again is logged and given as no reply yet, so nothing is recorded. Any other answer is recorded and acted on as before.
- **After a restart**, the slower reads go on at whole intervals from the last recorded reply. If the instance was down when one was due, it waits for the next.
- **A setting can have a default** (`WholeNumber.default`), so an instance starts without either new one. A bad value still refuses the start.
- **Leftovers, tests only.** The fake GitHub refuses a commit with no recorded check on a branch that requires one, and the tests that need a passed check say so (three files). The landlord's schedule test now fails if the proxy pass is dropped; I checked by dropping it. No landlord code changed.

## Checks

- **`make check`:** `all checks: passed`, exit 0 (21,769 tests collected, 21,769 passed). It was the second run on this code. The first failed one test, `tests/checks/test_secret_files_check.py::test_a_lines_readers_take_time_that_grows_with_its_length`, a timing test an earlier report names as unreliable on a busy machine; it passed alone, and this change touches neither it nor the code it times.
- **CI:** its result is in the PR's description only.
- `code-standards risk`: `normal`. `/code-review` (medium): no new bug; its three notes are the first two concerns and the first call below.

## Concerns

- **An outage before the time limit can still end the reads,** as before: once three tries in a row couldn't check, the stage raises and asks nothing more, so a later good answer isn't seen. Past the limit this no longer happens, since a repeated couldn't check doesn't use up a try. Fixing it means changing what the stage does after its tries.
- **The npm schedule adds entries for good:** four a day for each member at the default, and 1,440 at the lowest setting. Each pass reads the member's entries, as listing the npm members already did.
- **A waiting read keeps the address it was asked with.** If a member's address changes while its work waits past the limit, that read still goes to the old one. Before, the next numbered read took the new address.
- **`revert_deploy.py` no longer exists;** its reads are in `app_back.py` and `revert.py`.
- The Standards section doesn't cover settings with defaults. I followed the repository's own pattern.

## My calls

- An npm read counts from its start, even if it fails, is stopped, or a restart cuts it short. The next is at the next scheduled time, so a crash can't cause a burst. The cost is that a missed read waits up to 6 hours; a failed one is alerted.
- The schedule is kept in the member's record, as house rule 5's lane does for a night with no backup, so there's no new table.
- Only the read after a release waits past the limit. The rollback's reads end there with the work stuck, so they keep their one reply.
- Within the time limit, every answer is still recorded.
- The first running-commit read after the Warden's retry skips its usual pause as well.

## Rules followed

- 4, 5, 6: a read's own fact goes through Intake's door and starts no work; the flow and its lines are unchanged.
- 21: the limit counts from the same entries, and the alert is the same one from the first pass past it (tested).
- 25: both reads act on nothing and delete nothing.
- 30: a reply is still read strictly by the stage; the new code only compares it with the last one.
- 9, 36: rollback and hold are unchanged; a test shows a rollback's read still ends stuck at the limit.
- 11: the npm registry module is named on each read's fact.
- 28: entries are only added.
- 23, 24: no secret is involved; the new log line holds the work's name alone.
- 20: a bad value of either setting refuses the start and names it; a missing one has its default.
- 32: each range is the code's, and a value only narrows it.
- 35: the stop is read before a member's read is recorded, and before any waiting read.

## Standards followed

- Code Brain 3: the new log line uses the existing structured logger.
- Code Brain 4: each caught error becomes couldn't check, named by its type, with a comment.
- Code Brain 5: no secret, token, or reply is logged.
- Infra Brain 2, 591-593: no secret or token is in the change.
- `STANDARDS.md`: no new suppression comments.
