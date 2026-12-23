Outcome: done

# A member's migration builds inside the partition and runs on the database it names

**Built**
- **The build's network.** The build's `RUN` steps run on a network of the build's own, from the reserved range, opened and probed by `launch_network.open_network`. No proven network, no build. It's removed as the build ends, passed, failed, or lost, before the migration runs. The reaper removes one a stopped landlord left, once past its time limit and not in use.
- **The database** (`landlord/app_database.py`). Before anything is fetched or built, every PostgreSQL host the app's settings name is compared with the asked database's uuid on the client's list and the host Coolify reports for it. All others: refused, `wrong_database`. None, some of each, an unreadable one, or a failed read: couldn't check. The run gets the same settings that were compared.
- **Two databases.** Release refuses a footprint, or a statement, with more than one database for the app, `TWO_DATABASES`, before the write, so nothing is merged or asked. Release's loop over databases is gone, since it now has one.
- **A failed build.** One Docker ran and says failed is refused, `build_failed`: stuck at Release, nothing deployed, and the reply the alert names holds the reason. One that didn't start, ran past its time limit, or was lost stays couldn't check. Neither is journaled, so the Warden's retry builds again. No build output is kept.
- **The time limit** (its own commit): `SECONDS` 2400, `timeout-minutes` 45. No comment or page stated the old values.
- `docs/operations/landlord-migrations.md` says all of this.

**Each fault was on `main`**, shown by a failing test first: the build had no network of its own; a run on settings naming another database answered done; a footprint with two databases was asked for the first; a failed build was `503`.

**Checks**
- `make check`: `all checks: passed`, 22,324 tests passed, in 17m25s, on the last code commit. Only this report was added after it.
- `code-standards risk`: high-risk (CI, secrets paths). `/code-review` (medium) and `vendor-review` (Claude and Codex; agy off by configuration) ran on the change before its last code commit, not again after it.
- Fixed from them, each with a failing test first: `PGHOST` and its like count in the comparison; a network of the same name that isn't the landlord's is never removed; a retry clears the probes a stopped landlord left.
- Everything is proven with fakes and local sockets. Nothing ran on a real Docker or Coolify.

**Concerns**
- **DNS.** Docker's build API takes no DNS server, so a build asks whichever the server's Docker asks. If that's a private one, a `RUN` step that fetches fails and reads as `build_failed`. The server kit doesn't check it; the page says it.
- **What the network covers.** It holds the `RUN` steps. Docker itself pulls the base image, and by its documentation fetches an `ADD` of a URL. Whether a member's Dockerfile may do that is HQ's to decide.
- **Coolify's replies.** `internal_db_url` with the uuid as its host isn't confirmed on the dev Coolify. If Coolify quotes the `real_value` of a variable marked literal, that address is unreadable, so couldn't check. Both fail closed.
- **What the comparison can't see:** a host in a variable of another name, such as `DB_HOST`, or in the member's own files. With no PostgreSQL address beside it, that's couldn't check.
- An error line of Docker's over 64 KiB isn't read, so that failed build is couldn't check, as before.
- A member already onboarded with two databases for its app can't release a migration until a way to name each is settled.

**My calls**
- Every setting that names a PostgreSQL host counts, not `DATABASE_URL` alone: nothing declares which one the command reads.
- The two-database refusal comes before the write as well as at the ask: a merge that can't be migrated helps nobody.
- Any error Docker reports in a build's output is a failed build, a base image it couldn't pull among them: a retry builds again. A Dockerfile Docker rejects before starting is couldn't check, as the handoff's "couldn't start".
- A build past its time limit stays couldn't check: the landlord ended it, and Docker gave no verdict.
- The refusal's name in the reply is the Warden's reason, as for every landlord refusal; the alert already names that reply.

## Rules followed
- 5: nothing returns to Decide; a refusal stops at Release.
- 6: no stage is skipped; Release's record holds the refusal.
- 21: a retry is safe: a refused or lost build is built again, a run that started never runs twice, and left networks are reaped.
- 25: only the build's own network is removed, by label and name, named in a log line first.
- 30: Coolify's address, the app's settings, and Docker's build output are each checked before use.
- 9, 10, 36: unchanged; nothing is deployed after a refusal, and acceptance and holds aren't touched.
- 27: the build is still of the one commit Verify checked.
- 11, 28: unchanged; replies are recorded as before, and nothing is edited.
- 12, 18: the database and its host come from the asking client's own list and the landlord's own read, never the ask.
- 23: no setting's value reaches a log, reply, or error; tests mark the values and look for them.
- 35: the Warden's stop isn't touched.

## Standards followed
- Code Brain 3: the new log lines use the landlord's JSON log on stdout.
- Code Brain 4: each new `except` answers or logs, and says why.
- Code Brain 5: reasons are fixed words; no address, value, or build output is logged.
- Infra Brain 3: the image is still tagged with its commit, never `latest`.
- Infra Brain 6: the migration runs from the built image, not in the build.
- Infra Brain 2, 591-593: no secret is added; tests make their values as they run.
- `STANDARDS.md`: no suppression comment added.
