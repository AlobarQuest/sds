Outcome: done

# The takeover's list and its proven backups (first of three pull requests)

`python -m sds.landlord.take_over --client <name> --app <uuid> [--database <uuid>]...` is a command a person runs in the landlord's container. It lists what taking over an existing app would take, then backs up each database, restores it into a throwaway container, and compares every table's rows. It changes nothing in the app, and no ask reaches it. `docs/operations/take-over.md` says how to run it, what each answer means, and that the move isn't built yet.

## Checks

- `make check`: `all checks: passed`: 24,882 tests collected, 24,882 passed, 134 of them new in `tests/landlord/take_over/`. It ran on the last commit of code; only this line was written after it. Two earlier runs failed: one found a second home for compact JSON, now removed; the other a restore test that compared rows in no fixed order, now ordered by number.
- `code-standards risk`: `normal`. `/code-review` gave eight findings: six are fixed, one in part (an extension that has to be loaded at the start is now couldn't check, not failed), and one is documented (first concern).
- The release `361ee305`, run on a state folder with this command's files in it: it reads its clients, and makes and restores a state copy.

## For the third pull request: networks in Coolify 4.7.13 (its public source and API document; nothing was tried)

- **Can an existing app's or database's network be changed there? Not on the same server.** The `PATCH` of either has no network or destination field. `POST /applications/{uuid}/destinations` refuses a second one on the same server. The API document lists `/migrate` for both, but the source answers 404 outside development mode, and refuses the same server. `/move` changes the project alone. `/clone` makes a new app or database on a chosen destination. An app's custom Docker options don't take `--network`.
- **Does a network joined through Docker survive a redeploy? No, by the source.** A deploy, an app's restart, and a database's start each make a new container with the destination's network alone, so the join has to be made again after each.
- **Only a trial can show:** that a join is really lost at each of those; whether it outlives a plain `docker restart` or the server's restart; whether Coolify's proxy still reaches the app.

## Only a real server can show
The shapes of Coolify's real replies; the image's digest and the throwaway container's start through real Docker; the bucket; Ctrl-C through `docker exec -it`; how long a large database takes.

## Concerns
- The command is its own process, so its backup doesn't wait for the landlord's nightly ones, nor they for it. The page says to run it at another time.
- A Compose app's domains aren't read, so its list is never whole. An app whose database needs an extension loaded at the start can't be proven. Each says couldn't check.
- The comparison is of row counts, not contents.
- The standards section covers no concern about restoring untrusted data. The copy has no network, but its container runs the image's own default user.

## My calls
- The app and databases are given by Coolify's uuid: it's what the hosting names them by.
- "On this server" is a running container here; a stopped one is refused, with a reason that says so.
- If where the app runs or a database's engine can't be read, it stops before the list: a refusal can't be ruled out.
- Roles are made in the copy with no password, so that owners and grants restore too.
- Another database on the same server makes it couldn't check: the backup holds the default one alone.
- It needs room for twice the database: the dump and the copy.
- The proof doesn't count against the client's share: it's the landlord's own.
- `take-overs/` goes into the nightly state copy; a refused or interrupted run leaves the kept file as it was.
- Previews' settings are left out: they aren't the app's.
- `restore.py` now shares its read-back with the proof, so that it has one home.

## Rules followed
- 5: nothing returns to an earlier stage; it's outside the flow.
- 6: doesn't apply: it's no stage's work, and its answer always says what was done.
- 21: every step has a time limit; a second run is safe, and removes what a killed one left.
- 25: it names the container before it makes and removes it, and removes only its own.
- 30: every reply of Coolify, Docker, the database, and the bucket is checked before it's used.
- 11: doesn't apply: nothing goes in the record. The kept file names the client and the time, not who ran it.
- 28: doesn't apply: it writes nothing to the record.
- 12: a backup goes to its own client's bucket, with that client's credential.
- 18: it runs at the landlord alone; what another client holds is refused.
- 19: doesn't apply: no app gets a way to its instance.
- 23: no value is shown or kept; a test looks for a known one.
- 26: no part of an instance gets any new access.
- 14: no client's name or need is in the code.
- 15: one documented command, with nothing typed from memory but names.
- 33: the throwaway container runs the source's own image, by digest.
- 35: doesn't apply: a person runs it, and it starts no lane and acts on no app.

## Standards followed
- Code Brain 3: JSON log lines to stdout. Code Brain 4: each caught exception is answered or logged, with a comment that says why. Code Brain 5: no secret or reply's body is logged.
- Infra Brain 2, 591, 593: no secret or token is in the change. Infra Brain 3: no `:latest`; the image is by digest.
- `STANDARDS.md` and `CLAUDE.md`: followed, with no suppression comment and no disagreement with a rule.
