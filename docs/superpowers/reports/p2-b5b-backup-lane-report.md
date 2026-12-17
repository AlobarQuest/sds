Outcome: done

# B5b: house rule 5, a member is backed up at least nightly (W-619)

## What I built
- **The footprint keeps a member's databases:** onboarding's entry and its file have an optional `databases`, the landlord's names (`footprint.Databases`, `ReadsDatabases`). `MembersOnTheRecord` and `NotStoredYet` read them, and a row kept before this change reads as none.
- **Intake** (`intake/backup_lane.py`, `backup_settings.py`, `backup_texts.py`, `fact_texts.py`): a lane runs once a day at `backup_at` (minutes after midnight, UTC), and again hourly. For each member it reports the fact `BACKUP_DUE`, naming the databases, through the "something happened" door. It reports nothing when:
  - `backups_off_for` names the member;
  - one of the member's backups is open;
  - one already started for this due time.

  A member with no database gets a fact with no kind ("nothing was backed up: the member's footprint names no database"), once a night, and no work. When a member with a database has a last good backup older than a day plus `backup_grace`, the lane raises `BackupMissed`.
- **Propose to Verify:** the kind "a backup of a member's databases" (`BACKUP`). Its version comes from declared text and may touch each database as `ItemKind.DATABASE`. House rule 5 covers it at Decide, as a machine's approval. Make and Verify each record that nothing was needed.
- **Release** (`release/backup.py`): asks the secret store station's backup call (`identity_and_secrets/backup_call.py`) for each approved database, with the ask id `ask_id_of(work, database)`. The reply (time, size, sha256, key) goes in the record. Refused: stuck, with the database and the refusal named. Couldn't check after the tries: the work waits and is alerted past Release's limit.
- **Watch and report** (`watch_and_report/backup.py`): its done line names each database with its time and size, read from Release's replies.
- **Instance:** `Outside` has `databases` and `backups`. `BackupCaller` uses `BACKUP_TIMEOUT` (4800 s, in `landlord_backup.py`). The lane is in `wiring.py`, its three settings are checked at start (now 55 settings), and the runner raises `BACKUP_MISSED`, couldn't check, and refused, keyed per member.

