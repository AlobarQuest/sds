# The landlord's backups to R2

How to turn on the landlord's backup ask (D-171, `src/sds/landlord/backups.py`) for a client. Until
both of its settings are set, every backup ask is couldn't check, and nothing is dumped.

## What the landlord does

An instance asks `POST /v1/backup` with `{"resource": "<database name>", "ask_id": "<id>"}`. The
landlord picks the database from that client's own list, checks with Coolify that it's Postgres,
runs `pg_dump --format=custom` in the database's container over Docker's socket (Coolify's Postgres
trusts local connections, so no password is used), writes it to `<state>/dumps/<client>.dump`,
reads it back, removes the file, and puts it into the client's bucket under
`<database name>/<UTC time>.<ask id>.dump`. It then deletes that database's backups older than the
retention, naming each in a log line first.

## Steps for one client

1. In Cloudflare, create an R2 bucket for the client, one bucket for each client. A name is 3 to 63
   lowercase letters, digits, and hyphens.
2. Create an R2 API token scoped to that bucket alone, with Object Read & Write. Note its access key
   id and secret access key. Never paste either into a session, a file in git, or a log.
3. Place the credential in the landlord's container as one file, for the landlord's user alone and
   read-only (mode `0400`, D-168's shape), holding exactly `<access key id>:<secret access key>`
   with no newline. Fetch the two values from the secret store at placing time.
4. Add the client to the buckets file, on the landlord's state volume:

   ```toml
   [clients.<client>]
   bucket = "<bucket name>"
   credential = "<absolute path of the placed file>"
   ```

   A bucket or a credential file given to two clients makes the file unreadable. The file is read
   at each ask, so a new client needs no restart.

## The landlord's settings

| Setting | What it says |
|---|---|
| `SDS_LANDLORD_R2_HOST` | R2's S3 host for the account: `<account id>.r2.cloudflarestorage.com` |
| `SDS_LANDLORD_BACKUP_BUCKETS` | The buckets file's absolute path |
| `SDS_LANDLORD_BACKUP_BYTES` | The most bytes one dump may be; 268435456 (256 MiB) when unset, at most 1 GiB |
| `SDS_LANDLORD_BACKUP_SECONDS` | The time limit on one dump; 900 when unset, at most 3600 |
| `SDS_LANDLORD_BACKUP_RETENTION_DAYS` | How many days a backup is kept; 14 when unset |

The first two are set together or not at all; one without the other refuses the start. Set a
retention that keeps the account inside R2's free tier: the sum of each database's dump size times
its days kept.

## Checking it

Ask a backup of a test database twice with the same ask id: the second reply is the first, and the
bucket holds one object. The reply's `sha256` is the SHA-256 of the stored object. These steps
aren't yet run against R2 (R6, or the R2 gate, runs them).
