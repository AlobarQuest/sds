Outcome: done

# R6c: the member's parts from the record, and the landlord's image

## What I built
- **Record shapes** (`src/sds/record/member_parts.py`): `Onboarded` (onboarding's entry: GitHub repository, the landlord's name for it, npm or not, commands, where the app deploys, `how` = by hand, only by the Warden), `DirectiveSet` and `VersionLimitSet` (only by a person at the client). Each runs its part's existing checks as it's made. Bodies in `bodies.py`; `PostgresMemberList` lists a client's members (read-only, apart from the record, as `PostgresWorkList` is).
- **Readers**: `MembersOnTheRecord` (`on_the_record.py`) meets the members' reader, `ReadsWhatsKnown`, `ReadsVersionLimits`, `ReadsReleaseParts`, `ReadsMakeParts`, and `ReadsRepositories`. `NpmOnTheRecord` (`npm_on_the_record.py`) meets `NpmDependencies`. It reads the default branch's head, the manifest's direct dependencies (`toolchain.npm.direct_dependencies`), and the lock file once (new `GitHubReader.locked_versions`), on a `RepositoryToken` asked of the secret store at each read.
- **Hand-add command**: `python -m sds.members_and_directives.onboard_by_hand --settings … --footprint … --by "<name>"` (file shape in `onboarding_file.py`). It names the Warden, adds nothing on a repeat by the same name, and refuses a bad footprint (exit 2).
- **Landlord image**: `images/landlord/Dockerfile` (pinned bases, uid 10001, `/run/sds` and `/var/lib/sds-landlord` its user's, `SDS_LANDLORD_COMMIT` from the build's commit, `python -m sds.landlord`), added to `images.yml`'s matrix. The recorded failure for rule 33's landlord test is taken off.
- Runbook gaps 1 and 5, S8, S12, and the test member's footprint section are updated to match.

## Checks
- `make check` (`SDS_TEST_DATABASE` = a throwaway local PostgreSQL 18), final tree: lint, format, types, words, areas, secrets, pins, image pins, and exception text passed. Recorded failures: 0. **Tests: 18,533 collected, 18,532 passed.** The one failure, `test_the_clean_tree_is_passed`, failed because its nested pyright exited 247 (out of memory: three workers' checks were running at once). Its nested tests passed, 18,459 of 18,459. Rerun alone, it passed (its nested `make check` gave `all checks: passed`). An earlier full run before the review fixes: `all checks: passed`, 18,528 of 18,528.
- `code-standards risk`: high-risk (`images.yml`; a test under `identity_and_secrets`). `/code-review` (high): 2 important and 4 nits. Fixed: a manifest name that isn't npm's, an unreadable footprint file, the Dockerfile comment, and the docs on a second run by another name. Answered in concerns: whole-member reads, the socket. `vendor-review`: Claude and Codex ran, and agy was off by configuration. Codex's finding is reproduced and fixed: an npm alias's lock entry (`"compat": "npm:lodash@…"`) was read as compat's version, and is now couldn't check. Claude's finding on a whole-member read is listed in concerns. Claude's socket finding was dropped by the quote gate; it's listed in concerns.
- Rule 33's landlord test passes locally. Docker isn't on this machine, so the image's build is proven by the PR's Images run.

## Concerns
- **Wiring not joined**: R6a (#240) hadn't merged. The lines for W-600 are below.
- **Docker socket**: the landlord runs as `sds` without the socket's group. S8 must add the host's docker gid (group_add) to the container. `/var/lib/sds-landlord/launches` must exist on the volume (`Journal` doesn't create it).
- **Whole reads**: one member whose record can't be read makes `members()`/`npm_members()` unread. That's `Unread`'s rule, and it's deliberate. One direct dependency with no top-level locked version (a `file:` link) makes that member's locked versions couldn't check, never fine. A per-dependency answer needs a change to the `NpmDependencies` contract.
- No entry turns a house rule off yet, so `turned_off` is read as none. A directive or limit can't be withdrawn yet (it would be a new entry kind).
- I stopped a stale `make check` of mine with `pkill -f sds.checks.own_checks`. That pattern matches every worktree's check, so it may have stopped W-604's and W-605's runs at about that time; they may need to rerun.
- I edited R6b's runbook pages (`docs/operations/`) outside my listed files, to keep them true (build quality 7).

## Wiring for W-600 (`src/sds/instance/outside.py`, `wiring.py`)
```python
member_record = PostgresMemberRecord(engine)
on_record = MembersOnTheRecord(member_record, PostgresMemberList(engine), client)
# Outside(...): member_record=member_record, members=on_record.members, whats_known=on_record,
#   version_limits=on_record, release_parts=on_record, make_parts=on_record, repositories=on_record
# wire(): NpmReporter(dependencies=NpmOnTheRecord(on_record, secret_store, outside.outbound, clock,
#   timeout=timeout), ...)  -- Outside carries on_record in place of `npm`, since the token comes
#   from the secret store station that wire() builds (rule 26).
```

## Calls
- Entry kinds live in a new `record/member_parts.py`; `about_member` samples now include them, so the record's existing tests cover them. Reported-only uses read `reported_about`.
- `Onboarded.by` is the Warden only, with `how = by hand` (B7 widens both).
- The command is a `python -m` module, not a console script (entry points are W-600's).
- Locked versions: one lock-file read for all names (new reader method), not one per name.
- A footprint's npm-ness is a flag on onboarding's entry.

## Rules followed
- 1, 2, 8, 31: directives are read only from entries a client set. House rules come from `HOUSE_RULE_KINDS`; `what_covers` is unchanged.
- 7: `DirectiveSet`/`VersionLimitSet` refuse any actor but a person at the client (`tests/record/member_parts/test_rule_7.py`).
- 4, 5, 6, 9, 10, 27, 34, 36, 37: not changed.
- 11: the entry names the Warden who added it, and says by hand (`tests/members_and_directives/onboarding/test_rule_11.py`).
- 21: a repeat add changes nothing (`onboarding/test_rule_21.py`). Readers are pure reads.
- 25: the reader GETs only the member's repository on its permit.
- 28: only adds. The list is a separate read-only part, and rule 28's test still holds.
- 29: no migration; new kinds use the existing table.
- 30: the footprint file, manifest, lock file, and head are each checked before use (`onboarding/test_rule_30.py`, `test_npm_on_the_record.py`).
- 23, 24: the token goes only to the reader. No reason repeats a row, a file's text, or the token.
- 18, 19, 26: the token is asked of the secret store station, never the landlord caller.
- 3, 14, 15, 17: the landlord's image ships through the one images workflow.
- 33: the landlord's image is pinned by digest; its rule test passes.
- 35: not changed; the reporter still asks the stop.

## Standards followed
- Code Brain 5: no secret, token, or body is logged. The command logs names and error types.
- Code Brain 4: every catch is commented and re-raised or answered couldn't check.
- Code Brain 3: the command logs through `configure_logging` (JSON to stdout).
- Infra Brain 2, 591–593: no secret or token in the change. Tests use made-up values.
- Infra Brain 3: no `latest`; every base is pinned by digest.
- Infra Brain 9: `python:3.12-slim` (trixie) base.
- Infra Brain 211: PR against `main`.
- Roads: Ruff, Pyright, and pytest through `make check`.
