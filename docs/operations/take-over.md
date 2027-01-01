# Taking over an existing app: the list, the proven backup, the move, and the way back

How to see what SDS would take over of an app that already runs on its server, and to prove that a
backup of each of its databases restores; then how to [move it](#moving-the-app) onto its client's own network, and
how to [put it back](#putting-the-app-back). The first command is `src/sds/landlord/take_over.py`. A person runs it on
the server; no instance can start it.

**The first command changes nothing in the app:** it only reads from Coolify and the database, and the app keeps
running as it is. The move is a command of its own, for after the client has approved the list.

A takeover is a part of [onboarding a client](onboard-a-client.md), which says what comes before it and after it.

## The whole path, in order

| | What | Where |
|---|---|---|
| 1 | List the app and prove its backups | [Running it](#running-it), on the server |
| 2 | Propose the takeover to the client | [`sds-onboard` with the list](onboarding.md#an-onboarding-that-takes-over-an-app-that-already-runs), in the instance's container |
| 3 | The client approves it | Change Manager |
| 4 | Get the approval file | The same `sds-onboard` command again: [how](#the-approval-file) |
| 5 | Move the app | [`move_app move`](#running-the-move), on the server, until it passes |
| 6 | Print the move | [`move_app show`](#showing-the-move), on the server |
| 7 | Onboard the member | `sds-onboard` again, with `--moved`: [how](#onboarding-the-moved-app), within an hour of 6 |
| 8 | Have the landlord build the app | [`move_build move`](move-to-the-landlords-build.md), on the server. Never before 7, which goes by the app's uuid: this gives it another |

**From 4 to 7, change nothing** in the member's file, in the list, or in Coolify: the move is of that one approval.
Keep the copy of the list that the client approved, and give `sds-onboard` that one each time. When a backup wasn't
proven in it, prove it again before the move, which refuses until then. That replaces the landlord's list, and the new
one, given to `sds-onboard`, would be proposed to the client again.
Before 7, the app can be [put back](#putting-the-app-back). After it, it can't.

The path up to 7 has run once on the shared server, on 2026-12-27, with a test client's app and database:
[the results](proofs.md#results-on-the-shared-server). The tests run it against real PostgreSQL, with a fake
Coolify, a fake Docker, and a fake bucket.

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

## Moving the app

The move takes the app and its databases off the hosting's shared network and onto the client's own, where they run.
It deploys the very commit that runs now. No database and no volume is created, copied, or deleted. The command is
`src/sds/landlord/move_app.py`. The Warden runs it on the server; no instance can start it.

The move and the put-back have run on the shared server: [the results](proofs.md#results-on-the-shared-server). Two
answers are shown by the tests alone, against a fake Coolify and a fake Docker: the refusal of another client's app, and
the put-back of an app that came up unhealthy.

### Before it

1. **[Run the list and the proofs](#running-it)** until they pass, and have the client approve that list. Run them
   again if the app has changed since: the move refuses then.
2. **Put the client's part on the landlord's list** ([how](server-run.md#changing-the-landlords-list)): its hosting,
   its share, the app's repository, and each of the app's domains among its public names for apps. Don't add the app or
   its databases: the move records them itself.
3. **Set a CPU limit and a memory limit** in Coolify for the app and for each database, and deploy or restart each
   one, so that it runs with them. They count toward the client's share.
4. **Find out who else uses each database.** The command refuses when anything but the app is connected at that
   moment, or when a container on the shared network is told the database's uuid. It can't see a job that connects once
   a night, or a person's own tool. Ask whoever runs the app, look in Coolify for scheduled tasks, and look again at a
   busy time:

   ```sh
   docker exec <the database's uuid> sh -c 'psql -U "$POSTGRES_USER" -d postgres \
     -c "SELECT client_addr, usename, application_name, datname, backend_start FROM pg_stat_activity
         WHERE client_addr IS NOT NULL"'
   ```

   Whatever uses it from the shared network, or through the server's own address, stops reaching it once it has moved.
   The command also misses a public name that leads to this server but isn't on the landlord's list or in a label of
   the proxy's, such as one that the proxy serves from a file of its own or by a pattern, or a DNS service's name with the
   server's address in it. The firewall refuses a call to such a name once the app has moved. It misses a setting that
   the app reads from a mounted file, and a public IPv6 address too: a client's network has no IPv6. Look for each.
5. **Check that the app reaches its databases by IPv4.** The move reads only IPv4 addresses among a database's
   connections. With one by IPv6, it says that `the database gives a client's address that can't be read`, and doesn't
   move the app. Coolify's shared network can offer both kinds, and the app's own software picks one. Run the query in 4
   while the app is in use: a `client_addr` with a colon in it is IPv6. Have the app prefer IPv4, deploy it, and look
   again. For Node.js, that's the setting `NODE_OPTIONS=--dns-result-order=ipv4first`. It's a change to the app, so do
   it before the list is made.
6. **Check that the client's instance runs, and that the [Warden's stop](server-run.md#the-wardens-stop) of the client
   is clear.**

### The approval file

Once the client has approved, run the very `sds-onboard` command that proposed the takeover again, with the same two
files. It changes nothing, and exits 5. The first of its two lines is the approval, and the second is its log line,
whose `next` says what to run. Keep both, and take the first only when it says `exit 5`:

```sh
docker exec <client>-instance /app/.venv/bin/sds-onboard --settings /etc/sds/settings.toml \
  --footprint <file> --take-over <the landlord's list> --by "<the Warden's name>" > <what it said>
echo "exit $?"; cat <what it said>
head -n 1 <what it said> > <the approval>
```

Don't write or edit it by hand. It's one JSON object with just these keys. With another exit there's only a log line,
whose `reason` says why there's no approval, and the move refuses that:

```json
{
  "client": "<client>",
  "list_fingerprint": "<the kept list's fingerprint>",
  "proposal_fingerprint": "<the fingerprint of the onboarding the client approved>",
  "app": {"name": "<the landlord's name for it>", "uuid": "<its uuid>"},
  "databases": [{"name": "<the landlord's name for it>", "uuid": "<its uuid>"}]
}
```

### Running the move

On the server, as root:

```sh
docker exec -i <landlord> /app/.venv/bin/python -m sds.landlord.move_app move < <the approval>
```

Use `-i` alone. Ctrl-C then ends only what you see, and the move goes on: a second run says that another one is
running until it ends.

1. **It checks everything**, and refuses before it changes anything, with every reason at once.
2. **It says what it will do**, in the line `what the move will do`: the app, its commit, its databases, both
   networks, and the names it records for the client.
3. **It writes `prepared`**, then records the app and its databases as the client's, with their limits.
4. **It writes `moving`**, and waits until the landlord has put each database on both networks.
5. **It deploys the commit that runs**, pinned. The old container serves until the new one is healthy. The landlord puts
   the new one on the client's network as it starts.
6. **It waits** until that one is the only one, is healthy, and is on the client's network alone, until the app
   answers at its own address, and until nothing but the app uses its databases.
7. **It writes `moved`**, waits until the databases have left the shared network, and looks at the app once more.

The last line, `takeover move ended`, holds the answer:

| Exit | Answer | What it means |
|---|---|---|
| 0 | `passed` | The app and its databases are on the client's network alone. The app stays pinned to its commit |
| 1 | `failed` | `reason` starts with `refused, and nothing is changed`, or with `it isn't done`: the Warden's stop is set, or the new app didn't come up. The old one still runs then |
| 3 | `couldn't check` | `reason` says what couldn't be read or didn't happen in time |

**Run it again** with the same approval after anything but a refusal: that's always safe. It goes on from the state it
left, and never deploys another commit. Before it deploys, it makes its checks again: one that fails now holds it, with
`it isn't done` and the reason. Look at a deployment that failed in Coolify first. To give up instead,
[put the app back](#putting-the-app-back).

**The Warden's stop** holds it before it starts, before the deployment, and before it writes `moved`. A stop that can't
be read counts as set. The app keeps running beside its databases meanwhile, and the landlord goes on holding their
networks. Once the stop is cleared, run it again.

### Showing the move

Once the move has passed, print its record, on the server, as root:

```sh
docker exec <landlord> /app/.venv/bin/python -m sds.landlord.move_app show \
  --client <client> --app <the app's uuid> > <what it said>
echo "exit $?"; cat <what it said>
head -n 1 <what it said> > <the move>
```

It only reads. The first line is one JSON object: the client, the move's `state`, both fingerprints, the app's and each
database's name and uuid, and `printed_at`. The last line gives the answer:

| Exit | Answer | What it means |
|---|---|---|
| 0 | `passed` | It's printed, whatever its state is. Only `moved` lets the member be onboarded |
| 1 | `failed` | No move of the app is recorded for the client. Nothing is printed but this line |
| 3 | `couldn't check` | The record is damaged, or can't be read. Nothing is printed but this line |

### Onboarding the moved app

Within an hour, put that file in the instance's container, and run the same `sds-onboard` command once more with it:

```sh
docker exec <client>-instance /app/.venv/bin/sds-onboard --settings /etc/sds/settings.toml \
  --footprint <file> --take-over <the landlord's list> --moved <the move> --by "<the Warden's name>"
```

It asks the landlord to create nothing, and records the member as onboarded. The features the client approved are on.
Run it again if it was stopped: that's always safe. If the hour is over, print the move again.

| `reason` says, with exit 2 | What to do |
|---|---|
| `it doesn't say the app is moved` | Look at `state` in the file. Finish the move, or its put-back |
| `it's printed more than an hour ago` | [Print it again](#showing-the-move) |
| `its … fingerprint isn't the one the client approved`, `its app isn't …`, `its databases aren't …`, `it's another client's` | It's the file of another move, or the app was moved for another approval. Print the right one. If the app was moved for an approval that no longer counts, [put it back](#putting-the-app-back), and go on from step 4 |
| `it's printed after this run began` | The server's clock changed. Print it again |
| `the file of the app's move is refused` | It isn't what `show` printed. Look at the file: it may hold the log line that says why |
| `this run's files aren't the ones they approved` | Give it the member's file and the list as they were when the client approved |
| `another one was proposed after it` | Only the takeover proposed last can be moved. Have the client answer that one. If the app has moved already, put it back first |

**Once a moved app is onboarded, its instance mustn't go back to a release from before this one.** The older code
doesn't know that the app and its databases are the member's. The next `sds-onboard` for the member would propose
turning Deploy off, and Backups too when it isn't given the list.

### What it refuses, and what to do

This is what `move` refuses.

Each is found before anything changes. Deploy or restart in Coolify only while nothing is being moved. A change in
Coolify can change the list: run the list and proofs again, and have the client approve it again.

| `reason` says | What to do |
|---|---|
| `no list is kept`, `the list kept didn't pass whole`, `no backup of … is proven good` | [Run the list and the proofs](#running-it) until they pass |
| `the list kept isn't the one approved`, `what runs now isn't what the approved list says`, `a part of the list couldn't be read` | Run the list and proofs again, and have the client approve the new list |
| `… has no CPU limit or no memory limit` | Set both in Coolify, and deploy or restart it |
| `… runs with other limits than the hosting gives it` | Deploy or restart it in Coolify |
| `… has other limits than when the move began` | Set them back in Coolify, and restart it. To move it with new limits, [put the app back](#putting-the-app-back) and start again |
| `… take more than the client's share has left` | Lower the limits, or ask the Warden about the share |
| `the app's health check is off`, `the app isn't healthy now` | Turn the health check on in Coolify, deploy, and wait until it's healthy |
| `the app has previews on`, `a push deploys the app` | Turn it off in Coolify |
| `… has a fixed name`, `… a fixed address`, `… other names on its network` | Take the container name, the `--ip` option, or the network aliases out in Coolify, and deploy. If something else uses that name, it has to stop first |
| `the app is given host entries of its own` | Take the `--add-host` option out in Coolify, and deploy. The app has to reach that host another way first |
| `… publishes a port of the server's`, `the database … is public` | Take it out in Coolify, once nothing uses it |
| `the app isn't on one shared network alone`, `… isn't on the app's shared network alone` | Take the container off the other network, once nothing there needs it |
| `the app isn't on a network the hosting shares` | It's on a client's network already. Ask the Warden |
| `… has to be deployed again, so that its container names it` | Deploy it in Coolify |
| `the app has … running containers` | Wait for the deployment to end, or find out in Coolify which one is left over |
| `a deployment of the app is under way` | Wait until it ends |
| `the app's image doesn't say the one full commit it runs` | Deploy it from its repository. An app Coolify doesn't build from a commit can't be moved |
| `the commit the app runs isn't on its branch` | Deploy a commit that is |
| `the app's repository isn't on the client's list`, `one of the app's domains isn't among the client's public names` | Check that it's the client's, and add it to the landlord's list |
| `settings that name a private service it couldn't reach` | The app uses another container on the shared network, or a private or link-local address, IPv4 or IPv6, that it couldn't reach once it has moved. It needs another way first |
| `settings that name this server's own public names` | The firewall refuses those calls from the client's network. Find out what each setting is for: one the app only prints still refuses |
| `settings that name this server's own address` | The firewall refuses every port of the server's own address from the client's network, a database's or another service's among them. Give the app another way to the service first, or take the setting out if nothing uses it |
| `settings that name a database the approval doesn't`, `settings whose database couldn't be told`, `settings whose value the hosting hides` | Look at each one in Coolify. Give each database of the app's to the list, or unlock the setting |
| `the database … has another user connected`, `the database … is in the settings of …` | Find out what it is. It has to stop using the database, or the app can't be moved |
| `… is another client's`, `… is on this client's list already`, `the name … is taken` | Give another name, or ask the Warden whose it is. If a put-back was stopped before it ended, run it again |
| `another move is under way`, `another move names the app or a database` | Finish that move, or its put-back. If it's one that was put back, its record still counts: tell the Warden |
| `a move's record is damaged` | Don't edit it. Tell the Warden |
| `the app runs another commit than when the move began`, `the app runs another commit than the move's`, `its move is under way for another approval` | [Put the app back](#putting-the-app-back), and start again |
| `its put-back is under way` | Run the put-back until it passes |
| `the app has a move to the landlord's build` | The app was moved already, and [went on from there](move-to-the-landlords-build.md) |
| `its own address couldn't be checked` | The app has to answer over HTTPS at each of its domains, or redirect to the same path at another of them that does. A redirect elsewhere refuses |
| `… couldn't be checked: …` | A check that can't tell refuses. The rest of the reason says what couldn't be read. `Docker doesn't say the container's names on a network` can be about any container on the shared network: run it again, and tell the Warden if it stays |

## Putting the app back

This takes the app and its databases back to the shared network, as they were. **It's for before the client's member is
onboarded to the app.** After that, an instance deploys the app and backs its databases up by the landlord's names for
them, which a put-back removes. What was written to the databases since the move stays: nothing here restores one.

**The command can't see whether the member is onboarded, so find out first.** Run `sds-onboard` with the member's file
and the list, as for [the approval file](#the-approval-file). With exit 5, or when `reason` says
`another one was proposed after it`, the member isn't onboarded to the app. With any other answer, don't put the app
back until you know why. Then say so with `--not-onboarded`: without it, the command
refuses and changes nothing, and that's so each time you run it again. From then on, don't give `sds-onboard` a file of
the move that was printed before the put-back: delete it.

On the server, as root:

```sh
docker exec -it <landlord> /app/.venv/bin/python -m sds.landlord.move_app put-back \
  --client <client> --app <the app's uuid> --not-onboarded
```

It works from any state, and when the new app is unhealthy or never came up.

1. **It says what it will do**, in the line `what the put-back will do`.
2. **It writes `putting_back`**, and puts each database on the shared network too.
3. **It deploys the same commit**, unless the app stands well on the shared network already. It waits until the app is
   healthy there and answers at its own address. It never deploys over another commit: with `someone deployed another
   commit than the move's`, deploy the commit the app should run in Coolify, and run the put-back again.
4. **It sets the pin in Coolify** to what it was before the move.
5. **It writes `put_back`.** Only then does it take the databases off the client's network, and remove the landlord's
   records of the app and its databases, naming each first. The record says `put_back` from the start of this step, so
   it's done only when the command says `passed`: run it again if it didn't.

A move that got no further than `prepared` left the app alone, so its put-back does too: it goes straight to 5.

The answers and exit codes are the move's, and so is running it again. `failed` with `no move of the app is recorded`
means there's nothing to put back. `the app has a move to the landlord's build` means that the landlord builds it, or
that its move there isn't done: [take it back](move-to-the-landlords-build.md#the-way-back) first. `an app is never put back once its member is onboarded` means that `--not-onboarded`
wasn't given. The Warden's stop holds its deployment. If the app doesn't come up on the shared
network either, the databases stay on both networks. Mend the app in Coolify at the same commit, and run it again.

An app that's been put back can be moved again.

## What the landlord holds for a move

A move takes an app and its databases off the hosting's shared network and onto the client's own. Coolify
makes each new container on the shared network alone, so the landlord (`src/sds/landlord/hold_moves.py`) puts
it where the move's record says, each time one starts. [The move and the put-back](#moving-the-app) write that record,
and **none is written by hand.** While none holds anything, the landlord asks Docker nothing for this.

The record is `moves/<client>.<the app's uuid>.json` in the landlord's state, one for each move
(`src/sds/landlord/moves.py`). What's held goes by its state:

| State | The app's containers | Each database's |
|---|---|---|
| `prepared`, `put_back` | Left as they are | Left as they are |
| `moving` | Each new one is taken off the shared network and put on the client's. The ones from before the move are left | On both |
| `moved` | On the client's | On the client's; on both while another move of the same client names it and that app hasn't moved, or while a record that may be that client's is damaged |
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

The holding goes on while the Warden's stop is set: it only keeps a running app beside its databases.

## If the list or a proof is interrupted

Run it again: that's always safe. If it was killed before it could remove its container, the next run
removes it first, and the landlord removes it by itself once it's past its time limit, about two and a half
hours. A dump that was under way ends by itself, at its own time limit at the latest.

Only one runs at a time, the move and the put-back among them. A second one says that another is running, and does nothing.
