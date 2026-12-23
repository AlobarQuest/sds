# Restoring a record

How to restore a client's record from its backup in R2, and how to prove that a backup restores
without touching the live record. The command is `src/sds/landlord/restore.py`. A person runs it on the
server; no instance can ask for it. It hasn't yet run against R2 or on a real server: the tests run it
against real PostgreSQL, with a fake bucket and no Docker.

It only ever writes to an empty database, in a container that isn't live. It never drops, empties, or
makes one. Before writing anything it refuses:

- **a live container:** the record's, or a member database's, of any client on the landlord's list,
  whichever database in it is named, and by the container's name or its id;
- **a database that holds anything.**

It refuses a live record's container only once the landlord's list
[names the record](landlord-backups.md#what-the-landlord-does). Until then, and after
any run of the server kit that took that table off, check the container yourself. It also can't know the
container of a database whose create was left unfinished.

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
dump's whole key is what the command takes. A dump with no manifest can't be restored by it.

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
   | 0 | `passed` | Each table has the rows, and the newest row, that the manifest says |
   | 1 | `failed` | `reason` says why: the container is a live one, the database isn't empty, the dump isn't the one its manifest names, `pg_restore` reported an error and what it wrote is undone, or a table differs |
   | 3 | `couldn't check` | `reason` says what couldn't be read or reached, such as the landlord's list. If it says to look at what the database holds, `pg_restore` was killed, or couldn't reach the database or lost it, so nothing says what it left: look before another try |

4. Remove the proof, with everything in it. Read the name twice: this is the one step here that deletes
   anything.

   ```sh
   docker rm --force --volumes sds-restore-proof
   ```

## Restoring a lost record

Restore beside whatever is there, and swap the names once it passed. Nothing is deleted.

1. **Get the Warden's go-ahead**, and stop the client's instance and Change Manager in Coolify, so that
   nothing adds to a record that's about to be replaced.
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
   it's on now. Until then its backups are refused. A later run of the server kit can take it off again
   ([The landlord's backups](landlord-backups.md#what-the-landlord-does)).
7. **If the instance is a later version than the one that wrote the backup**, apply its migrations
   before it starts, with `sds-migrate-record`, which is safe to run again
   (`src/sds/instance/migrate_record.py`). An instance whose migrations aren't applied isn't ready.
8. **Start the instance and Change Manager.** The instance acts on nothing until a person clears the
   Warden's stop.
9. **Tell the Warden what's missing:** everything added after the backup's time. What SDS did in that
   time still happened, such as a release, and the record no longer says so.
