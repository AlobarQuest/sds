# The landlord's backups to R2

How to turn on the landlord's backup ask (D-171, `src/sds/landlord/backups.py`) for a client, and the
nightly copy of the landlord's own state. Until both of the settings are set, every backup ask is
couldn't check, nothing is dumped, and the state isn't copied.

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
role = "sds_running"
```

- `name` is the landlord's name for the record, a lowercase DNS label like its other names. It's what the
  ask gives, and what the backups' keys start with.
- `database` is the database's name inside PostgreSQL. The landlord reads it from the list, never from an
  ask.
- `role` is the database role the instance runs as there. The instance may ask for its password to be changed
  ([how an exposed secret is replaced](exposed-secret.md)), and the landlord takes the role from the list,
  never from the ask. A list without it still loads, and that ask couldn't be checked until it's there.
- Neither the name nor the uuid may be anything else's: another resource on the list, another client's
  record, or something the landlord created. The list's `standing` table may use the same name, since it
  gives only the container's limits. A client with no such table has no record to back up, and an
  ask for one is refused like any name not on its list.
- Being a record opens the backup ask and the change of its role's password alone. Every other ask that takes
  a name refuses it.

**How a record gets on the list.** [The server kit](server-run.md) puts it there, in its step
`landlord's list`, as soon as it has made the record's database or found it: `<client>-record`, the uuid
Coolify gives that database, and `record_database` and `record_role` from the settings file. The kit writes the list in that
step alone, so it never writes one without the record. A list from an earlier kit gets it at the next
run, and a record changed by hand is put back to these values. The kit does this for
each client that has a settings file. For any other, a person adds the table with
[the command that changes the list](server-run.md#changing-the-landlords-list).

**When a record is backed up.** The instance asks for it each night
(`src/sds/instance/record_backup_lane.py`), by the name `<client>-record`, made from its
`client_name`, at the time `backup_at` gives, as for its members' backups.

- Every ask of one night has the same ask id, so asking again after a restart or a lost reply gives the
  first backup's reply and dumps nothing more.
- An ask that was refused or couldn't be checked is made again an hour later, and at once after a
  restart. It raises the alert `A report was refused` or `A report couldn't check`, whose message says
  why.
- A good night is one entry in the record, `RecordBackedUp`, with the night, when the dump began, its
  size, its SHA-256, and the instance that asked. No client sees it as work.
- While the Warden's stop is set, nothing is asked and no missed night is raised. A night missed
  meanwhile is asked for once the stop clears.
- An instance asked to end doesn't wait for this ask. The next start asks again.

**When a night is missed.** The alert `The last good backup of an instance's own record is older than a
night` means that an ask has just failed, and that the last good night in the record is over a day and
`backup_grace` old, or there has never been one. A lost disk would lose every approval, directive, and
hold since that night. The other alert beside it says why the ask failed:

| What it says | What to do |
|---|---|
| `not_on_the_list` | Put the record on the landlord's list, as above |
| `not_postgres` | Correct the record's `uuid` on the landlord's list |
| `too_large` | Raise `SDS_LANDLORD_BACKUP_BYTES`, within its limit |
| `not_a_name` | `client_name` isn't a lowercase DNS label of at most 56 characters, so the record has no name to ask by |
| Anything else | Read the landlord's log for the ask, and check the client's bucket and credential with `kit.py --check` |

The instance asks again each hour, and the alert closes once a backup is stored. When the instance can't
read its record, the alert `A report couldn't check` says so, and a missed night stays open.

`kit.py --check` prints the entry a run puts on the list, as `plan`, then answers for these:

| `step` | Passed | Failed | Couldn't check |
|---|---|---|---|
| `record on the landlord's list` | The landlord calls its list good, and the list names the record by the kit's name, its database, and the uuid of a database on the client's instance network | There's no list, it's bad, or it doesn't name the record so | The landlord or Docker didn't answer, or no container has that uuid |
| `record's backups` | The landlord, as it runs now, has a bucket for the client and can read its credential | There's no bucket for the client, or its buckets file or credential isn't there, and `reason` says which | The landlord couldn't be asked, or the buckets file or the credential is there and can't be read |
| `landlord's state's backup` | The last good copy of [the landlord's own state](#the-landlords-own-state) is recent enough | There's no `[landlord]` table, so the state has no backup; or the last good copy is too old, or there's none | The landlord couldn't be asked, or its first copy isn't made yet |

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

## The landlord's own state

The state volume says what the landlord created for each client. The landlord copies it each night, on
its own schedule (`src/sds/landlord/state_copy.py`), into a bucket of its own, apart from any client's.

- **When.** A copy is due from 01:00 UTC. The landlord looks every four minutes, so a copy that failed is
  tried again, and one missed while the landlord was down is made when it starts. It waits its turn with
  the clients' backups, one at a time.
- **What goes in** (`src/sds/landlord/state_files.py`): the client list and its last good copy, the
  credentials' hashes and when each credential was made, the buckets file, the journals of launches, created resources, restarts,
  backups, and migrations, [each database's last good restore](restore.md#what-the-landlord-keeps-of-a-restore), [each takeover's list](take-over.md#whats-kept), [each move's record](take-over.md#what-the-landlord-holds-for-a-move), [each move's to the landlord's build](move-to-the-landlords-build.md), and [the running release's note](releases.md#the-time-limit). Nothing else does. The log line `left out of the state's copy` names each
  other file or folder it found. No secret goes in: not a dump, not a placed file, and not a file that a
  `credential` line names, wherever it is.
- **While things change.** Asks go on during a copy. An app that's being created is in the copy with where
  it's built from, or as a create that's unfinished, or not at all. An app that's being [moved to the
  landlord's build](move-to-the-landlords-build.md), or back, is in it as it was before or after, or as under
  way, and then the same command finishes it. If such a move keeps changing its record while it's read, there's no
  copy, and the next look tries again.
- **Where.** `landlord-state/<UTC time>.<id>.dump`, a tar, and beside it the same with
  `.manifest.json`: the tar's size and SHA-256, and each file's path, size, and SHA-256.
- **How long.** Copies older than 30 days are deleted after a good copy, each named in a log line first.
- **When one is missed.** `/health/ready` gives `state_backup`: `passed`, or `failed` once the last good
  copy is over 27 hours old, or when there's none and the last try failed. Then the heartbeat reports a
  failure too, and clients' asks go on. A buckets file that can't be read, with no copy made before, is
  `failed` too. A run of the server kit waits for the landlord to be ready, so it stops there until the
  copy is mended. The time of the last good copy is kept across a restart. Before the first
  copy it's `couldn't check`.
- **With no `[landlord]` table,** or no buckets file, `state_backup` is `no backup`, and the log says so
  once. Nothing stops for it.

[Restoring the landlord's state](restore.md#restoring-the-landlords-state) says how to put a copy back.

## Steps for the landlord's own state

1. In Cloudflare, create an R2 bucket for the landlord alone, with no client's name in its own.
2. Create an R2 API token scoped to that bucket alone, with Object Read & Write.
3. Store its two halves in Bitwarden, in the landlord's project, and give the kit the bucket and their IDs
   as a client's are, step 3 below, in `[backups.landlord]`. A run places the credential at
   `/run/sds/landlord-r2`, which the restore's steps use. Bitwarden keeps it for a restore: it's in no copy.
4. The same run adds the table to the buckets file, beside the clients':

   ```toml
   [landlord]
   bucket = "<bucket name>"
   credential = "/run/sds/landlord-r2"
   ```

   The buckets file has to be in `/var/lib/sds-landlord`, beside the client list, or the state isn't
   copied. A bucket or a credential file that a client has too is refused, and then the state isn't copied. The
   clients' backups go on. The file is read at each look, so no restart is needed.
5. Within four minutes the log says `the landlord's state is copied`, and `/health/ready` gives
   `state_backup` as `passed`.
6. Write down the bucket's name, R2's host, and where the credential is in the secret store, off the
   server: the buckets file is lost with the volume.

## Steps for one client

1. In Cloudflare, create an R2 bucket for the client, one bucket for each client. A name is 3 to 63
   lowercase letters, digits, and hyphens.
2. Create an R2 API token scoped to that bucket alone, with Object Read & Write. Note its access key
   id and secret access key. Never paste either into a session, a file in git, or a log.
3. Store each value in Bitwarden, in the landlord's project, as a secret of its own, and give the
   [server kit](server-run.md) the bucket and the two IDs in its settings file:

   ```toml
   [backups.client]
   bucket = "<bucket name>"
   access_key_id = "<Bitwarden ID>"
   secret_access_key = "<Bitwarden ID>"
   ```

   A run places the credential at `/run/sds/r2-<client>`, as one file for the landlord's user alone and
   read-only (mode `0400`, D-168's shape), holding exactly `<access key id>:<secret access key>` with no
   newline, and [the put-back pass](server-run.md#the-put-back-pass) puts it back when it's missing. With the
   IDs left out, a person places that file, and nothing puts it back. With no `[backups]`, a person does
   step 4 too.
4. The same run adds the client to the buckets file, on the landlord's state volume, such as
   `/var/lib/sds-landlord/buckets.toml`:

   ```toml
   [clients.<client>]
   bucket = "<bucket name>"
   credential = "/run/sds/r2-<client>"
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
such as `sds-onboard` or the server kit, until each resource that exists is known.

**Restore first:** [Restoring the landlord's state](restore.md#restoring-the-landlords-state). The copy
is as old as its time says, so then compare it with what exists, for each client:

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

A resource in the first two lists and not in the third was made after the copy, and the landlord doesn't
know of it. Never repeat a create for it, and don't delete it: tell the Warden which they are. With no
copy to restore, that's every resource there is.

## Checking it

Ask a backup of a test database twice with the same ask id: the second reply is the first, and the
bucket holds one object. The reply's `sha256` is the SHA-256 of the stored object. That last
check has passed against R2 ([the results](proofs.md#results-on-the-shared-server)); asking twice isn't yet
run against it.

[Where a client's onboarding stands](onboard-a-client.md#where-it-stands) says whether each of a member's
databases has a good backup, and a restore of one.
