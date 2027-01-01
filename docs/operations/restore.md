# Restoring a record, a member's database, or the landlord's state

First a client's record, then [a member's database](#proving-a-members-backup), and then
[the landlord's own state](#restoring-the-landlords-state).

How to restore a client's record from its backup in R2, and how to prove that a backup restores
without touching the live record. The command is `src/sds/landlord/restore.py`. A person runs it on the
server; no instance can ask for it. It ran against R2 on the shared server on 2026-12-24
([the results](proofs.md#results-on-the-shared-server)), and the tests run it against real PostgreSQL,
with a fake bucket and no Docker.

It only ever writes to an empty database, in a container that isn't live. It never drops, empties, or
makes one. Before writing anything it refuses:

- **a live container:** the record's, or a member database's, of any client on the landlord's list,
  whichever database in it is named, and by the container's name or its id;
- **a database that holds anything.**

It refuses a live record's container only once the landlord's list
[names the record](landlord-backups.md#what-the-landlord-does). Until then, check the container
yourself. It also can't know the container of a database whose create was left unfinished.

## What must exist first

- **The landlord**, running, with its backups set ([The landlord's backups](landlord-backups.md)): its
  R2 host, its buckets file, and the client's R2 credential in place.
- **A database server to restore into**, running, in a container that isn't live. It runs the PostgreSQL
  version the backup was made on, or a later one. The steps below say which.
- **The two roles** the record names, its owner and the running one, `sds_owner` and `sds_running`
  unless the settings file says otherwise, on that server. The backup holds what each owns and may do,
  and never the roles themselves or their passwords. Without them the restore fails, says so, and undoes
  what it wrote.
- **Space** on the landlord's state volume for the dump.

## Finding the backup

In Cloudflare, open the client's bucket. Each backup of the record is two objects under the record's
name: the dump, `<name>/<UTC time>.<ask id>.dump`, and its manifest, the same with `.manifest.json`. The
dump's whole key is what the command takes. A record's dump with no manifest can't be restored by it.

## Proving a restore, with the live record untouched

On the server, as root:

1. Start a database server for the proof alone, from the image the live record runs, on no network, and
   make the two roles and an empty database in it. The roles have no password and can't sign in:

   ```sh
   docker run --detach --name sds-restore-proof --network none --memory 512m \
     --env POSTGRES_USER=postgres --env POSTGRES_HOST_AUTH_METHOD=trust \
     "$(docker inspect --format '{{.Config.Image}}' <record's uuid>)"
   docker exec sds-restore-proof psql -U postgres -v ON_ERROR_STOP=1 \
     -c 'CREATE ROLE sds_owner NOLOGIN' -c 'CREATE ROLE sds_running NOLOGIN'
   docker exec sds-restore-proof createdb -U postgres -T template0 -O sds_owner sds_restore_proof
   ```

   The server takes a few seconds to start. If a command can't connect, wait, and run that one again.

2. Restore into it:

   ```sh
   docker exec <landlord> /app/.venv/bin/python -m sds.landlord.restore \
     --client <client> --backup <the dump's key> \
     --container sds-restore-proof --database sds_restore_proof
   ```

   A line, `restoring a backup`, says which backup it is, its size and rows, and the container and
   database it goes to. The last line, `restore ended`, holds the answer.

3. Read the answer:

   | Exit | Answer | What it means |
   |---|---|---|
   | 0 | `passed` | Each table has the rows, and the newest row, that the manifest says. The landlord keeps the restore as [the record's last good one](#what-the-landlord-keeps-of-a-restore) |
   | 1 | `failed` | `reason` says why: the container is a live one, the database isn't empty, the dump isn't the one that was stored, `pg_restore` reported an error and what it wrote is undone, or a table differs |
   | 3 | `couldn't check` | `reason` says what couldn't be read or reached, such as the landlord's list. If it says to look at what the database holds, `pg_restore` was killed, or couldn't reach the database or lost it, so nothing says what it left: look before another try |

4. Remove the proof, with everything in it. Read the name twice: this is the one step here that deletes
   anything.

   ```sh
   docker rm --force --volumes sds-restore-proof
   ```

## Proving a member's backup

The same command restores a backup of a member's database, for one on the landlord's list. It's
[step 7 of a client's onboarding](onboard-a-client.md#7-the-first-backup-and-a-restore-of-it), and it leaves
the member's own database alone. These steps aren't yet run on a server; the tests run the restore against
real PostgreSQL.

**It proves less than a record's restore does.** A member's backup has no manifest, so its size and SHA-256
are checked against the reply the landlord kept when it stored it, and no row is counted against the original.
It passes once the whole dump restores and the database holds a table, and `examined` says how many. A database
the app has made no table in yet gives `couldn't check`: restore a later backup, once it has.

1. In the client's bucket, find the newest dump under the landlord's name for the database:
   `<name>/<UTC time>.<ask id>.dump`.
2. Start a server for the proof alone, from the image the member's database runs, with the same first user:

   ```sh
   docker run --detach --name sds-restore-proof --network none --memory 1g \
     --env POSTGRES_USER="$(docker exec <the database's uuid> printenv POSTGRES_USER)" \
     --env POSTGRES_HOST_AUTH_METHOD=trust \
     "$(docker inspect --format '{{.Config.Image}}' <the database's uuid>)"
   ```

3. A dump names roles and doesn't hold them. List the ones the member's database has, make each one that isn't
   there already, and then the empty database:

   ```sh
   docker exec <the database's uuid> sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "\du"'
   docker exec sds-restore-proof sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "CREATE ROLE <role> NOLOGIN"'
   docker exec sds-restore-proof sh -c 'createdb -U "$POSTGRES_USER" -T template0 sds_restore_proof'
   ```

4. [Restore into it](#proving-a-restore-with-the-live-record-untouched), read the answer, and remove the proof,
   as steps 2 to 4 there say.

## What the landlord keeps of a restore

Each restore that passed is kept in the landlord's own state, one for each database, in place of the one before:
the client, the database, the backup's SHA-256, and the time. When it can't be kept, the answer is `couldn't check`,
and `reason` says that the backup itself is good. To print a client's, on the server, as root:

```sh
docker exec <landlord> /app/.venv/bin/python -m sds.landlord.kept_restores --client <client>
```

## Restoring a lost record

Restore beside whatever is there, and swap the names once it passed. Nothing is deleted.

1. **Get the Warden's go-ahead**, [pause the put-back pass](server-run.md#the-put-back-pass), so that it touches
   nothing until the last step, and stop the client's instance and Change Manager in Coolify, so that nothing adds
   to a record that's about to be replaced. On the server, as root, from the repository's root:

   ```sh
   .venv/bin/python deploy/server/put_back.py --pause
   ```

   Go on only once it answers `passed`.
2. **If the database server is gone**, list what still exists
   ([After a loss](landlord-backups.md#after-a-loss-never-repeat-a-create)), and then run the server kit.
   It makes the server, the roles, and a new record with no entries. Stop the instance and Change Manager
   again if it started them.
3. **Take the record off the landlord's list**, if it's there: remove the client's `record` table, and
   nothing else, by [Changing the landlord's list](server-run.md#changing-the-landlords-list). Keep a copy
   of the table. Until this is done the restore refuses the record's container, because the list says it's
   live. Don't run the server kit again until the last step is done.
4. **Make an empty database beside it**, and **restore into it**. Check first that the container is this
   client's: with the record off the list, nothing else does.

   ```sh
   docker exec <record's uuid> sh -c \
     'createdb -U "$POSTGRES_USER" -T template0 -O sds_owner sds_record_restored'
   docker exec <landlord> /app/.venv/bin/python -m sds.landlord.restore \
     --client <client> --backup <the dump's key> \
     --container <record's uuid> --database sds_record_restored
   ```

   Go on only if the answer is `passed`.
5. **Swap the names.** The record that was there is kept, as `sds_record_before`:

   ```sh
   docker exec <record's uuid> sh -c 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -1 \
     -c "ALTER DATABASE sds_record RENAME TO sds_record_before" \
     -c "ALTER DATABASE sds_record_restored RENAME TO sds_record"'
   ```

   Both names change, or neither does (`-1`). If there was no `sds_record`, leave out the first `-c`.
   A rename is refused while anything is connected to the database.
6. **Put the record back on the landlord's list**: the same table, with the uuid of the database server
   it's on now. Until then its backups are refused. A run of the server kit puts it back too
   ([The landlord's backups](landlord-backups.md#what-the-landlord-does)).
7. **If the instance is a later version than the one that wrote the backup**, apply its migrations
   before it starts, as [a release does](release-of-sds.md#2-the-record), from its step 2. An instance
   doesn't start on a record that lacks its migrations.
8. **Set the Warden's stop, start the instance and Change Manager, and resume the put-back pass,** which gives a new
   container its files. The server keeps the stop as it was before the restore, so set it first:

   ```sh
   .venv/bin/python deploy/server/wardens_stop.py stop <client>
   # Start both in Coolify, then:
   .venv/bin/python deploy/server/put_back.py --resume
   ```

   The instance acts on nothing until a person
   [clears the stop](server-run.md#the-wardens-stop).
9. **Tell the Warden what's missing:** everything added after the backup's time. What SDS did in that
   time still happened, such as a release, and the record no longer says so.

## Restoring the landlord's state

How to put back [the landlord's own state](landlord-backups.md#the-landlords-own-state) from its copy in
R2, after its state volume is lost or damaged. The command is `src/sds/landlord/restore_state.py`. It ran
against R2 on the shared server on 2026-12-24, into a scratch volume
([the results](proofs.md#results-on-the-shared-server)).

It writes only into an empty folder. It checks the copy's manifest, the copy's size and SHA-256, and each
file's, before it puts anything in place, and it refuses a path outside the folder. If it stops partway,
it takes away what it wrote.

This is for a landlord whose Coolify still stands. The copy names each resource by Coolify's uuid, so on
a new server with a new Coolify it names nothing that's there: ask the Warden before restoring there.

**What must exist first:** the landlord's bucket, R2's host, and its credential, from the secret store if
the file is gone. In Cloudflare, open the bucket and find the copy, the newest unless it's what is
damaged: the key that ends in `.dump`, with its `.manifest.json` beside it.

On the server, as root:

1. **Pause [the put-back pass](server-run.md#the-put-back-pass),** from the repository's root, and go on only once
   it answers `passed`: `.venv/bin/python deploy/server/put_back.py --pause`. Then **stop the landlord:** the
   service `sds-landlord`, in Coolify. Keep its volumes. Until step 8,
   don't run the server kit, `sds-onboard`, or anything else that asks for a create.
2. **Find its two volumes,** the state's and the placed files':

   ```sh
   docker volume ls --filter name=sds-landlord
   ```

   If the state's is gone, start the service in Coolify once and stop it again, which makes an empty one.
   `<image>` below is the landlord's in the server's settings file, with its digest.
3. **Move aside whatever the state volume still holds.** This copies it to a volume of its own, checks the
   copy, and only then empties the state volume. Read both names twice:

   ```sh
   docker volume create sds-landlord-state-before
   docker run --rm --network none --user 0 --volume <state volume>:/from \
     --volume sds-landlord-state-before:/to --entrypoint sh <image> -c \
     'cp -a /from/. /to/ && diff -r /from /to && find /from -mindepth 1 -delete'
   ```

4. **If the credential's file is gone,** place it again, since the next step needs it before the kit runs. The
   clients' R2 credentials, the GitHub App's key, Coolify's token, and the two heartbeats' addresses were on that volume
   too, and no copy holds them. Step 8 places each one that the settings file gives a Bitwarden ID for. Place any
   other client's credential the same way as this one, at the path the restored buckets file gives, and
   [the landlord's heartbeat's address](server-run.md#the-landlords-health-and-heartbeat) and
   [the running release's](releases.md#the-alert) by their own steps. Run this, paste `<access key id>:<secret access key>`, and press Enter:

   ```sh
   read -rs credential && printf %s "$credential" | docker run --rm -i --network none \
     --volume <placed volume>:/run/sds --entrypoint sh <image> -c \
     'f=$(mktemp -p /run/sds) && cat > "$f" && chmod 400 "$f" && mv -f "$f" /run/sds/landlord-r2'
   unset credential
   ```

5. **Restore:**

   ```sh
   docker run --rm --volume <state volume>:/var/lib/sds-landlord --volume <placed volume>:/run/sds:ro \
     --entrypoint /app/.venv/bin/python <image> -m sds.landlord.restore_state \
     --host <account id>.r2.cloudflarestorage.com --bucket <the landlord's bucket> \
     --credential /run/sds/landlord-r2 --backup <the copy's key> --into /var/lib/sds-landlord
   ```

   A line, `restoring the landlord's state`, says which copy it is, `copied_at`, its time, and how many
   files go in each folder. The last line, `restore of the landlord's state ended`, holds the answer:

   | Exit | Answer | What it means |
   |---|---|---|
   | 0 | `passed` | Every file in the copy is in place, as its manifest says |
   | 1 | `failed` | `reason` says why: the folder isn't empty, or the copy isn't what its manifest names. Nothing is put in place |
   | 3 | `couldn't check` | `reason` says what couldn't be read, reached, or written |

   If it was killed, the folder may hold a part of the copy, and the next run refuses it. Do step 3 again,
   with another name for the volume it copies to, and then this step.
6. **Start the landlord** in Coolify, once any move's record is compared, as the next step says.
7. **Compare the copy with what exists,** as
   [After a loss](landlord-backups.md#after-a-loss-never-repeat-a-create) says. Whatever was made after
   `copied_at`, the landlord doesn't know of: never repeat its create. Nor does it know of a migration
   run after then, and asked again it would run a second time.

   **Compare each takeover's move too.** A copy holds each record in `moves/` as it was at `copied_at`, and the
   landlord [holds what it says](take-over.md#what-the-landlord-holds-for-a-move) as soon as it starts. An old
   state can be wrong for what runs now: one from before a put-back would take the app off its network again. So
   when the line in step 5 gives any file in `launches/moves`, do this before step 6: look at each record's `state`,
   and at the networks its app and databases are on
   (`docker inspect --format '{{.Name}} {{json .NetworkSettings.Networks}}' <container>`), and compare them with
   [what each state holds](take-over.md#what-the-landlord-holds-for-a-move). If they differ, don't start the landlord,
   and ask the Warden. Look too for an app or a database on a client's network that no record names: it was moved after
   `copied_at`, and the next container Coolify makes of it stays on the shared network. If they agree and a record's state
   is `prepared`, `moving`, or `putting_back`, or it's `put_back` with a database still on the client's network, start the landlord, and then finish that move or that put-back by
   [running it again](take-over.md#moving-the-app).

   **And each move to the landlord's build.** For each file in `launches/build-moves`, before step 6, look at which of the
   two applications it names runs, `old` or `new`, and at the uuid in `launches/created` for the same app. In `moved` that's
   the new one, and in `back` the old one. If it's the other way around, the app was moved or taken back after `copied_at`:
   don't start the landlord, and ask the Warden. In `moving` or `going_back`, start it, and then
   [run that command again](move-to-the-landlords-build.md).
8. **Run the server kit,** once the Warden has settled what the comparison found. It puts the landlord
   back on the client's network, and makes a new credential for an instance whose own is newer than the
   copy.
9. **Resume the put-back pass:** `.venv/bin/python deploy/server/put_back.py --resume`.
10. **Check it:** `/health/ready` gives `state_backup` as `passed`, and `kit.py --check` gives
   `record's backups` as `passed`. Keep `sds-landlord-state-before` until the Warden says it can go.
