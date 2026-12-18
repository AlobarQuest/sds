Outcome: done

# B6e: Release runs a member's migrations (D-172), the parts that don't wait on D-173

The merged commit's image exists on the dev Coolify only after a deploy; HQ raised that as D-173 and
had me build steps 1–3 and 5, with no image source.

## What I built

- **Toolchain:** `npm_commands.MIGRATIONS` declares `migrate` → `npm run migrate`, apart from a model's commands.
- **Footprint:** `Migrations` (command pick, migrations folder, databases) on `MakePart.migrations`,
  carried by onboarding's entry, its record body, and the file's `[migrations]` table. Only for an
  app that deploys, on the member's own databases.
- **Make:** `make/statement.py` adds `(DATABASE, name)` for each footprint database when the round
  writes or removes a file in the folder; `launch_calls.made` puts it in the candidate, for a change
  and a dependency update.
- **Verify:** already compared database items with the list; one test added for a lone database off it.
- **Caller:** `identity_and_secrets/landlord_migrate.py`. `POST /v1/migrate` with `{app, resource,
  command, commit, ask_id}`; `200` done with exactly `{resource, ask_id, exit_code}`, `403`
  `not_on_the_list`, else couldn't check. Tested over the stand-in landlord.
- **Release:** still refuses a statement naming a database, as on main; a test shows a migrations-only
  candidate refused by name, and the module text names D-173.

**Waits on D-173:** the landlord's run and its ask-id journal, Release's call before the deploy
(stuck, waiting, alert), and the instance wiring with the caller's timeout.

## Checks

- CI `make check` passed on PR #265 (full suite, end-to-end included). Locally every step but tests passed. Touched areas' tests passed locally (record without the
  database, members_and_directives, make, verify, landlord callers, toolchain, release, checks). The
  record's database tests need `SDS_TEST_DATABASE`; the full suite and end-to-end run in CI.
- `risk`: high-risk (secrets). `/code-review`: 4 nits; 3 fixed, 1 already handled (`rows` reads a
  `ValueError` as unreadable).
- `vendor-review` (Claude, Codex; agy off by configuration): Codex's high, reproduced against
  `origin/main`'s reader: every new onboarding row held `"migrations": null`, an unknown key there,
  so a rollback couldn't read it. Fixed: the key appears only with migrations. Claude's low: below.

## Concerns

- A member onboarded with `[migrations]` before D-173 is built has each migration change refused at
  Release (a raised `NotReleasableError`), and its row isn't readable by the reader before this change.
  Don't onboard with `[migrations]` until Release's part lands.
- A proposal must list each database to migrate, or Verify fails the round; Propose isn't changed to prompt it.

## My calls

- `MIGRATIONS` is its own map, so rule 34's model commands can never include it.
- Migrations sit on the Make part; the app is the Release part's `Deploys.app`, not repeated.
- "Under the path" is `path.startswith(f"{folder}/")`; written and removed files both count.
- The ask sends the command's declared name and the merged commit; done carries any exit code
  0–255, and Release will read non-zero as failed.

## Rules followed

- 5, 6: order unchanged; a candidate with no migration states nothing; Release refuses by name.
- 21: the same ask id is sent again; the contract gives the first reply (`test_rule_21.py`).
- 25: the ask names one app and one database by the landlord's names, no host or credential.
- 30: the reply is checked whole; off-contract is couldn't check, its text kept out (`test_rule_30.py`).
- 27: the statement is in the candidate's fingerprint. 34: a module writes it; the migration command is never a model's.
- 11, 28: `Made` stays the module's; the record only adds. 18, 23: no hosting credential; no output crosses.
- 9, 10, 16, 35, 36, 37: not touched.

## Standards followed

- Code Brain 5, 3: no secret, no output, no new logging. Code Brain 4: one commented re-raise, no swallow.
- Infra Brain 2, 591–593: nothing secret committed; scanner checks pass. Infra Brain 3: no image tag.
- Infra Brain 211: PR to `main`. Lesson 1123: applies to D-173's run, not built here.
- Roads: tests first; Ruff and Pyright pass. Secrets quickstart: no secret or env file touched.
