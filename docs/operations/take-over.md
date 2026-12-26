# Taking over an existing app: the list and the proven backup

How to see what SDS would take over of an app that already runs on its server, and to prove that a
backup of each of its databases restores. The command is `src/sds/landlord/take_over.py`. A person runs
it on the server; no instance can start it.

**The move isn't built yet.** This command changes nothing in the app: it only reads from Coolify and
the database, and the app keeps running as it is. Nothing here puts the app on a client's list, changes
its networks, or asks the client to approve anything. The landlord already
[holds the networks a move's record names](#what-the-landlord-holds-for-a-move), and nothing writes one yet.

`sds-onboard` then proposes what this lists to the client:
[how](onboarding.md#an-onboarding-that-takes-over-an-app-that-already-runs).

It hasn't run against a real server yet. The tests run it against real PostgreSQL, with a fake Coolify,
a fake Docker, and a fake bucket.

## What must exist first

- **The client on the landlord's list**, with a bucket for its backups
  ([The landlord's backups](landlord-backups.md)).
- **The app and its databases running on this server.** Move an app that's on another server by hand
  first.
- **Coolify's token with `read:sensitive`**, which the landlord has. Without it Coolify hides the
  settings' values, and the list can't say which databases they point to.
- **Room on the server** for a second copy of each database, for as long as its proof takes: twice the
  database's size, beside what `SDS_LANDLORD_DISK_FREE_MIB` keeps free. The copy also takes up to 1 CPU
  and 1 GiB of memory, so run it at a quiet time, and not while the nightly backups run: neither
  waits for the other.

## Running it

Find the uuid of the app and of each of its databases in Coolify: it's in the address of each one's page.
On the server, as root:

```sh
docker exec -it <landlord> /app/.venv/bin/python -m sds.landlord.take_over \
  --client <client> --app <the app's uuid> --database <a database's uuid>
```

Give `--database` once for each database, or not at all for an app that has none. Keep `-it`: with it,
Ctrl-C reaches the command, which then removes what it made.

## What it does

1. **It refuses** what SDS doesn't take over, before it backs anything up: an app or database that's
   another client's, or already on this client's list; one with no running container on this server; an
   app that also runs on another server; and a database that isn't PostgreSQL. A container made by an old
   Coolify may not name its app or database: deploy it again, and run this again. When it can't tell where
   the app runs or what engine a database has, it stops there as `couldn't check`.
2. **It writes out the list**, in the line `what a takeover would take`: the app, its repository and
   branch, its domains, its settings by name only, its storage, its networks, and each database with its
   engine, version, and image. `networks` gives the networks its container is on now, `joined`, and the
   ones Coolify puts it on, `hosting`.
   - `other_database_hosts` names each database host the app's settings point to that you didn't give, with
     the names of those settings. Look at each one: nothing backs it up here.
   - A part that couldn't be read says `couldnt_check` and why, in its place.
   - `fingerprint` is the same for as long as the content is.
3. **It backs up each database** into the client's bucket, under the database's uuid, and reads that
   backup back.
4. **It restores the backup** into an empty database in a throwaway container, which runs the database's
   own image, by its digest, on no network. It compares every table's rows with the source's, counted at
   the dump's own moment.
5. **It removes the container and its data**, whatever happened. It names the container before it makes it
   and before it removes it: `proof-` and 32 characters.

## Reading the answer

The last line, `takeover check ended`, holds the answer for everything. Each database's own is in its
line, `a database's backup is judged`, with the tables compared and the rows each had.

| Exit | Answer | What it means |
|---|---|---|
| 0 | `passed` | All of the list was read, and each backup restored with every table's rows. With no database given, `examined` says so |
| 1 | `failed` | `reason` says why: it's refused, and nothing was backed up; or a backup isn't good, because a table differs, what was stored isn't what was read back, or `pg_restore` refused it |
| 3 | `couldn't check` | `reason` names each thing that couldn't be read or run. It's never a pass |

Some answers of `couldn't check` need a decision, and running it again won't change them:

| `reason` says | What to do |
|---|---|
| The database has no tables | Check that it's the right database. Nothing was compared |
| Its server holds databases the backup doesn't | A backup is of the server's default database alone. Find out whether the app uses the others |
| The database hosts its settings point to, with names of settings | Look at those settings in Coolify: each is locked, or names a database in a way SDS doesn't read |
| `pg_restore` exited 1, and its server ran out of disk space or memory, or isn't set up for something | The throwaway server is the database's own image with its default settings, and 1 GiB of memory. A database that needs more, such as an extension loaded at the start, can't be proven here yet |
| What the database says of its tables runs past a number of bytes | It has too many tables to compare here |
| A Compose application's domains aren't read | SDS can't list this app whole yet |

**What a pass doesn't say.** It compares how many rows each table has, not what's in them. The roles in
the copy have no passwords, since a backup of one database holds none. It backs up no storage, such as
uploaded files.

## What's kept

The list, its fingerprint, and each database's proof are kept in the landlord's state, in
`take-overs/<client>.<the app's uuid>.json`. A run that finishes the list and proofs replaces the file. One
that's refused or interrupted leaves it as it was. It goes into the nightly copy of the landlord's state.

`sds-onboard` takes that file as it is. Copy it out, on the server, as root:

```sh
docker exec <landlord> cat "<SDS_LANDLORD_STATE>/take-overs/<client>.<the app's uuid>.json" > <file>
```

It holds no setting's value. Run this command again when the app has changed, or a backup's proof is old: the client
approves the list as it was at this run.

The backup stays in the client's bucket. A later run for the same database deletes the ones older than
`SDS_LANDLORD_BACKUP_RETENTION_DAYS`, naming each first.

## What the landlord holds for a move

A move takes an app and its databases off the hosting's shared network and onto the client's own. Coolify
makes each new container on the shared network alone, so the landlord (`src/sds/landlord/hold_moves.py`) puts
it where the move's record says, each time one starts. **No code writes such a record yet, and none is
written by hand,** so for now the landlord holds nothing and asks Docker nothing for this.

The record is `moves/<client>.<the app's uuid>.json` in the landlord's state, one for each move
(`src/sds/landlord/moves.py`). What's held goes by its state:

| State | The app's containers | Each database's |
|---|---|---|
| `prepared`, `put_back` | Left as they are | Left as they are |
| `moving` | Each new one is taken off the shared network and put on the client's. The ones from before the move are left | On both |
| `moved` | On the client's | On the client's; on both while another move of the same client names it and that app hasn't moved |
| `putting_back` | Left as they are | On both |

- **When.** The landlord listens for each container that starts, and looks at them all every 30 seconds and
  when it starts itself. It never puts a container on the hosting's network.
- **Which.** Only a container that Coolify's label and its own name both say is the app's or the database's, and
  never a preview's.
- **The proxy** finds a moved container once any container starts or stops, so the landlord starts a throwaway
  one after each app's swap, named `probe-launch-` and 32 characters. The reaper removes it a minute or two later.
- **When it fails.** The log line `a move's networks aren't held` gives the reason once, and the heartbeat
  reports a failure until it's mended. `/health/ready` gives `moves_held`, which changes no status: other asks go on.

| `reason` says | What to do |
|---|---|
| `the move's record <name>: …` | The record is damaged, or names what isn't its client's. Nothing is held for that move, so a container that Coolify makes stays on the shared network alone. Don't edit the file: tell the Warden |
| `<container> can't be put on <network>: …` | The landlord tries again by itself. If the network doesn't exist, nothing was taken off its own |
| `<container> has the label of <uuid> and isn't named for it` | It isn't touched. Find out in Coolify whose it is |
| `the proxy can't be made to read Docker again: …` | The landlord tries again by itself. Until then the app may not answer at its address |

## If it's interrupted

Run it again: that's always safe. If it was killed before it could remove its container, the next run
removes it first, and the landlord removes it by itself once it's past its time limit, about two and a half
hours. A dump that was under way ends by itself, at its own time limit at the latest.

Only one runs at a time. A second one says that another is running, and does nothing.
