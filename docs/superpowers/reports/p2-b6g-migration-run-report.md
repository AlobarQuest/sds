Outcome: done

# B6g: the landlord's migration run, and Release's call to it

## What I built
- **Landlord `POST /v1/migrate`** (`src/sds/landlord/migrations.py`). It refuses an app, database, or app repository not on the client's list. It refuses an undeclared command or a commit that isn't 40-hex (400). It checks the share, fetches the commit from GitHub itself, and builds the member's Dockerfile with no build argument or secret, under CPU, memory, and wall-clock limits. It runs the command once with the app's Coolify variables on the client's apps network, with Docker's log driver set to `none`. It removes the container and the image, logged by name, also on failure, and answers with the exit code alone. A per-ask journal means a repeat never runs twice; a run never seen to end stays couldn't check.
- **Adapters:**
  - Docker: `build_image`, `remove_image`, `create_run`.
  - Coolify: `app_source`, `app_settings` (`AppSettings` hides values in its repr).
- **Share:** a run counts against the share while it builds (in memory) and after a restart (its container's limit labels). The reaper removes left runs and their images.
- **Instance side:** `migrate_call` (ask id from work, commit, and database), the secret store station's `migrations=` caller, and `BackupsOffTheLoop` for the run's ask.
- **Release:** the order is head, sets, runs, head again, deploy.
  - Exit 0 goes on to the deploy.
  - A refusal or a non-zero exit is stuck, with nothing deployed.
  - Couldn't check is retried under `TRIES`, then waits and alerts.
  - B6e's database refusal is gone. A database for an app that doesn't deploy, or for a member with no footprint migrations, is refused by name.
- **Conveyor:** it passes the Make part at Release when the candidate names a database.
- **Ops page:** `docs/operations/landlord-migrations.md`.

## Checks run
- **Static checks:** lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and secret names all passed locally.
- **pytest** (own DB `sds_test_hq_w_637`, since dropped): landlord 791, release 589, modules 3536, identity_and_secrets 4043, and end_to_end 2 all passed.
- **Local DB auth errors:** instance had 447 errors and 9 failures, and orchestrator `held_updates` failed the same way, all `fe_sendauth: no password supplied` on this host's PG for the roles the harness creates. `off_the_loop` passes. My `tests/checks` run timed out locally. **CI `make check` on PR #275: passed** (14m25s), and the three image builds passed.
- **`/code-review`:** risk high-risk. 5 findings; I fixed 3 (build wall-clock limit, `real_value: null`, failed-start docs) and put 2 under concerns.
- **Vendor review:** Claude and Codex ran, agy was off by configuration, and no seat failed. Of 6 kept findings (all `cited`), I fixed 2 with tests that failed first: Docker logging off, and a left run counted after a restart. One is in For HQ, two are in concerns, and one doesn't hold (the unmerged-commit concern below).

## For HQ
Land these with this branch. Until then, a database statement merges and then raises at the run (`wiring.py` is another worker's):
- `src/sds/instance/wiring.py`:
  - `class Outside`, after `backups: BacksUpDatabases`: `migrations: RunsMigrations` (import it from `sds.modules.secret_store.station`).
  - In `wire`, `SecretStoreStation(...)`, after `backups=outside.backups,`: `migrations=outside.migrations,`
- `src/sds/instance/outside.py`, `outside_parts`, after `backups=BackupCaller(...),`: `migrations=MigrateCaller(Asker(settings.value_of(LANDLORD_HOST), PlacedFile(landlord_credential_file), outbound, timeout=MIGRATE_TIMEOUT)),` (import both from `sds.identity_and_secrets.landlord_migrate`).
- Landlord settings to add to `dev-coolify-secrets-and-settings.md`: `SDS_LANDLORD_MIGRATION_CPU_MILLICORES`, `SDS_LANDLORD_MIGRATION_MEMORY_MIB`, and `SDS_LANDLORD_MIGRATION_SECONDS`. Set all three or none; there's no default. Unset, a run is couldn't check.

## Concerns
- **Not run live:** the Coolify reads and Docker's `/build` with limits haven't run against the dev server.
- **Database target:** the landlord can't check that the app's `DATABASE_URL` is the named database. Per D-172 the run uses the app's settings, so two databases on one app get one target.
- **Merged commit:** neither `/v1/migrate` nor the existing `/v1/deploy` checks that the commit is on the app's branch; both trust the client's credential. GitHub's compare against Coolify's `git_branch` would harden both.
- **Image leak:** an image built just before a landlord restart, with no container yet, is reaped only by a retry with the same ask id.
- **Stuck runs:** a failed start or a run past its limit stays couldn't check for its ask id, so it needs a new round or a hand removal of the journal record. A failing build is retried as couldn't check.

## My calls
- **Ask id** = work + commit + database: a Warden's retry never reruns. **Order:** sets before runs, then the head is read again.
- **Settings:** an optional group, all three or none, with no default, so the running landlord still starts.
- **Repository:** found via Coolify's `git_repository` and matched to the list. The build context is the app's base directory.
- **Command:** comes from the Make part, which the conveyor now passes at Release. Test folders are named `migrate/` because pyright excludes `**/migrations`.
- **Small edits outside B6g's areas:** `conveyor.py`, `stage_contract.py`, `station.py`, `off_the_loop.py`, `deploy/dev/landlord.*`, and the shared `FakeDocker`. None is on the forbidden list.

## Rules followed
- **5, 10:** runs come after acceptance; nothing goes back to Decide. **6:** each outcome is a line, a stuck entry, or a call.
- **9:** a failed run stops before the deploy. **11:** the station's reply is by the module; the landlord logs the client.
- **18:** the landlord picks the app, database, and repository from its own list; the instance sends no host or credential.
- **21:** one journaled ask id per run; a repeat gives the first answer. **23:** settings go only into the container's env, reprs hide them, Docker keeps no log, and the reply is the exit code.
- **25:** the landlord deletes only its own run and image, logging each name first. **27:** the run uses the commit put live.
- **28:** entries are only added. **30:** every body is read strictly; an off-contract ask gets a 400. **35:** runs are off the loop. **36:** unchanged.
- **Build qualities:** a test for each behaviour and its failure paths, each written before its code.

## Standards followed
- Code Brain 3: JSON log lines. Code Brain 4: each catch says why it's not swallowed, and a failed remove is logged. Code Brain 5: no value is logged (`VALUE_MARK` tests).
- Infra Brain 3: commit-tagged images. Infra Brain 6: the migration runs in a container, not in a `RUN` step. Infra Brain 2 and 591–593: no build argument or secret.
- Infra Brain 1: the source build is bounded by the limits, per D-173.
- BWS: no secret added; the secret scan passed. Memory note: only the touched areas were run locally.
