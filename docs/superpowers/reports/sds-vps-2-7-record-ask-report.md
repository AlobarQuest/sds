Outcome: done

# The landlord backs up an instance's record when asked, part 2 of 4

## What I built

Each fault was confirmed on `main` first, with a failing test: the list refused a record, an empty database in the live record's container was restored into, a killed or unconnected `pg_restore` was failed, and a dump past its cap ran on.

- **The list names a record**, in its own table, `[clients.<client>.record]`: `name`, `uuid`, `database`. Each is checked, and a bad one is refused by its key. A list without one loads.
- **Nothing else shares its name or uuid**: not another resource, another client's record, or anything the landlord created.
- **The backup ask takes the record's name**, from its own client alone. The database's name is the list's. It has its manifest and is kept 30 days.
- **Every other ask refuses it.** The test's list of asks is compared with the server's own, so a new ask fails it until it's tried too.
- **The restore refuses a live container**, by its name or its Docker id, before anything is read or written. With a bad list in place it's couldn't check.
- **`pg_restore` killed, never run, not connected, or cut off** is couldn't check, and says to look at the target. One that reported its own error stays failed.
- **A dump past its cap has ended before it's refused.** Docker's source (v24) runs an exec on after its caller leaves and drops its output. The command is now cut off inside the container, so `docker.py` is unchanged.

## Checks

- `make check` on this change: `all checks: passed`, 21,993 tests. `main` then moved by one commit, merged in; it needed one line in a test's fixture. After it I reran every check but the tests, and the landlord's and end-to-end tests, all passed; CI runs the whole. CI's result is in the PR's description only.
- Nine deliberate breaks, one for each main behaviour: each fails a test. One wasn't caught at first, and its test was mended.
- The workshop's own security scanner isn't installed here, so it didn't run; this repository's secrets checks did, and passed.
- `code-standards risk`: `normal`. A separate review of the diff made four findings: three were gaps in the pages, now mended, and one is the third concern.

## Concerns

- **Follow-up for `held_twice.py`:** a record that's also something the landlord created is caught when an ask reads the list, not when the list is changed. `change_list` accepts it, readiness still passes, and every client's ask is couldn't check until it's mended. Moving the check to `held_twice.py` closes this.
- **The server kit takes the record's table off the list** at each run where it writes the list, until part 3. The pages say to put it back.
- **The restore can't know the container of an unfinished create,** since the landlord has no uuid for it.
- **Not run against real Docker, R2, or a busybox shell.** The cut-off uses plain `sh`, `head -c`, and `timeout`. The new steps in `restore.md` haven't been run.
- A dump whose file fails on the landlord's side, such as a full disk, still runs on to its end, its cap, or its time limit.
- There's no ask on `main` to change a role's password, so there was none to test.

## My calls

- A clash with something created stops every ask, not one client's: a uuid shared by two clients could give one the other's data.
- A record's uuid can't be its own client's app or database either, or another ask would reach it.
- The restore needs the list in place to be good; it doesn't use the last good one, which may miss a newer database.
- A lost connection counts as couldn't connect: nothing says whether the restore was committed.
- The proof of a restore now uses its own container. A lost record is first taken off the list, by a person, then restored beside what's there.

## Rules followed

- 5, 6, 9, 10, 27, 36: no stage, acceptance, release, or rollback changes.
- 11, 28: no entry is written, changed, or removed; a restore still only fills an empty database.
- 12, 18: a record is backed up for its own client alone, into its own bucket. Tested.
- 14, 15, 33: a setting on the list, no client's own code, no image changed.
- 19, 26: no new path; being a record opens one ask. Tested.
- 21: a stored ask id gives its first reply, and a refused dump has ended before the next. Tested.
- 23: no secret in a command, log line, or reason; list problems name keys, never values. Tested.
- 25: old backups are still named before they're deleted.
- 30: each of the record's values is checked before use. Tested.
- 35: the Warden's stop is unchanged.

## Standards followed

- Code Brain 3: JSON lines to stdout, through the landlord's `log`.
- Code Brain 4: each caught exception is answered or raised with its reason.
- Code Brain 5: fixed reasons only, never a tool's text.
- Infra Brain 2, 591-593: no secret or token added.
- `STANDARDS.md`: no new suppression comments.
