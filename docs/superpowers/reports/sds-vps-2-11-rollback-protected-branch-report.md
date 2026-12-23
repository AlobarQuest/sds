Outcome: done

## What I built
- **The app goes back first.** After a failed health check, SDS reads what the app reports. If that's the failed merged commit, it asks the landlord to deploy the commit before the merge, wherever the default branch is, and reads the app again. Any other commit, or couldn't check, deploys nothing and leaves the work stuck and raised.
- **The hold.** The work is held once the app reports the earlier commit, and only then. The hold names that commit. Its health is then read; if it fails, the work is stuck before anything is written.
- **The branch follows.** The revert is written on `sds/<work>/revert-<round>`, only while the default branch's head is the merged commit. It waits for the member's required checks, then the default branch moves to it, through a pull request where one is required. A refusal, a failed check, or checks unfinished at the stage's time limit leave the work stuck. The branch is deleted by the round branch's rule.
- **Meanwhile.** The client's page and the read route say which version runs, and the member's other work waits at Release, until the branch holds the revert.
- **Retry and close.** A retry before the hold starts again from what the app reports; after it, from the step that stuck. The close says how far the rollback got, and "couldn't check" where a step may have been done.
- The GitHub fake refuses an unchecked commit on a protected branch by every way it offers.
- It's the whole piece, in one PR.

## Checks
- The fault was confirmed on `main` first, with a failing test.
- `make check` on the committed code: `all checks: passed`, 21,111 tests. The run before it failed one test, a timing comparison in `tests/checks` that this change doesn't touch, on a busy host; it passed alone and in the full run after. Only this report changed since.
- Three end-to-end tests run the instance, the landlord, and Change Manager against the protected fake: the branch follows, a check fails on the revert, and the default branch moved.
- `code-standards risk`: normal. `/code-review` (high): 6 findings. 3 are fixed; for 2 I fixed part (the pause on later deploy tries, and what the docstring says of cancelled work) and kept the rest, under concerns and calls; 1 is under concerns. The fixes weren't reviewed again; their tests pass.

## Concerns
- **Work already held by an earlier version** names a revert commit. After this change its next step runs the new rollback steps, finds another commit running, and is stuck with nothing deployed. Its hold can't be lifted until the Warden closes the work.
- **A rollback deploy that couldn't check in all three tries** is raised, not stuck, as D-162 says. The Warden can close it but not retry it, and the member's other work waits until then. Later tries now pause, so a short outage doesn't use them up.
- **Cost.** Each step at Release reads the record of every work, as the wait beside a restart does before a first ask. It's fine now, and slower as the record grows.
- **The landlord can't tell a rollback from another deploy.** It accepts the branch's head or any commit behind it, for any deploy ask.

## My calls
- No landlord change: `on_branch` already checks that the commit is the head or behind it, in the client's own repository, and refuses anything else, with tests of both.
- The hold is recorded and alerted at once; the branch follows on the next pass.
- The client's cancel doesn't stop the branch following, since the branch still holds the failed release; the Warden's close does. Cancelled work that's stuck takes a retry or the lift.
- The lift is refused until the branch holds the revert, unless the work ended: a new round would start on the failed release.
- After the close, no call is asked again but the revert's own, so its branch can be named and deleted.
- Work stuck before the app is back holds no other work of the member's, since a fix that moves forward may be the way out (rule 9).
- A default branch that requires no check goes on without one.
- The start refuses a checks pause or deploy pause whose tries don't fit Watch and report's time limit. The example settings fit.
- None of the files marked not mine changed.

## Rules followed
- 5: nothing returns to Decide; the lift goes to Make in a new round, as before.
- 6: held work has no line until it ends; stuck, held, and closed entries say what was done.
- 21: each step may be asked twice; waits are under time limits; exhausted tries are stuck or raised.
- 25: the revert, the move, and the deploy act on the work's member; each delete names its branch first.
- 30: every reply is read strictly; an unreadable one is couldn't check.
- 9: the failed release is undone, and never gets a done line.
- 10: unchanged; a new round gets its own acceptances.
- 27: the branch counts as following only when its files are the revert's.
- 36: held once the app is back, until the Warden lifts it.
- 11: the hold and stuck entries are by the instance, replies by the module.
- 28: only entries are added; the hold is added once.
- 18: the landlord makes the deploy and checks the commit for itself.
- 23: no secret is in an ask, a line, or the page; vendors' words stay out of the lines.
- 35: the stop is read before every step, the rollback's included (tested).
- Build qualities: one home each for the chain, for how far it got, and for catching up; the old revert-first deploy is gone; the docstrings and the settings page match the code.

## Standards followed
- Code Brain 3: no new logging; the existing structured logs carry it.
- Code Brain 4: each caught exception is raised by name, or read as couldn't check, with its reason inline.
- Code Brain 5: nothing new is logged.
- Infra Brain 2, 591-593: no token or secret added.
- Infra Brain 211: the member's own default branch is read, never assumed.
- `STANDARDS.md` and `CLAUDE.md`: followed; no new suppression comments; no disagreement with a rule found.