## Checks
- `make check` locally: lint and format passed, then pyright and make were killed for memory on this shared 6 GB machine (other workers' suites running). Run piecewise instead: pyright on `src` and on every touched test directory, 0 errors. All tests outside `tests/end_to_end` passed: 17,127 tests, plus 906 in `tests/checks` (excluding `test_make_check`). The 1,213 that didn't run each need `SDS_TEST_DATABASE`. CI's `make check` is the full proof: CI_PLACEHOLDER
- Tests that need PostgreSQL can't run here: the test roles can't log in over TCP without a password. CI proves them, as on earlier pieces.
- House rule 5 and its neighbours (`members_and_directives`, `instance`, `intake`, `release`, `watch_and_report`, `modules`, `identity_and_secrets`, `record`, `verify`, `landlord`): every test that doesn't need the database passes.
- `code-standards risk`: **high-risk** (the secrets rule matched `backup_call.py`, `landlord_backup.py`, `station.py` and their tests).
- `/code-review` (medium): 2 important findings (lint and types in my tests), both fixed. Of 3 more:
  - `not_yet` wiring: a concern, below.
  - A small grace alerts while a slow backup runs: my call, below.
  - A stuck backup blocks later ones: by design, and the stuck alarm raises it.
- `vendor-review`: Claude and Codex ran; agy is off by configuration. It kept 4 findings, none dropped:
  - **Reproduced and fixed** (tests committed first):
    - a member whose footprint stops naming a database got an hourly missed-night alert forever;
    - a Warden's retry days later made a night's old dump count as fresh (Codex). A good backup now counts from when its work started.
  - **Cited, left as concerns:** the 2 below.

## Concerns
- **The live instance reaches no member yet** (Codex, critical): `outside_parts` gives `not_yet` for `members` and every footprint reader, `databases` included. So house rule 5, like the npm and restart lanes, only reports couldn't check until `MembersOnTheRecord` is joined. Joining it is its own piece.
- **Members onboarded before this change read as having no database** (Codex). Onboarding's entry can't be amended (a differing second entry conflicts), so the record shows "nothing was backed up" each night and no alert. A footprint-amend path (B7's asks) is needed before real members.
- **One backup ask blocks the runner's single loop** for up to `BACKUP_TIMEOUT` per database. During it no other work steps and the Warden's stop isn't read again. A later piece could make the ask asynchronous.
- **Release's time limit vs. long dumps:** several large databases can pass Release's limit while still progressing, which raises an alert.
- **For HQ to fold in:**
  - `dev-coolify-run.md`: add `databases = [...]` to the test member's footprint file, and set the three settings.
  - `landlord-backups.md`: the instance's caller waits 4800 s; the proxy in front of the landlord must allow that.
- **The end-to-end test** (not edited): its member's `databases` reader is `not_yet`, so the lane sends one couldn't-check alert to the fake alert-hub. The test makes no assertion on alerts.

## Calls
- **Timeout derived, not a setting:** the instance can't read the landlord's settings or import its area. `BACKUP_TIMEOUT` is above the landlord's code limits (3600 + 900 + 30). `tests/landlord/backups/test_backup_timeout.py` holds them together.
- **`backup_at` is minutes after midnight, UTC.** `backup_grace` is seconds, 0 to 12 h, and covers a night's backup's run time. The dev value is 7200.
- **Hourly re-check (`CHECK_EVERY`) is a code constant,** not a setting. It is how a failed start retries and how a missed night is noticed.
- **The first run after a start backs up at once** if the day's time has passed and no backup started since.
- **The ask's keys are `{database, ask_id}`,** distinct from a restart's `{resource, ask_id}`, so the station tells them apart.
- **The databases ride the fact as one value**, joined by `", "` (`databases_value`/`databases_in` in `kinds_of_fact`).
- **The reporter is the secret store module,** which holds the backup caller.
- **Each check-name test** (kinds, settings count, reporters) was updated to name the new ones.

## Rules followed
- 1, 2, 7, 8: only house rule 5 approves a backup at Decide; the client's approval isn't involved.
- 31: Decide's entry names house rule 5 as a machine's approval (`test_house_rule_5_the_version_is_the_modules...`).
- 4: the lane's fact enters at Intake through the "something happened" door.
- 5, 6: the stages run one way; each records a line, and Make and Verify say nothing was needed.
- 21: each stage keeps its time limit. The ask id makes a retry dump each database once (tested). The missed-night alert, the hourly retry and couldn't-check alerts mean nothing waits silently.
- 25: Release backs up only the databases the approved version names; nothing is deleted on the instance's side.
- 30: replies are read strictly (`backup_call.read_reply` reuses the landlord contract's own check); the door checks the fact.
- 9, 10, 16, 27: Verify's check is SDS's machine acceptance; there's no candidate to match; replies count only when the module gave them.
- 34, 37: no model; Make makes nothing. 36: nothing is rolled back.
- 11, 28: entries name the secret store module, house rule 5 or the instance, and are only added.
- 12, 18, 23: the landlord dumps with its own access; the instance holds no database or R2 credential, and no secret is in the record.
- 19, 24, 26: unchanged; only the secret store station holds the backup caller.
- 14, 15: everything comes from settings every instance has.
- 20, 32: the three settings are checked at start and refuse by name (`test_backup_settings.py`); `backups_off_for` only narrows.
- 33: no new dependencies. 35: the lane reads the Warden's stop before each member.

## Standards followed
- Code Brain 5: no secret, token or error text is logged or alerted; reasons name error types only.
- Code Brain 4: each catch is commented and turns into a couldn't-check report.
- Code Brain 3: alerts and logs go through the runner's structured JSON path.
- Infra Brain 2, 591–593: no secrets or tokens are committed; the secrets scan is in `make check`.
- Infra Brain 3: no image changes.
- Infra Brain 211: the PR targets `main`.
- Infra Brain lesson 551: unchanged (the landlord's dump).
- Roads (linting, CI gate, testing): `make check`; tests were committed before the code they guard.
- Secrets road: the backup caller holds no credential; the landlord holds it.
