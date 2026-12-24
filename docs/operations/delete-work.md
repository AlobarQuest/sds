# Deleting one work's rows

The Warden's separate way to delete rows from the record (rule 28):
`src/sds/record/delete_work.py`, which `src/sds/record/work_deletion.py` does the deleting for. No
operational part of SDS can run it, and the instance's own role can't do what it does.

## When the Warden uses it

To wipe a work that should never have been in the record, such as test work before a client's real
work runs (Phase 2's step 6). It deletes the rows of one work: never an entry about a member, and
never another work's rows. A held work is refused until you lift its hold, since its rows
are what keeps SDS from trying the change again (rule 36). Stop the work's lane first, so that the
instance isn't adding to it.

A work deleted this way can come back under the same id. Its launches get new names, because Make
names a launch's work by its id and the time its first entry was added, so the landlord never
answers `410` for the old work's ended launch.

## How to run it

On a machine that reaches the record's database, with the instance's settings file and a file that
holds the record's owner role's password, and nothing else:

```
python -m sds.record.delete_work --settings <settings file> --password-file <file> --work <work id>
```

The password is read from the file, never the command line or the environment, and is in no log
line (rule 23). Remove the file once the command ends.

## What it prints

Every line on stdout is one JSON object. Before it deletes anything, it logs
`the rows the command will delete`, with the work's id (`work`), its first entry's kind and name
(`first_kind`, `first_name`; a request's name is its work's id), how many rows of each kind
(`kinds`), and how many in all (`rows`) (rule 25). Then it asks, on stderr, for the work's id to be
typed back. Anything but exactly that id deletes nothing.

It deletes those rows in one transaction as the owner role: it locks `record.entries`, checks that
the work isn't held and its rows are still the ones shown, turns the guard
(`record.refuse_change`) off for that transaction alone, deletes, turns the guard back on, always, and
checks that it refuses a change. Then, in the same transaction, it adds the entry below. Any other outcome
undoes the whole transaction, so nothing is deleted and no entry is added. After it commits, it checks the
guard again.

## What it leaves in the record

One entry for each deletion, `WorkDeleted`, by the Warden: when the work was deleted (`deleted_at`), and how
many entries went (`entries`). It names nothing of the work, its id included, since an id can hold content, so
keep the id yourself if you'll need it. The entries are under one name for the client, `works deleted: ["<client>"]`,
with the client's name from the settings file. They're the record's own, as its backups are: no page or list shows them
as work, and the runner passes over them. To read them:

```sql
SELECT name AS deleted_at, body->>'entries' AS entries FROM record.entries
 WHERE kind = 'WorkDeleted' ORDER BY number;
```

A work deleted by a release from before SDS wrote this entry has none.

## How to read its answer

The last line, and the exit code:

| Exit | Last line starts with | What it means |
|---|---|---|
| 0 | `passed:` | The rows are deleted, the entry that says so is added, and the guard refuses a change again. |
| 1 | `failed:` | Nothing is deleted: no rows of that work, a wrong id typed, a work that's held (lift its hold first), rows that changed after they were shown, a step that failed, such as the entry not being added (`error` names its type), or a guard that didn't refuse again. Or, rarely, `the rows are deleted, but the guard doesn't refuse a change`: turn it back on by hand at once (`ALTER TABLE record.entries ENABLE ALWAYS TRIGGER refuse_change`). |
| 2 | `the command refuses to start` | Its settings file, or its password file, can't be read. Nothing was asked of the database. |
| 3 | `couldn't check:` | The record's database didn't answer, or it ended the transaction (a lost connection, a lock wait, a shutdown), or whether the work is held can't be read, and nothing is deleted. Run the command again: it shows the rows that are still there, or says it holds none. |
