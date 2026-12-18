Outcome: done

# B6e: Release runs a member's migrations (D-172): the parts that don't wait on D-173

HQ's answer to my stop point: on the dev Coolify the merged commit's image exists only after a deploy.
That question is raised to the Warden as D-173. Following HQ's answer, I built steps 1–3 and 5, and no image source.

## What I built

- **Toolchain (step 1).** `npm_commands.MIGRATIONS` declares the migration command (`migrate` →
  `npm run migrate`). It is kept apart from a model's commands, so no model pick can name it.
  `migration_command(pick)` reads a pick.
- **Footprint (step 1).** `footprint.Migrations` holds the command pick, the folder in the member that
  holds the migrations, and the databases they run on. It sits on `MakePart.migrations`; `None`
  means no migrations to run. Onboarding's entry, its record body, and the onboarding file's
  `[migrations]` table carry it. It's allowed only for an app that deploys, and only on the
  member's own databases. A row kept before this change reads as having no migrations.
- **Make's statement (step 2).** The new `make/statement.py` module writes a statement from the round's
  write and the footprint. When a written or removed file is in the migrations folder, it adds one
  `(DATABASE, name)` item for each of the footprint's databases. `launch_calls.made` puts the items
  in the candidate. A change and a dependency update both use it. No model writes the statement.
- **Verify (step 3).** This was already on main: `verify/statement.py` compares database items with the
  approved list. I added one test: a lone database item that isn't on the list fails.
- **Caller (step 5).** `identity_and_secrets/landlord_migrate.py` states the contract:
  - **The ask:** `POST /v1/migrate` with `{app, resource, command, commit, ask_id}`.
  - **Replies:** `200` is done, with exactly `{resource, ask_id, exit_code}` and no output.
    `403` is `not_on_the_list`. Anything else is couldn't check.
  - **The caller:** `MigrateCaller`. A `MigrationRun` checks its command, commit, and ask id as it's
    made. Tests run it over the stand-in landlord.
- **Release.** It still refuses a statement that names a database, as on main. A new test shows that
  a candidate stating only migrations is refused by name. The module text says the run waits on
  D-173.

**Waits on D-173:** the landlord's run (`src/sds/landlord/`), its ask-id journal, Release's call
before the deploy (stuck, waiting, and alert handling), and the instance wiring with the caller's
timeout.

## Checks

- Every `make check` step except tests passed: lint, format, types, areas, words, secrets,
  secret files, pins, image pins, exception text, and secret names.
- Tests I touched, run locally: record (non-database), members_and_directives, make, verify,
  identity_and_secrets/landlord, modules/toolchain, release, and checks (without
  `test_make_check`). All passed.
- The record's database tests need `SDS_TEST_DATABASE`, which isn't set here, as earlier reports
  found. I didn't run the full suite or the end-to-end test locally (memory); CI judges them.
- `code-standards risk`: high-risk (secrets: `identity_and_secrets/` files). `/code-review`
  (high): 4 nits. Fixed 3: the run is checked as it's made, tests now cover both of Make's call
  sites, and Release's paragraph is reflowed. The fourth was a `ValueError` from a body: `rows`
  already reads that as unreadable, and a test shows it.
- `vendor-review`: Claude and Codex ran; agy is off by configuration. Codex (high, reproduced
  against `origin/main`'s reader): every new onboarding row held `"migrations": null`, which the
  reader before it refuses as an unknown key, so a rollback couldn't read a member onboarded
  after this change. Fixed: a row holds the key only when the member has migrations, and a test
  covers it; `origin/main`'s reader now reads a new row. Claude (low, cited): the onboarding dead
  end under Concerns.

## Concerns

- A row of a member onboarded with migrations isn't readable by `origin/main`'s reader, so a
  rollback past this change can't read that member. No member has migrations yet.
- Onboarding already accepts `[migrations]`. A member onboarded with it before D-173 is built would
  have every migration-touching change refused at Release, by a raised `NotReleasableError`. That's
  safe, but it's a dead end. Don't onboard with `[migrations]` until Release's part lands.
- A proposal must name each database to migrate on its may-touch list. Otherwise Verify fails the
  round. Propose's model may name `DATABASE` (`REQUEST_KINDS`), but no Propose change here
  prompts it to.

## My calls

- The migration command is declared in its own map (`MIGRATIONS`), not in `DECLARED`, so rule 34's
  model commands can never include it.
- Migrations live on the Make part: Make is the stage that reads them. The app isn't repeated; it's
  the Release part's `Deploys.app`. That's why onboarding requires `deploys`.
- "Under the migrations path" means a file whose path starts with `<folder>/`. A written file and a
  removed one both count.
- The ask sends the command by its declared name, plus the merged commit for the image. The landlord
  maps the name to the command from the same declaration.
- Done carries any exit code from 0 to 255. Release will read a non-zero code as a failed run, as the
  handoff says.

## Rules followed

- 5: Make → Verify → Release order unchanged; nothing returns to Decide.
- 6: A Make candidate with no migration states nothing, and Release refuses by name.
- 21: The caller sends the same ask id again; the contract says a repeated ask id gives the first
  reply and runs nothing again (`test_rule_21.py`).
- 25: The ask names one app and one database by the landlord's names. It sends no host,
  credential, or command text.
- 30: The landlord's reply is checked whole. Anything off the contract is couldn't check, and its
  text stays out of the reason (`test_rule_30.py`).
- 9, 10, 16, 36: Not touched. The acceptance and rollback paths are unchanged.
- 27: The statement is part of the candidate, which the fingerprint covers (`Candidate.encoding`).
- 34: A module writes the statement from the write's files and the footprint. The migration
  command is never a model's (`test_rule_34` additions).
- 11, 28: The `Made` entry is the module's, as before, and the record only adds.
- 37: Not touched.
- 18: The caller holds no hosting credential and sends none.
- 23: The reply carries no output. The exit code alone crosses.
- 35: Not touched. The conveyor's stop still outranks.

## Standards followed

- Code Brain 5: no secret is logged. The reply holds no command output.
- Code Brain 4: no new swallow. One `except` re-raises in the footprint's words, with a comment.
- Code Brain 3: no new logging.
- Infra Brain 2, 591–593: no secrets or tokens committed. The scanner checks pass.
- Infra Brain 3: no image tag added.
- Infra Brain 211: the PR targets `main`.
- Infra Brain lesson 1123: the landlord's run is not built yet. It applies to D-173's build.
- Roads (linting, CI gate, testing strategy): tests came first, and Ruff and Pyright pass.
- Secrets quickstart: nothing touched secrets or env files.
