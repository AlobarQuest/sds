# Restoring a record

How to restore a client's record from its backup in R2, and how to prove that a backup restores
without touching the live record. The command is `src/sds/landlord/restore.py`. A person runs it on the
server; no instance can ask for it. It hasn't yet run against R2 or on a real server: the tests run it
against real PostgreSQL, with a fake bucket and no Docker.

It only ever writes to an empty database. It refuses any other before writing to it, and it never drops,
empties, or makes one.

## What must exist first

- **The landlord**, running, with its backups set ([The landlord's backups](landlord-backups.md)): its
  R2 host, its buckets file, and the client's R2 credential in place.
- **The record's database server**, running: the container of `<client>-record`, which Coolify names by
  the database's uuid. It runs the PostgreSQL version the backup was made on, or a later one.
- **The two roles** the record names, its owner and the running one, `sds_owner` and `sds_running`
  unless the settings file says otherwise. The backup holds what each owns and may do, and never the
  roles themselves or their passwords. [The server kit](server-run.md) makes both, with their passwords
  from the secret store. Without them the restore fails, says so, and undoes what it wrote.
- **Space** on the landlord's state volume for the dump.

To see the roles, on the server, as root:

```sh
docker exec <record's uuid> sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "\du"'
```

## Finding the backup

In Cloudflare, open the client's bucket. Each backup of the record is two objects under the record's
name: the dump, `<name>/<UTC time>.<ask id>.dump`, and its manifest, the same with `.manifest.json`. The
dump's whole key is what the command takes. A dump with no manifest can't be restored by it.

## Proving a restore, with the live record untouched

1. Make an empty database beside the live one, with a name of its own:

   ```sh
   docker exec <record's uuid> sh -c \
     'createdb -U "$POSTGRES_USER" -T template0 -O sds_owner sds_restore_proof'
   ```

2. Restore into it:

   ```sh
   docker exec <landlord> /app/.venv/bin/python -m sds.landlord.restore \
     --client <client> --backup <the dump's key> \
     --container <record's uuid> --database sds_restore_proof
   ```

   A line, `restoring a backup`, says which backup it is, its size and rows, and the container and
   database it goes to. The last line, `restore ended`, holds the answer.

3. Read the answer:

   | Exit | Answer | What it means |
   |---|---|---|
   | 0 | `passed` | Each table has the rows, and the newest row, that the manifest says |
   | 1 | `failed` | `reason` says why: the database isn't empty, the dump isn't the one its manifest names, the restore was undone, or a table differs |
   | 3 | `couldn't check` | `reason` says what couldn't be read or reached. If it says to look at what the database holds, look before another try |

   Check the client and the container against each other before you run it. The landlord doesn't yet
   know which container holds which client's record, so it can't tell when they don't match.

4. Remove the proof. Read the name twice: this is the one step here that deletes anything.

   ```sh
   docker exec <record's uuid> sh -c 'dropdb -U "$POSTGRES_USER" sds_restore_proof'
   ```

## Restoring a lost record

Restore beside whatever is there, and swap the names once it passed. Nothing is deleted.

1. **Get the Warden's go-ahead**, and stop the client's instance and Change Manager in Coolify, so that
   nothing adds to a record that's about to be replaced.
2. **If the database server is gone**, list what still exists
   ([After a loss](landlord-backups.md#after-a-loss-never-repeat-a-create)), and then run the server kit.
   It makes the server, the roles, and a new record with no entries. Stop the instance and Change Manager
   again if it started them.
3. **Make an empty database**, `sds_record_restored`, and **restore into it**, by steps 1 and 2 above
   with that name. Go on only if the answer is `passed`.
4. **Swap the names.** The record that was there is kept, as `sds_record_before`:

   ```sh
   docker exec <record's uuid> sh -c 'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -1 \
     -c "ALTER DATABASE sds_record RENAME TO sds_record_before" \
     -c "ALTER DATABASE sds_record_restored RENAME TO sds_record"'
   ```

   Both names change, or neither does (`-1`). If there was no `sds_record`, leave out the first `-c`.
   A rename is refused while anything is connected to the database.
5. **If the instance is a later version than the one that wrote the backup**, apply its migrations
   before it starts, with `sds-migrate-record`, which is safe to run again
   (`src/sds/instance/migrate_record.py`). An instance whose migrations aren't applied isn't ready.
6. **Start the instance and Change Manager.** The instance acts on nothing until a person clears the
   Warden's stop.
7. **Tell the Warden what's missing:** everything added after the backup's time. What SDS did in that
   time still happened, such as a release, and the record no longer says so.
