Outcome: done

# The instance answers for its own runner and sends a heartbeat

## What I built

- **Health.** `/health/ready` is 503 when no runner pass finished within `pass_every` + `pass_time_limit`, and couldn't check before the first one's time is up. It reads what the runner last wrote, so it never waits for it. A process that only waits for the record's lock says so and is ready. The reply also gives each lane, the stop, the alerts, and whether the heartbeat is set up. `/health/live` keeps its meaning.
- **Heartbeat.** A thread of its own beats every `heartbeat_every`: success when passes, every lane's last run, and the alert path are in time; the failure signal when one failed; nothing when one couldn't check. The log and the health answer name the lane. A stop set on purpose isn't a failure; an unreadable one is couldn't check.
- **Alert path.** A failed one fails the beat, also in the book of a runner that waits for the lock. One not known for longer than `alert_path_time_limit` sends nothing. The path is checked again after that long with nothing taken. A send with no answer yet is couldn't check, but a failure before it stands until alert-hub takes something.
- **Address.** The placed file `/run/sds/heartbeat-address`, read at each beat, with no Bitwarden. With none, the instance starts, sends nothing, and says it isn't set up. The sender is shared with the landlord's heartbeat, whose behavior doesn't change.
- **Logs.** Each line of an instance names its `instance`, from its settings.
- **The stop** is asked before each lane starts, and by the exposed credentials' lane before each alert and each entry.
- **Docs and kit.** `server-run.md` says how to place the address and what each answer means, and that a landlord made by an earlier kit has to be made again. The kit's instance step says when no address is placed.

## Faults on `main`

Confirmed on `main`'s code first: a hung runner still gave ready 200, a stop set mid-pass didn't hold the next lane, the exposure lane never asked the stop, log lines named no instance, and there was no heartbeat. The lock test failed in 1 of 8 runs; it now waits for the release, up to a short limit.

## Checks

- `make check` here: `all checks: passed` (22,532 tests collected, 22,532 passed), before this result was written in; the words and secrets checks were run again with it.
- CI: its result is in the PR's description only.
- `/code-review` (high): six findings, five fixed; the sixth is the first concern below.
- `code-standards risk`: high-risk (secrets), so `vendor-review` ran twice: Claude and Codex finished, agy is off by configuration. Codex found two faults, both reproduced and fixed with a test: a failed alert path stopped counting as failed while its next check waited, and sends that each fail slowly never counted as failed. The fix for the second came after the last review run. Codex's third point I didn't take; it's under my calls.
- The page's two commands, run on a local process and a local folder: they worked. Nothing ran on a real server or Healthchecks.

## Concerns

- **The kit waits 300 seconds for ready**, which now needs a finished pass. A first pass that takes longer, or one that raises with a `pass_every` over 300, ends the kit's run as couldn't check; it's safe to run again. The example's `pass_every` is 30.
- **The kit builds the instance's name from the client's** (`kit_derived.py`, not mine), so an instance's log lines carry it through that name. Changing that is a separate piece.
- **The address is placed again after each new instance container**, by a person. `kit.py`'s opening text still says only the stop is left for a person (not mine).
- `sds-delete-work` (`src/sds/record/`, not mine) writes lines that don't name the instance.

## My calls

- One `lane_time_limit` for every lane's own run: one setting is enough until a lane needs its own.
- A runner waiting for the lock is ready but sends no success, so it can't vouch for a hung runner in another process.
- Lanes, stop, alerts, and heartbeat don't change ready's status, so a failing lane doesn't take the pages down.
- A pass that raised didn't finish, so it fails only at the limit, and its alert goes at once; a lane that raised fails the next beat.
- `alert_path_time_limit` also sets how often a quiet path is checked again: one fact, one setting.
- A path whose last answer is passed stays passed until the next check, however old it is (Codex's third point): a stalled runner is caught by the pass limit, and an age limit here would drop the beats of a healthy, quiet instance just before each check.
- A person places the address, not the kit: it's a secret, and the kit isn't given it.
- A line logged before the settings are read has no name to give.
- The second lock test with the same race got the same wait.

## Rules followed

- 4, 5, 6, 9, 36: no stage, line, rollback, or hold changes.
- 11, 28: a beat adds nothing to the record; the exposure lane's entries keep their actor.
- 12, 19, 26: one address for each instance, in its own container; no new way in, and no new access but a ping to that address.
- 14, 20, 32: four settings for every instance, checked at the start, in ranges the code sets.
- 15, 33: the placement is a written command; nothing pinned changes.
- 21: the piece itself; a failed send is tried at the next beat, and a repeated one does no harm.
- 23: the address is never in a log line, error, reply, or command line.
- 24: an exposed credential is still told of; the stop only delays it to the next run.
- 25: a beat only pings the placed address.
- 30: the address's shape and Healthchecks' reply are checked.
- 35: asked before each lane and each entry; beats and alerts report and don't act.

## Standards followed

- Code Brain 3: JSON lines on stdout through structlog, each naming its instance.
- Code Brain 4: each caught exception is logged or raised on, with its reason in a comment.
- Code Brain 5: no secret, address, or body is logged; errors are named by type.
- Infra Brain 3, 6: no image or migration changes.
- Infra Brain 2, 591-593: no secret in a tracked file; the address is a placed file, mode 0400, and tests use made-up ones.
- STANDARDS.md: Ruff and Pyright clean, no suppressions.
