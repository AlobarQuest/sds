Outcome: done
# The landlord's own state is copied off the server and restored

Checked at `main` first: nothing copied the state volume.

## What I built

- **A nightly copy** (`state_copy.py`), due from 01:00 UTC and looked for every four minutes, so a missed or failed one is made up. It goes to the landlord's own bucket as a tar with a manifest beside it. Copies over 30 days old go only after a good one, each logged first. It takes turns with the clients' backups (`backup_turns.py`, moved out of `backups.py`).
- **A declared list of what goes in** (`state_files.py`). Anything else is left out and logged. A file that a `credential` line or a setting names as a secret is left out by path and by the file itself.
- **`[landlord]` in the buckets file,** read apart from the clients' tables, so a bad one stops none of their backups.
- **`state_backup` in `/health/ready`:** `failed` once the last good copy is over 27 hours old, so the heartbeat reports a failure, or `no backup`, which stops nothing. `kit.py --check` gives it as `landlord's state's backup`.
- **`python -m sds.landlord.restore_state`** checks everything before it puts anything in place, and undoes what it wrote if it stops.
- The three pages: `landlord-backups.md`, `restore.md`, and a row in `server-run.md`.

## Checks

- `make check`, one whole run with `main` (#325) merged in: `all checks: passed`; 22,697 of 22,697 tests. After it I changed only this report and wording in two pages, and the words and secrets checks passed again.
- New tests: 93 in `tests/landlord/state_backup/` and 9 in `server_kit/test_states_backup.py`, among them each one the handoff names under "Done means".
- `/code-review` (medium): six findings. Five are fixed; the first is under concerns, and its timing half is fixed. `code-standards risk`: `normal`.
- Nothing ran against a real R2, Coolify, or Docker, so the pages' `docker` commands are untried.

## Concerns

- **A state copy that's failing stops a kit run** at `landlord's readiness`, as any failed health check does. With no `[landlord]` table it doesn't.
- **A buckets file that can't be read, with no copy made before, is `failed`,** even if it never had a `[landlord]` table: nothing can tell.
- **The restore is for a server whose Coolify still stands.** On a new Coolify the uuids name nothing. The page says to ask the Warden.
- **A migration run after the copy isn't known after a restore,** so asking it again would run it twice. The page says so.
- **The buckets file must sit in the state volume** beside the client list, or no copy is made and health says `failed`.

## My calls

- `deploy/server/kit.py` wasn't on either list. It holds the list of `--check`'s checks, so I added this one there.
- `--check` exits 1 with no `[landlord]` table, as it does for a client with no bucket. A run says nothing of it and isn't stopped.
- The grace is three hours, for a copy that waits for clients' backups or is tried again.
- With no good copy yet, health is couldn't check until the first try ends, then failed if it failed.
- A state with no client list or no hashes, or with a journal's folder that's a symlink, makes no copy: it would look whole and not be.
- The restore takes the host, bucket, and credential as arguments, since the buckets file is lost with the state. It can't see whether the landlord is stopped; the page says to stop it, and a folder in use isn't empty.
- The hashes are put in place last, so a restore that's killed leaves a landlord that answers no ask.
- A copy's key has the shape every backup's has, `.dump` too, so one reader and one retention serve both.

## Rules followed

- 5, 6, 9, 36: no stage, release, or rollback changes.
- 11, 28: the client's record isn't touched.
- 12: the landlord's own bucket and credential, never a client's. Tested.
- 14, 15: one process for every server, with written steps.
- 18, 26: no ask reaches the copy or the restore, and no container has new access.
- 19: no new path from an app.
- 20, 32: no new setting. No table is no copy, said as such. Tested.
- 21: made up after a miss, reported when late, safe to repeat. Tested.
- 23: no secret in a copy, a log line, or on a command line. Tested.
- 25: each delete is named first, only under the copies' own prefix; a restore says what goes where first. Tested.
- 30: the manifest, the archive, each path, and each file are checked before use. Tested.
- 33: no image or dependency added.
- 35: the Warden's stop is unchanged.

## Standards followed

- Code Brain 3: JSON lines to stdout, by the landlord's own log.
- Code Brain 4: each caught exception is logged, raised again, or becomes an answer, with a comment that says why.
- Code Brain 5: lines hold names, sizes, and reasons alone.
- Infra Brain 3: no image tag; the page uses the pinned image.
- Infra Brain 2, 591-593: no secret or token in a file.
- `STANDARDS.md`: no suppression comments. The repository's `CLAUDE.md` disagrees with no rule.
