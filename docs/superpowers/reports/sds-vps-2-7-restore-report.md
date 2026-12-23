Outcome: done

# SDS's record can be dumped whole and restored, part 1 of 3

## What I built

Tests on `main` failed first for two faults: two clients' dumps ran at once, and a dump was held whole in memory. The third, that only `$POSTGRES_DB` could be dumped, was read from the command's text.

- **A dump by name** (`dumps.py`, `postgres_commands.py`, `backups.back_up`). A `Source` names a record's own database; a member's is dumped as before.
- **In pieces.** `FileBody` in the outbound guard is judged and sent from its file. A secret across two pieces is refused before anything is sent.
- **One backup at a time** across all clients. An ask waits up to 2 minutes, then is couldn't check. A stored ask id is answered at once.
- **The manifest** (`record_manifest.py`): each table's rows, and its newest row's key and time, in the dump's own snapshot, with the dump's size and SHA-256.
- **The restore** (`python -m sds.landlord.restore`), with one new Docker call in its own file (`docker_input.py`). All of it is restored or none.
- **Docs:** `restore.md`, and the backups page's "never repeat a create".

## Checks

- `make check`: `all checks: passed` (21,925 tests collected, 21,925 passed). CI's result is in the PR's description only.
- The round trip runs in real PostgreSQL with its own tools: every row equal, and edits, deletes, and truncates refused for each role. Without the tools it's skipped, which `make check` answers as couldn't check.
- With the shared snapshot, the single transaction, the empty check, the exit check, or the guard's overlap taken out, a test fails.
- `code-standards risk`: `high-risk`. `/code-review`: 5 findings, all fixed. Vendor review (Claude and Codex; agy off by configuration): 4 findings, by reading, not reproduced. Two are fixed; two are the first two concerns. Both reviews ran before those fixes.

## Concerns

- **The restore can't tell whose container it's given.** The landlord has no list of records yet, so a person can name one client's backup and another's empty database. Part 2, which lists the record, should make the restore check it.
- **The manifest is in the same bucket as the dump,** so it catches damage, not someone who can write to the bucket and replaces both. A restore runs what the dump says as the database's own user. Closing this needs a signing key outside the bucket: a decision for HQ.
- **Not run against real Docker or R2.** Docker's exec with an input is tested against a stand-in on a real socket.
- **Nothing backs a record up yet;** part 2 calls `back_up`.
- A record's database image needs PostgreSQL 16 or later, for `psql`'s exit code of a command. An earlier one fails, and is never stored.
- Something put in the database in the moment between the second empty check and the restore isn't seen by the check. Nothing is ever dropped or overwritten.

## My calls

- The manifest gives a newest row for each table that has one, found from the database's catalog, so a later migration's table is counted with no change here.
- A database that isn't empty is failed, not couldn't check. So is a second run after one that passed.
- The caller's time limit is unchanged; the 2-minute wait fits inside it.
- Deleting old backups happens after the turn, so it keeps no other client waiting.
- `BackupSettings.record_retention_days` is 30 by default, for part 2 to set.
- `docker_input.py` uses two private parts of `docker.py`, which isn't mine to change.
- A lost record is restored beside what's there, and the names are swapped, so nothing is deleted.

## Rules followed

- 5, 6, 9, 36: no stage, release, or rollback changes.
- 11, 28: a restored record holds the same rows, names, and refusals. Tested.
- 12, 18: each client's own bucket and credential; a database's name is never from an ask; no ask restores.
- 14, 15, 33: no client-specific code, no image, and written steps for a person.
- 19, 26: no new path to an instance; the restore needs two of Docker's calls.
- 21: time limits on the wait, dump, upload, and restore; each is safe to run again. Tested.
- 23: no password, content, or credential in a command, log line, or manifest. Tested.
- 25: old backups and manifests are named before they're deleted; the restore says what and where first. Tested.
- 30: the manifest's shape, and the dump's size and SHA-256, are checked before use. Tested.
- 35: the Warden's stop is unchanged, and the steps keep it.

## Standards followed

- Code Brain 3: JSON lines to stdout, through the landlord's `log`.
- Code Brain 4: each caught exception is raised, answered, or logged, with a comment.
- Code Brain 5: fixed reasons and error types only, never a tool's text.
- Infra Brain 3, 6: no image or build step changed.
- Infra Brain 2, 591-593: no secret or token added.
- `STANDARDS.md`: no new suppression comments.
