# The landlord's backups to R2

How to turn on the landlord's backup ask (D-171, `src/sds/landlord/backups.py`) for a client. Until
both of its settings are set, every backup ask is couldn't check, and nothing is dumped.

## What the landlord does

An instance asks `POST /v1/backup` with `{"resource": "<database name>", "ask_id": "<id>"}`. The
landlord picks the database from that client's own list, checks with Coolify that it's Postgres,
runs `pg_dump --format=custom` in the database's container over Docker's socket (Coolify's Postgres
trusts local connections, so no password is used), and writes it to a file with no name in
`<state>/dumps`, which is gone once it's closed. It puts the dump into the client's bucket from that
file, a piece at a time, under `<database name>/<UTC time>.<ask id>.dump`. It then deletes that
database's backups older than the retention, naming each in a log line first.

A dump past the size cap is refused, `too_large`. It's stopped in the database's container first, so
it isn't still running there when the next backup starts.

One backup runs at a time across every client. One that can't start within two minutes is couldn't
check, with `another backup is running; ask again` in the log. Asking again with the same ask id is
always safe: a stored backup gives its first reply, and one that wasn't stored is tried whole.

**A client's record** is backed up by the same ask, with the landlord's name for the record as its
`resource`, and only for that client. The landlord's list names it, in a table of its own:

```toml
[clients.<client>.record]
name = "<client>-record"
uuid = "<the uuid of the record's database in Coolify>"
database = "sds_record"
```

- `name` is the landlord's name for the record, a lowercase DNS label like its other names. It's what the
  ask gives, and what the backups' keys start with.
- `database` is the database's name inside PostgreSQL. The landlord reads it from the list, never from an
  ask.
- Neither the name nor the uuid may be anything else's: another resource on the list, another client's
  record, or something the landlord created. The list's `standing` table may use the same name, since it
  gives only the container's limits. A client with no such table has no record to back up, and an
  ask for one is refused like any name not on its list.
- Being a record opens the backup ask alone. Every other ask that takes a name refuses it.

**How a record gets on the list.** [The server kit](server-run.md) puts it there, in its step
`landlord's list`, as soon as it has made the record's database or found it: `<client>-record`, the uuid
Coolify gives that database, and `record_database` from the settings file. The kit writes the list in that
step alone, so it never writes one without the record. A list from an earlier kit gets it at the next
run, and a record changed by hand is put back to these values. For a client the kit doesn't serve, a
person adds the table with
[the command that changes the list](server-run.md#changing-the-landlords-list). Nothing asks for a
record's backup on a schedule yet.

`kit.py --check` prints the entry a run puts on the list, as `plan`, then answers for two things:

| `step` | Passed | Failed | Couldn't check |
|---|---|---|---|
| `record on the landlord's list` | The landlord calls its list good, and the list names the record by the kit's name, its database, and the uuid of a database on the client's instance network | There's no list, it's bad, or it doesn't name the record so | The landlord or Docker didn't answer, or no container has that uuid |
| `record's backups` | The landlord, as it runs now, has a bucket for the client and can read its credential | There's no bucket for the client, or its buckets file or credential isn't there, and `reason` says which | The landlord couldn't be asked, or the buckets file or the credential is there and can't be read |

A run ends with `record's backups` too. With no bucket for the client, it does everything else, says
`<client>-record can't be backed up`, and exits 4, a person's step, at every run until
[the client has one](#steps-for-one-client). When the buckets file or the credential is there and can't
be read, it exits 3, couldn't check, and `reason` names the one to mend.

**What a clash answers.** A clash is a record whose name or uuid is also something else's.

- The command that changes the list refuses a new list with one: `failed`, nothing changed, and
  `problems` names the key, such as `clients.<client>.record.uuid`, and what else holds it. The kit puts the
  list in place by that command, so its run stops there with the same words.
- One that's there anyway, such as after an older copy of the landlord's own records is put back, makes
  `/health/ready` 503 with `list` `failed`. Each ask of a client in the clash is 503, couldn't check, and
  the log line's `reason` names both keys. The other clients' asks go on. So it is for anything else on
  the list that's held twice.
- When the list in place is bad and the last good one has no clash, the last good one is in use, for every
  client.

To mend one, find which of the two is wrong, and correct the list with the command. Don't delete the
landlord's record of something that still stands.

A record's backup has a manifest beside it, `<name>/<UTC time>.<ask id>.manifest.json`: the dump's size
and SHA-256, and each table's row count and newest row's key and time, all from the dump's own moment.
Its backups are kept 30 days, whatever the retention setting says. [Restoring a record](restore.md) says
how to restore one.

## Steps for one client

1. In Cloudflare, create an R2 bucket for the client, one bucket for each client. A name is 3 to 63
   lowercase letters, digits, and hyphens.
2. Create an R2 API token scoped to that bucket alone, with Object Read & Write. Note its access key
   id and secret access key. Never paste either into a session, a file in git, or a log.
3. Place the credential in the landlord's container as one file, for the landlord's user alone and
   read-only (mode `0400`, D-168's shape), holding exactly `<access key id>:<secret access key>`
   with no newline. Fetch the two values from the secret store at placing time.
4. Add the client to the buckets file, on the landlord's state volume, such as
   `/var/lib/sds-landlord/buckets.toml`:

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
| `SDS_LANDLORD_BACKUP_RETENTION_DAYS` | How many days a member's backup is kept; 14 when unset. A record's is kept 30 days |

The first two are set together or not at all; one without the other refuses the start. On a server the kit
set up, they go in the settings file's `[landlord]`, and a run of the kit starts the landlord on them. Set a
retention that keeps the account inside R2's free tier: the sum of each database's dump size times
its days kept.

## After a loss: never repeat a create

The landlord's journal, on its state volume, says what it created for each client. If the journal is
lost, or an older one is put back, the landlord doesn't know of a resource that still stands in
Coolify. A create asked again then makes a second one, with an empty database or a second app beside
the real one. So after any loss of the landlord's state, ask for no create, and run nothing that does,
such as `sds-onboard`, until each resource that exists is known.

List what exists first, for each client:

1. **In Coolify**, open the client's project, `sds-<client>`, and its environment. It lists each
   application and database with its name; the uuid is the last part of its page's address.
2. **On the server**, as root, `docker ps --all --format '{{.Names}}\t{{.Image}}\t{{.Status}}'` lists
   each container. Coolify names a database's container by its uuid, and starts an application's with
   its uuid.
3. **In the journal**, if there is one,
   `docker exec <landlord> sh -c 'head -n 99 /var/lib/sds-landlord/created/*.json'` prints each
   resource the landlord knows of, with its uuid. Each file is named `<client>.<resource>.json`, or
   `<resource>.json` when an earlier version wrote it. An earlier version can't read the first form:
   before going back to one, rename each such file to `<resource>.json`.

A resource in the first two lists and not in the third is one the landlord has forgotten. Don't delete
it, and don't ask for it again: tell the Warden which they are. Putting the landlord's own state back
isn't built yet.

## Checking it

Ask a backup of a test database twice with the same ask id: the second reply is the first, and the
bucket holds one object. The reply's `sha256` is the SHA-256 of the stored object. These steps
aren't yet run against R2 (R6, or the R2 gate, runs them).
