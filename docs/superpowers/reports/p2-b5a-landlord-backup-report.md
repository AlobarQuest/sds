Outcome: done

# B5a: the landlord's ask to back up one named database (D-171)

## What I built
- **The ask** `POST /v1/backup` `{resource, ask_id}` (`src/sds/landlord/backups.py`). The database is picked from the asking client's own list. The engine is read from Coolify's `database_type`, and a non-Postgres database is refused `not_postgres`. `timeout <limit> pg_dump --format=custom` runs in the database's container (named by its uuid) through Docker exec, as the container's own user, with no password. Its stdout streams into `<state>/dumps/<client>.dump` (mode 0600) up to the size cap; past the cap the ask is refused `too_large`. The file is read back and removed whatever the answer. The dump goes to the client's bucket under `<db>/<UTC time>.<ask id>.dump`. The reply `{resource, ask_id, time, size, sha256, key}` is then journalled and returned.
- **Repeats (rule 21):** asked again with a stored ask id, the ask gives the first reply and doesn't dump again. Backups take turns per client. A failed ask is retried whole.
- **Retention:** after a good backup, the landlord deletes that database's exact backup keys older than `SDS_LANDLORD_BACKUP_RETENTION_DAYS`, logging each key before its delete. A list or delete that fails is logged and doesn't fail the backup.
- **R2** (`r2.py`): a small SigV4 signer of my own, standard library only, signing in the query string (presigned). It's sent through the outbound guard with `credential=None`, so there's no Authorization header and the secret never leaves the landlord. `x-amz-checksum-sha256` is signed. Put, list (ListObjectsV2, XML via expat), and delete.
- **Settings:** `SDS_LANDLORD_R2_HOST` and `SDS_LANDLORD_BACKUP_BUCKETS` (set both or neither; unset means couldn't check). `SDS_LANDLORD_BACKUP_BYTES`, `_SECONDS`, and `_RETENTION_DAYS` default to 256 MiB, 900 s and 14 days, and are capped by code at 1 GiB, 3600 s and 3650 days. The buckets TOML (client → bucket and credential path) is read at each ask. Each credential is a placed file `<key id>:<secret>`.
- **Caller** `identity_and_secrets/landlord_backup.py` (`BackupCaller`): it checks the whole reply, and anything else is couldn't check. It adds two refusals, `not_postgres` and `too_large`, to `Refusal`.
- **Docs:** new `docs/operations/landlord-backups.md`. The three defaulted settings were added to `dev-coolify-secrets-and-settings.md` and `deploy/dev/landlord.environment.example.toml`, because the dev-kit test requires every setting there.

## Checks
- `make check`: lint, format, types, areas, words, secrets, pins, image pins and exception text all passed, and recorded failures reported 0 failed. Tests (after merging `origin/main`): 19,085 collected and 17,893 passed. Every test that didn't pass needs `SDS_TEST_DATABASE`, which this machine can't serve (as earlier reports found); I confirmed the two end-to-end failures are that case too. CI is the proof.
- 50+ new landlord tests, 35 caller tests, and new Docker and Coolify adapter tests all pass. The signer reproduces AWS's published presigned-URL example signature.
- `code-standards risk`: high-risk (secrets paths), so I ran `/code-review` (nits only) and `vendor-review`.
- **vendor-review:** seats Claude and Codex ran; agy is off by configuration. I reproduced three Codex findings and fixed each with a test committed first:
  - The unescaped `.dump` in `key_time` let retention delete `x.manual-dump`.
  - A frame's declared length was read before the cap was checked.
  - A non-stdout frame was accepted.
  - A related finding was that the time limit ran only between frames; `timeout` inside the container now stops pg_dump.

## Concerns
- **Not confirmed without R2 or a live Coolify (R6 or the R2 gate checks these):**
  - R2 accepting presigned PUT, ListObjectsV2 and DELETE (204), and the signed `x-amz-checksum-sha256` header.
  - Coolify's `GET /api/v1/databases/{uuid}` returning `database_type`.
  - The DB container being named by its uuid.
  - `timeout` being present in the Postgres image.
  - `$POSTGRES_USER` and `$POSTGRES_DB` being set in the container.
- **Retry after a lost upload reply or a failed journal write:** the retry stores a second object under a new key (both seats raised it). Retention removes the extra object in time. The docstring says so.
- **Large listings:** retention reads only the first page of a listing (1,000 keys). Keys sort oldest-first, so this matters only with over 1,000 objects under one prefix.
- **Memory:** a dump is held in memory while it uploads, so peak memory is about the number of clients backing up at once × the cap.
- **Timeouts:** the landlord answers only once the dump is stored, so B5b must build the backup `Asker` with a timeout above the dump and upload limits. The proxy's timeouts must allow that too.
- **Failed dumps:** pg_dump's stderr isn't read, so a failed dump logs only its exit code. The database's logs ask shows why.
- **Runbook (for HQ to fold into `dev-coolify-run.md`):** create one bucket per client and a token scoped to that bucket. Place `<key id>:<secret>` at mode 0400, write the buckets TOML on the state volume, and set the two R2 settings. Steps are in `landlord-backups.md`.
- I edited `deploy/dev/landlord.environment.example.toml` (three lines), which is outside the handoff's listed files; its test requires it.

## Calls
- **Presigned query signing, not header auth:** the outbound guard owns `Authorization` (Bearer only), and `outbound.py` is out of scope.
- **My own SigV4 signer, not a library:** rule 33's pin surface stays nil, and the signer is tested against AWS's published vector.
- **The R2 settings are optional as a pair:** this keeps the dev kit and the end-to-end tests starting. Unset narrows to no backups (rule 32).
- **The buckets file is read at each ask:** it works like the clients list, so a new client needs no restart.
- **Engine from Coolify's `database_type`:** this is the hosting's own fact. The landlord's own records only know "database".
- **Refusals:** `too_large` and `not_postgres` are 403 refusals; every other failure is 503 couldn't check.
- **Journal written only after the upload:** a failed backup is then retried whole, since a re-dump is harmless.

## Rules followed
- 5: no stage flow touched; the ask is outside the flow.
- 6: not applicable; no stage record.
- 9, 10, 27, 36: not applicable; nothing here releases or rolls back.
- 11: each log line names the asking client.
- 12: one bucket and one credential per client; the buckets file refuses sharing either.
- 18: the database comes from the landlord's own list only. Other clients' databases, unknown names and de-listed clients get the one refusal (`test_rule_18`).
- 20: bad backup settings refuse the start, naming each one.
- 21: repeats replay from the journal, concurrent asks dump once, and failures retry whole (`test_rule_21`).
- 23: no credential or dump content reaches a log or reply (`test_rule_23`).
- 25: only exact backup keys of that database are deleted, each logged first (`test_rule_25`).
- 28: journal records are only added.
- 30: Docker, Coolify and R2 replies are checked in the landlord, and the caller checks the whole reply (both `test_rule_30`).
- 32: caps narrow under the code's maximums; unset means no backups (`test_rule_32`).
- 35: not applicable to the landlord.

## Standards followed
- Code Brain 5: no secret, header or body is logged, and reasons name types only.
- Code Brain 4: every catch is commented and logs or returns its reason.
- Code Brain 3: the landlord's JSON log lines go to stdout.
- Infra Brain 2, 591–593: no secrets were committed, and test credentials are made at run time.
- Infra Brain 3 and 9: no images were added.
- Infra Brain 211: the PR targets `main`.
- Roads (lint, ci-gate, testing): ruff and pyright are clean, tests were committed before code, and `make check` is unchanged.
- Infra Brain lesson 551: pg_dump runs through docker exec on the local trust.
- Not covered by a standard: none found. Infra Brain has no backups category.
