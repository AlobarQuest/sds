Outcome: done

# A release of SDS is tested on a copy, applied in order, and can go back one step

**Built.** Each item was looked for at main first. The migration's check and the instance's start had failing tests before their code.

- `sds-check-record-copy` copies the record, tries the migrations there, says passed, failed, or couldn't check, and drops the copy.
- `sds-migrate-record` makes that same check itself, just before it migrates a record with entries, and applies nothing unless it passed.
- The instance refuses to start on a record that lacks a migration (exit 2), or that it can't read (exit 3, couldn't check). It starts on one a release ahead, and `/health/ready` agrees.
- `src/sds/record/last_release.toml` lists what the last release reads, and a rule 29 test in `make check` holds the code to it. It starts at main's `c02589a3`.
- The landlord already takes the last release's asks, since none has changed. A kept sample for each of its 17 paths now holds that. `asks.py` needed no change.
- `docs/operations/release-of-sds.md`: the order, the commands, the checks by digest, and the way back.

**Checks.** The whole of `make check` ran on the final code in CI's four parts and its other checks, side by side on a busy machine. Every test but one passed there, as did every other check but types, which gave couldn't check when Pyright ran past its 120 seconds. The one test, which measures time (`test_secret_files_check.py`, not touched here), passed when its file was run again alone, and so did the other checks, types included. So no single local run ended with `all checks: passed`. CI's result is in the pull request. `/code-review` gave five findings: four are fixed, and the fifth is the first concern. `code-standards risk`: normal.

## Concerns

- **New values aren't checked.** The list covers kinds and fields, as asked. A new value in a known field, such as a new stage, is a person's to see; the page says so.
- **The page hasn't run on a real server.** A test runs its order and its way back on the kit's made-up server. Its Coolify image change (`PATCH` of `docker_registry_image_tag`) is unproven, but the kit checks the image before it places a secret.
- **Missing from the kit, for a later piece:** it doesn't move a standing part, so a person removes containers and changes images, and the landlord's run ends in an expected stop at `instance`. It doesn't give the owner `CREATEDB` for the step, apply a changed `landlord.compose.yaml` to a standing service, or move the record's own image.
- **The landlord lists one launch image,** its own release's, so it refuses the last instance's launches when that image changes. The page sets the Warden's stop first, so none is asked for. On the way back, the last release's kit lists the last image again.
- **Way back limits:** if a release changes the landlord's mounts or access, the last release's kit refuses it. Nothing checks that an older landlord reads newer landlord state. A release from before this one can't run on a record one migration ahead, so the first release after this should add no migration.
- `server-run.md` isn't mine: it should link to the new page, and it says a changed launch image needs the kit run.
- `src/sds/instance/outside.py`, `web/health.py`, `record/delete_work.py`, `restore.md`, and `CLAUDE.md` have small changes outside the listed files.

## My calls

- No pass is kept: the migrating run makes the check itself, so it can't be stale or claimed.
- The copy is PostgreSQL's own copy of the database, so it's exact. The instance has to be stopped, and the owner's role needs `CREATEDB` for the step.
- Nothing to check (no entry, or no migration) is couldn't check, and the page says to go on.
- "One release ahead" is one migration number ahead, so a release adds one migration at most, which a test holds.
- A record that can't be read stops the start; Docker's restarts retry it.
- A new kind counts as written once code outside the record makes one.

## Rules followed

- 3, 14, 33: nothing changes an instance's code or adds a setting; each part moves by its digest.
- 5, 6, 30: no stage changes; the landlord still checks each ask whole.
- 11: no entry's actor changes, and a migration that changes one fails.
- 15: one page, with its commands. 17: the Warden's first instance goes first, and all end on one version.
- 18, 19, 26: no new access, but `CREATEDB` for the owner during one step, taken back after.
- 21: each command is safe to run again, a left copy is dropped first, and the last release's asks are answered. Tested.
- 23: the password comes on standard input, in no address or log line. Tested.
- 28: the check never writes to the record, and the instance never migrates. Tested.
- 29: the check on a copy, the start, and the last release's list. Tested.
- 35: the page sets the stop first, and only a person clears it.

## Standards followed

- Code Brain 3: each command logs JSON lines on stdout.
- Code Brain 4: each caught exception is logged or raised by name, with its reason in a comment.
- Code Brain 5: no secret, address, or entry's body is logged; errors go by type.
- Infra Brain 6: no migration at build time.
- Infra Brain 591-593: no token in a file; the page reads each secret at a prompt.
- STANDARDS.md: no suppression comment added.
