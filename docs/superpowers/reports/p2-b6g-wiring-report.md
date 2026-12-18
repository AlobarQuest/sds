Outcome: done

# B6g's wiring: the instance calls the landlord's migration run

## What changed

- `src/sds/instance/wiring.py`: `Outside` has a new `migrations: RunsMigrations` field, and `wire`
  passes `migrations=outside.migrations` to `SecretStoreStation`. Before this, a database statement
  merged and then raised at the run (`NO_MIGRATIONS`).
- `src/sds/instance/outside.py`: `outside_parts` builds
  `MigrateCaller(Asker(LANDLORD_HOST, PlacedFile(credential), outbound, timeout=MIGRATE_TIMEOUT))`.
  The docstrings of both files now say this.
- `tests/instance/run/conftest.py`: the wired `Outside` gets a migrate caller over the stand-in
  landlord.
- `tests/instance/run/test_migrations_wired.py` (3 tests): work sits at Release with the merge and
  the head read done. The test steps it on the instance that `wire` builds, and lets each ask off
  the loop finish before the next step.
  - The run reaches `/v1/migrate` with `migrate_body(the_run(FIRST))`, which carries the work's ask
    id.
  - A refused reply leaves the work `Stuck` on the run, and nothing is deployed.
  - A couldn't-check reply (500) is asked again, with the same body and ask id, `TRIES` times. Then
    Release's step raises `CouldntCheckError` and the work waits at Release. The runner raises that
    as an alert, and nothing is deployed.
  - These tests failed before the wiring change: the station raised.
- `docs/operations/dev-coolify-secrets-and-settings.md`: three rows for
  `SDS_LANDLORD_MIGRATION_CPU_MILLICORES`, `_MEMORY_MIB` and `_SECONDS`, each unset in dev. Set all
  three or none; there's no default, and while they're unset a migrate ask is couldn't check. The
  section's intro now points to `landlord-migrations.md`.
- `deploy/dev/landlord.environment.example.toml` already says these three settings stay unset
  until they're set together (#275), so I left it as it is.

## Checks

- `SDS_TEST_DATABASE=postgresql://devon@127.0.0.1:5638/sds_test_hq_w_638 make check`:
  `all checks: passed`. 20093 tests were collected and 20093 passed, including `tests/end_to_end`
  and the 3 new tests. Recorded failures: 0 failed.
- The database was a throwaway trust-auth cluster under `/tmp/w638-pg`. It's now stopped. Its
  directory is still there, because the deny list blocks `rm -rf`.
- `code-standards risk`: `normal`. `/code-review` (medium) found nothing.

## Timeout

`MIGRATE_TIMEOUT` is a constant: 4200 s. The landlord's own limits are at most 1800 s for the build
plus 1800 s for the run (`MOST_MIGRATION.seconds`), 3600 s together, so the constant leaves 600 s
for fetching the commit. `tests/landlord/migrate/test_migrate_timeout.py` (#275) holds it above
those limits. The landlord's limit settings can only narrow (rule 32), so no setting can push a run
past the instance's wait.

## Concerns

- None blocking.
- The end-to-end test has no migration in it. Adding one would take a member footprint with
  `migrations`, a database statement and the landlord's Docker fakes for build and run, which is
  more than a few lines. The wired test covers the instance's side.

## Calls

- Couldn't check reads as "waiting": after rule 21's tries, Release raises `CouldntCheckError`.
  `waiting.py` treats a Release call that stays couldn't check after the tries as waiting, so the
  test asserts that raise, no `Stuck` entry, and no deploy.
- For the test's database I used `sds_test_hq_w_638` on a private cluster, following W-617's
  precedent. The shared server asks the test roles for a password.

## Rules followed

- 5: Release is reached only after Verify's line, and nothing goes back.
- 6: a refusal is a `Stuck` entry, and couldn't check raises for the work, so the record says what
  happened.
- 21: an ask that stays couldn't check is asked again with the same ask id, which the test checks.
  The landlord runs nothing twice.
- 25: the run acts only on the member that the call's `may_act_on` names. The station checks this
  (no change here).
- 30: the landlord's reply is parsed against its contract, `migrate_answer_from` (no change here).
- 9 and 27: a refused run, or one that stays couldn't check, deploys nothing, and the run uses the
  merged commit.
- 10 and 36: not touched.
- 11: replies are by the secret-store module actor, and the steps are by the instance.
- 28: the test adds entries only.
- 18 and 26: only the secret store station is handed the migrate caller, and the hosting credential
  stays with the landlord.
- 19: the instance asks the landlord. The app never reaches the instance.
- 23: the credential is read from the placed file at each ask, and the body carries no secret.
- 14, 15 and 33: no instance-specific code, and no new dependency.
- 20 and 32: the landlord's migration settings are set together or not at all, and can only narrow
  (#275). The docs now say so.
- 35: the Warden's stop is unchanged. `BackupsOffTheLoop.finished` covers asks already in flight.

## Standards followed

- Code Brain 3 and 5: no new logging. The runner's existing alert names the error by type only.
- Code Brain 4: nothing is swallowed. The couldn't-check case raises for the work.
- Infra Brain 2 and 591-593, and BWS handling: no secret, `.env` file or token was added. The test
  database URL has no password.
- Low RAM: I ran the touched areas first, then a single full `make check`.
