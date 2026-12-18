Outcome: done

# C6: the intake lanes' edges — report

## What I built

1. **A backup's ask runs off the runner's loop (rule 35).** New `instance/off_the_loop.py`:
   `BackupsOffTheLoop` stands in front of the secret store station (wired in `module_stations`). A
   backup's ask goes to the station on a daemon thread, with at most one in flight per instance;
   the call replies None, so the conveyor's existing "no reply yet" wait applies and the loop goes
   on. Every other ask passes straight through. A later call gives the reply, or raises what the
   station raised. `finished()` gives a done reply and sends nothing. In `conveyor.step`, under the
   Warden's stop, a step now keeps a reply that a `KeepsReplies` station holds (`Replied` at now),
   then returns HELD. Nothing new is sent, because the stop is read before every call.
   `_ask` and the new path share `_add_reply`.
2. **A restart waits at Release beside a deploy (house rule 4).** New `orchestrator/beside_a_restart.py`,
   called from `conveyor._run` at Release before the work's first ask in its round. A restart
   waits while the member's other unfinished work is at Release. Any work waits while a restart
   of the member that has asked is there. The wait is a WAITING step; past Release's limit the
   alarm raises it (rule 21). The orchestrator gets a `works: WorkList` join, wired to the record.
   Without it, member work at Release is refused by name.
3. **`Migrations.holds` checks the path.** A path `check_path` refuses (`.` or `..` segments,
   empty segments, a folder) isn't held.
4. **The Warden's retry past `RESTART_ATTEMPTS`.** No code change. A rule 11 test shows the retry
   asks once more and that the `Retried` before the new ask names the Warden.

## Checks

- `make check` (local, scratch PostgreSQL): `all checks: passed`, 19,933 tests. After the review
  fixes, the re-run passed every check and 19,934 of 19,935 tests. The one failure was
  `test_a_copy_leaves_out_only_the_proofs`: this report was written partway through the run, after
  the test took its tree snapshot. Re-run alone, it passes. CI runs the full suite.
- Rule tests: backup rule 35 and runner rule 35, rule 21 (the wait raised past the limit), rule 11.
  House rule 4's and 5's tests and the end-to-end test pass.
- `code-standards risk`: normal. `/code-review` (medium) found two real issues, both fixed with tests:
  two restarts of one member could wait on each other, and a `start` that raised left the slot
  taken. I didn't act on its nits: a reply popped before it's recorded is re-asked under the same
  ask id (rule 21), and per-step reads of every work are noted below.

## Concerns

- `wiring.py` and the secret store's test fixtures aren't in the owned list. The wrapper had to be
  wired there, and `test_wiring`'s landlord-reach test now looks behind the wrapper.
- With one backup in flight, a second member's backup waits behind it under Release's time limit.
  If a dump takes near `BACKUP_TIMEOUT` (80 min), Release's limit may raise the second one.
  Before, the loop ran them in sequence and blocked.
- `why_it_waits` reads every work's entries on each Release step before the first ask, as the
  restart lane does each run. This is fine at today's sizes; with a large record it would want an
  index by member.
- Test-only: `InMemoryRecord` now lists its works, and the duplicate `InMemoryWorkList` is gone.

## My calls

- Backups neither wait nor hold a restart back: a backup doesn't make the app down by plan.
- To prevent a deadlock, a restart that hasn't asked yields to the other work. A deploy waits only
  on a restart that has asked at Release.
- Stopped work at Release still counts as unfinished, as in the restart lane's by-design check.
- The ask runs on a daemon thread. If the instance ends mid-dump, the next step after the start
  asks again with the same ask id.
- No new setting.

## Rules followed

- 4: no new door. The lanes still report through Intake's door.
- 5: the waits hold work at Release, and nothing moves back.
- 6: an in-flight backup's reply is recorded even under the stop. A wait adds no line and
  skips nothing.
- 9, 10, 16, 27, 34, 36, 37: don't apply. Nothing touches acceptance, candidates, checks, holds,
  or the budget.
- 11: replies stay by the module, and a test shows the Warden's retry is named the Warden's.
- 18: the backup caller is still only the secret store station's. The wrapper holds the station,
  not the caller.
- 21: each wait is under Release's limit and raised past it (rule test). An ask is safe to send
  again (same ask id).
- 23, 24: no secret is handled. Errors are named by type only, and a kept exception is re-raised,
  not logged.
- 25: a restart or a deploy now waits for the other before acting on the member's app. Nothing
  deletes.
- 28: only adds (`Replied`). Nothing is edited.
- 30: replies are still checked by `reply_problem` on both paths.
- 35: the stop is read before every ask, a pass never blocks on a dump, and nothing new is
  sent once it's on (rule tests).

## Standards followed

- Code Brain 3: no new logging. The runner's JSON logs are unchanged.
- Code Brain 4: each `except` carries a "Not swallowed" note. The thread's error is re-raised at
  the next step, and the runner logs it and raises an alert.
- Code Brain 5: no secret, header, or body is logged. Errors surface by type through existing paths.
- BWS: no secrets touched.
- Memory: I ran the touched areas locally and the full suite once. CI runs it again.
