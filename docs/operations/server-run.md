# Putting SDS on a server

`deploy/server/` is one kit that puts SDS on a server for one named client, from that client's settings
file: the firewall's boot service, the client's three networks, the landlord, the record's database, the
instance, Change Manager, and [the put-back pass](#the-put-back-pass)'s timer. A new server, or
[another client on the same one](#adding-a-client-to-a-server), is a new settings file, not new steps.
The dev server uses the same kit ([the dev Coolify run](dev-coolify-run.md)).

It's step 2 of [onboarding a client](onboard-a-client.md), which has the whole path in order, and a command that
says where a client stands.

The kit creates. It doesn't move a standing part to another image or other limits, which is a
release's work: it stops and leaves that part as it is. The clients on a server share one landlord, one
firewall, and one timer. Everything else is each client's own.

It's written for Coolify 4.7.13. Its first run against a real one, on 2026-12-23 from commit
`52cafa5d`, passed at every step with no change to the kit, and the next run changed nothing. Read each
line of a first run on another server all the same, and check each part at the source.

To test that the server handles failures, follow [Proving a server handles failures](proofs.md).

**What runs where.** This repository is public, so it names no server. Infra Brain's lesson on what SDS
runs where lists, for each server, the landlord, and each client's record, instance, and Change
Manager: its container, its commit, its address if it has one, and where the settings file is. Change
that lesson with each release or move.

## What the server needs

- Coolify 4.7.13, with its proxy running, and its API at an https host with no port.
- systemd, iptables, Docker, git, uv, and Python 3.12 or later.
- This repository at the commit to run, in a folder only root can change, with `uv sync --frozen` run
  in it.
- A private address range nothing else on the server uses. The kit checks it before it makes
  anything: taken is failed, a server it can't read is couldn't check, and either stops the run.

## What a person does

The kit mints and stores no credential. Each of these is a person's, and a run that needs one not
done yet stops, names the step, and goes on from there when it's run again.

**Before the first run:**

1. **The GitHub App.** Create one with no webhook, and these repository permissions: Contents and
   Pull requests read and write; Checks, Commit statuses, Administration, and Metadata read. Install
   it on the client's repositories alone. Its id and the installation's id go in the settings file.
   Add it to Coolify too, as the source the client's apps are built from: its uuid there is
   `coolify.github_app`.
2. **Bitwarden's projects and machine accounts.** Three projects: the landlord's own, SDS's project
   for the client, and the client's. Two machine accounts: the instance's, with read and write on
   SDS's project for the client and read on the client's; and the kit's, with read on the landlord's
   and on SDS's project for the client.
3. **The secrets,** each a value only. Their IDs go in the settings file.

   | Setting | Project | What it holds |
   |---|---|---|
   | `secrets.coolify_token` | The landlord's | A Coolify API token with `read`, `read:sensitive`, `write`, and `deploy` |
   | `secrets.github_app_key` | The landlord's | The GitHub App's private key, PEM |
   | `secrets.instance_token` | The landlord's | The access token of the instance's machine account |
   | `secrets.landlord_heartbeat_address`, optional | The landlord's | [The landlord's heartbeat](#the-landlords-health-and-heartbeat)'s ping address, whole |
   | `secrets.landlord_release_heartbeat_address`, optional | The landlord's | [The running release's heartbeat](releases.md#the-alert)'s ping address, whole, another one |
   | `secrets.instance_heartbeat_address`, optional | The landlord's | [The instance's heartbeat](#the-instances-health-and-heartbeat)'s ping address, whole, another one |
   | `access_key_id` and `secret_access_key` in `backups.client` and in `backups.landlord`, optional | The landlord's | One half each of [a bucket's R2 credential](landlord-backups.md) |
   | `secrets.record_owner_password` | SDS's for the client | 20 to 200 letters and digits, nothing else |
   | `instance.record_password_secret` | SDS's for the client | The same shape, another value |
   | `instance.change_manager_credential_secret` | SDS's for the client | 43 random URL-safe characters |
   | `instance.alert_hub_token_secret` | SDS's for the client | The client's alert-hub token |
   | `instance.model_secret` | The client's | The client's model key |

4. **The login service.** Register Change Manager, sending back to `change_manager_address`, and make
   the client's login. [The login service's sign-out](#the-login-services-sign-out) says how signing
   out of Change Manager can end the login service's session too.
5. **DNS.** Point Change Manager's host, and each member app's, at the server. The instance and the
   landlord have no public name, so they get none.
6. **The settings file.** Copy `deploy/server/server.example.toml` outside the repository and fill it
   in. It holds no secret, only IDs. Every image is pinned by its digest; the `Images` workflow's job
   summary gives each SDS image's. The probe's image isn't a setting: the kit reads it from
   `images/base/Dockerfile`, and refuses a file that has an `images.probe` line.
   [The firewall](#the-firewall) says how to choose the probe's three targets, `launch_dns`, and
   `served_here`. The limits of SDS's four containers and one of Make's launches must
   fit `[share]`, or the file is refused.
   `npm_read_every`, `slower_read_every`, `heartbeat_every`, and the three limits after it may be
   left out, and the example gives what each then is. The example's stay within 2 processors and 3 GB with one
   test client.
7. **The kit's Bitwarden token.** Place it at `secrets.kit_token_file`, owned by root, mode `0400`,
   with no line end. Never put it on a command line.
8. **The registry.** When an image is private, log root's Docker in to its registry, the token on
   `docker login --password-stdin`.

**When the first run stops at `place in Coolify`:** in Coolify's UI, add two destinations on the
server, one for each network the run names, and set each one's network to that name. The networks are
there already. It's a person's step because Coolify's API makes a destination only with a new network
of its own, outside the reserved range.

**When the run is done:** the instance acts on nothing until a person clears the Warden's stop (rule
35). The run's last line says so in `person`, with the command, for as long as the stop holds:

```sh
.venv/bin/python deploy/server/wardens_stop.py clear <client>
```

Give the landlord its heartbeat address, so its silence raises an alert:
[how](#the-landlords-health-and-heartbeat). Give it a second, so a part that doesn't run the approved
release raises one: [how](releases.md#the-alert). Then the instance's, another one:
[how](#the-instances-health-and-heartbeat). Until the instance's is there, `person` says so.

Then onboard each member with `sds-onboard`: [how, and how an onboarding is
corrected](onboarding.md). Its file has to answer `checks_hold_production_secrets`:
whether any workflow that runs on a pushed branch holds a production secret. Answer it from the
member's workflows and from its repository's and organization's secrets. A test-only secret, and one
that only a deploy from the default branch uses, are a no. On a no, the first run pushes one branch
named `sds/<fingerprint>/onboarding` to the member's repository, waits up to 30 minutes for its
checks, and deletes it. Its log names the branch before each. If a run is stopped partway, or its log
says the branch is left, delete that branch by hand, or run the command again while the default branch
is still at the same commit and no onboarding is proposed.

## Adding a client to a server

A server that has one client takes another by a run of the kit with the new client's own settings file. The
first client's instance keeps going, and nothing of it is changed. Do
[what a person does](#what-a-person-does) for the new client, but for what the two share, and run
`kit.py --check` with its file before the kit.

**What its file must share with the others'.** The kit compares the files before it changes anything. When one
of these differs, it stops and names each one, so the landlord never goes back and forth between two files:

| Table | The same in every client's file |
|---|---|
| `[server]` | Everything but `apps_subnet`, `instance_subnet`, and `landlord_subnet` |
| `[landlord]` | Everything |
| `[images]`, `[limits.landlord]` | The landlord's image, and its limits |
| `[coolify]` | `host` and `server` |
| `[secrets]` | `landlord_project`, `coolify_token`, `github_app_key`, `landlord_heartbeat_address`, and `landlord_release_heartbeat_address` |
| `[backups.landlord]` | Everything |

`served_here` is one list for the server, so it holds the names that any client's containers call. To change a
shared setting, change it in every client's file, and then run the kit for any one of them.

**What must be its own.** The kit refuses these when another client has them, also before it changes anything:

- its name, and its three subnets, each inside `reserved_range` and overlapping no other client's;
- its public hosts, its repositories, and its apps, those the landlord created among them;
- its two Bitwarden projects, its instance's token, its record's passwords, its other secrets' IDs, its
  heartbeat's address, and its backups' bucket with that bucket's credential;
- `change_manager` in `[instance]`, the audience its Change Manager has at the login service;
- its Coolify project, its two destinations, and its networks, with nothing of another client's on them.

The GitHub App must be installed on the new client's repositories, and the kit's machine account needs read on
SDS's project for the new client.

**Keep every client's settings file on the server.** The kit keeps where each one is, in
`/opt/sds/<client>/settings-file`, and reads them all at each run. One it can't find is couldn't check: run the
kit for that client first, with its file where it is now. When you move several, run the kit for each, and then
again for each one that stopped. Run every client's from the one folder of this
repository, since the timer has one.

**The limits.** The kit adds up no two clients' shares, so check that the server holds both `[share]`s.

## Running it

On the server, as root, from the repository's root:

```sh
.venv/bin/python deploy/server/kit.py <settings file>
```

Each line is one JSON object: a step's `answer`, and whether it `changed` anything. The last is the
run's. No line holds a secret.

| Exit | Answer | What to do |
|---|---|---|
| 0 | Passed | What `person` says, if it's there |
| 1 | Failed: `reason` says why, and `problems` names each bad setting | Fix it, and run again |
| 3 | Couldn't check | Read `reason`, and run again |
| 4 | A person's step is next: `person` says what | Do it, and run again |

A run stops, failed, at `record's migrations` while the instance's own role may do more in the record than read and
add. Each run asks, and changes nothing by asking. `reason` names each right, and whom the role holds it through.
Take each away as the database's administrator, and run it again. On the run that first makes the record, `reason`
only says that there are such rights: the next run names them. On
[the way back](release-of-sds.md#the-way-back) from a release with a migration, the record is one release ahead of
the code, which can't tell what the newer release gave the role. Then the run goes on, and `person` in its last
line names what it found, for you to judge.

A run with nothing left to do changes nothing, so running it again is always safe. Run it again:

- after a deploy that [the put-back pass](#the-put-back-pass) couldn't finish, as its line says. It puts
  back by itself what a container lacks once Coolify has replaced it, so most deploys need no run;
- after a deploy on another image: change the image in the settings file first. Until then the pass
  leaves that container alone;
- after a change to the settings file. A change to `[landlord]` starts the landlord again. A change to
  the client's repositories, apps, hosts, or share changes [the landlord's list](#changing-the-landlords-list),
  with no restart of the landlord.

A restart of the server needs no run: the boot service puts [the firewall](#the-firewall) back, and
Docker keeps its containers' files and networks. Nor does a restart of the proxy. Coolify makes a new
one then, and joins it to every network that a container of its own is on, `sds-<client>-landlord` too. The
landlord takes it off that one, and puts it at its fixed address on the client's other two, within a minute.

A secret already placed is never replaced, since a rotation may have placed a newer one. To place a
new value, change it in Bitwarden, and then delete the file from the container: the next put-back pass places
the new one. The landlord's too: a deploy of it doesn't take a new value. A file the settings give no
Bitwarden ID for is a person's to place again.

**Checking alone.** This changes nothing and needs no secret:

```sh
.venv/bin/python deploy/server/kit.py --check <settings file>
```

It checks that nothing else uses the reserved range, that the client fits beside the server's other
clients (`clients on the server`), and that the client's landlord network holds the landlord and that client's instance and nothing else. Until both have joined, it's couldn't check.
Straight after the proxy or the landlord starts, the proxy may still be on that network, which is failed: wait a
minute, and run it again. The check
gives three answers for [the put-back pass](#the-put-back-pass) too.

## The put-back pass

When Coolify replaces a container, the files the kit placed in it are gone, and it's on its own network
alone. A timer, `sds-put-back.timer`, runs a pass each minute, as root, that puts them back
(`deploy/server/put_back.py`). The kit installs it, and its service is `sds-put-back.service`. It runs one
pass for each client on the server, one after another, each from that client's own settings file and with its
own two minutes, so one client's that fails holds up no other's. What's the landlord's own goes back once.
`put_back_every`, in `[server]`, sets the seconds between two passes, from 30 to 900; it's 60 when it's left
out.

| Container | What goes back when it's missing | Restarted for |
|---|---|---|
| The instance | The Warden's stop, its settings, its Bitwarden token, its landlord credential, its heartbeat's address, and its place on the landlord network | Its settings or its token |
| The landlord | Its place on the client's landlord network, the GitHub App's key, Coolify's token, its two heartbeats' addresses, and each R2 credential | Nothing |
| Change Manager | Its settings. The instance puts [its credential](#change-managers-credential) back | Its settings |

- **It never creates, deploys, or resizes anything,** and never replaces a file that's there, but for
  [the Warden's stop](#the-wardens-stop). That's still the kit's, or a person's.
- **It issues one thing:** a new [landlord credential](#the-instances-landlord-credential), for an instance that
  holds none.
- **It leaves a container alone, and says so,** when it's missing, stopped, of another image or other limits
  than the settings file gives, on another client's network, or one of two. It leaves a landlord alone whose
  list is missing or doesn't hold the client.
- **Every other secret is read from Bitwarden when its file is missing,** with the kit's token, so
  `secrets.kit_token_file` stays on the server. No other copy is kept. While Bitwarden can't be reached, those
  files wait, what needs nothing from Bitwarden goes back, and the next pass tries again.
- **It runs from this repository's folder and the settings file the kit was last run with for each client.**
  Leave them where they are, or run the kit again from the new place.

**To run one now,** as root, from the repository's root, for one client or for every one:

```sh
.venv/bin/python deploy/server/put_back.py <settings file>
.venv/bin/python deploy/server/put_back.py --all
```

It prints one JSON line for each client, and so does the timer's: `journalctl -u sds-put-back.service`. `said` is `put
back`, `nothing needed`, or `couldn't check`; `put_back` and `restarted` name what it did; `made` names a new
credential, in the pass that had the landlord make it and in the one that places it; `removed` names a copy of
it that was removed; and `reason` names each thing it couldn't do, and why. It exits 0 for passed, 1 for failed,
and 3 for couldn't check, and `--all` by the worst of them. One client's pass may take two minutes. It gives
way while the kit runs. A run of the kit waits up to three minutes, and takes its turn between two clients'.

**To hold it,** as [a restore](restore.md) does:

```sh
.venv/bin/python deploy/server/put_back.py --pause
.venv/bin/python deploy/server/put_back.py --resume
```

A pause holds for every client until it's resumed, through a restart of the server and a run of the kit. When `--pause` answers
couldn't check, a run or a pass was still going: the pause holds from then on, so wait for that one to end.

`kit.py --check` answers for it:

| `step` | Passed | Failed | Couldn't check |
|---|---|---|---|
| `put-back timer` | It's installed as the settings file gives it, on, and counting | It isn't: run the kit | systemd or its files couldn't be read |
| `put-back pause` | There's none | It's paused: resume it | It couldn't be read |
| `last put-back pass` | The client's last one that finished passed | It failed, or none has finished for too long | It couldn't check something, or none has finished yet |

## The Warden's stop

While the stop is set, the instance acts on nothing (rule 35). It still tells: a member's app that's down raises
its alert, which is resolved when the app is back, and the app isn't restarted until the stop is cleared. To set
the stop or clear it, on the server, as root, from the repository's root:

```sh
.venv/bin/python deploy/server/wardens_stop.py stop <client>
.venv/bin/python deploy/server/wardens_stop.py clear <client>
```

It takes no settings file, so a bad one never holds up a stop. The switch's home is
`/opt/sds/<client>/wardens-stop`, for root alone. The command writes that first, and then the instance's
container. When it exits 3, `switch` says what the server holds now: run it again.

- **A new container gets the server's switch,** from the put-back pass or the kit. A stop holds through a
  deploy, and so does a clear.
- **The stricter wins.** At each pass, a stop in either place becomes a stop in both. A switch that's missing,
  that can't be read, or that holds anything but `clear` is a stop.
- **Only `clear` clears.** Writing `clear` into the container by hand is undone by the next pass. A stop written
  there by hand holds, but is lost if the container is replaced before the next pass, so use the command.

A server that an earlier kit set up has no switch, so the first run of this kit sets the stop. Look at why it
was clear, and clear it again.

## The instance's landlord credential

The landlord makes this credential and keeps only its hash, so a replaced instance can't get the same one back.
The put-back pass has the landlord make a new one for that client and places it, with no person there, also while
[the Warden's stop](#the-wardens-stop) is set. The old one stops working at once, and no copy is kept anywhere. The
pass's line gives the `client`, and names the credential in `made`, never its value or its hash.

| What the pass finds | What it does |
|---|---|
| The instance holds none | Has the landlord make one, places it, and removes the first copy from the landlord's container |
| It holds the one the landlord knows | Nothing |
| It holds one the landlord doesn't know | Leaves it, and says so: run the kit, which replaces it |
| The landlord is missing, stopped, or one the pass leaves alone | Makes nothing, and answers couldn't check |

A pass that's cut off leaves the first copy at `/var/lib/sds-landlord/<client>.first-credential`, in the
landlord's container. The next pass, or the kit, places that same one while the landlord knows it, and then removes
it, so a place that keeps failing doesn't make a new credential each minute. A copy that can't be removed is said,
and tried again. The pass never touches one that a person
[had the landlord make](exposed-secret.md#rotating-the-ones-only-the-warden-can); the kit removes it.

## What the landlord runs with

`deploy/server/landlord.compose.yaml` gives the landlord's container the least access it runs with
(rule 26): its image by digest, limits on its processors and memory, a read-only root file system, no
capability, and no way to gain one. It writes to two volumes and nowhere else: `sds-landlord-state`, at
`/var/lib/sds-landlord`, and `sds-landlord-placed`, at `/run/sds`, where the kit places its secrets.
The kit reads this and its mounts back from Docker before it places a secret, and stops at a landlord
with more access, which it leaves as it is. A deploy of the landlord starts it with the secrets already
on that volume, so run the kit right after one. A launch and the probe have no capability either.

**A launch's image.** A launch starts only from an image that `SDS_LANDLORD_LAUNCH_IMAGES` lists, by
digest, and the landlord doesn't start without that list. The kit fills it in from
`src/sds/modules/toolchain/launch_image.py`. When an instance's release changes that image, run the kit
from the release's commit too, or the landlord refuses every launch the new instance asks for.

**Coolify's version.** The landlord reads Coolify's version at its start, and answers every ask with 503
until it has read one that SDS is tested with, trying again every minute. `/health/ready` gives the
result as `coolify`: `failed` is a version that isn't tested, `couldn't check` is one it couldn't read,
and either makes it 503. `TESTED_VERSIONS`, in `src/sds/landlord/coolify_version.py`, is the list.
Before Coolify is upgraded, test SDS with the new version, add it there, and release the landlord. It
doesn't read the version again once it has passed, so start the landlord again after an upgrade.

## Changing the landlord's list

The landlord's list, `/var/lib/sds-landlord/clients.toml` on its state volume, says what each client
has: its repositories, apps, share, hosting, and public names, the only domains the landlord serves its
apps and Change Manager at. `src/sds/landlord/clients.py` gives its shape. Adding a client, or changing
one, is the Warden's act. The landlord reads the list at each ask, so a change needs no restart.

**Each client's part** comes from that client's settings file. Change it there and run the kit, which changes
that part with the command below and keeps every other client's as it is. A change made in the list alone is
undone by the next run of the kit for that client. The kit stops at a client on the list whose settings file it
doesn't know.

**The command** takes the whole new list on its standard input. On the server, as root:

```sh
docker exec <landlord> cat /var/lib/sds-landlord/clients.toml > clients.toml
# Edit clients.toml, then:
docker exec -i <landlord> /app/.venv/bin/python -m sds.landlord.change_list < clients.toml
```

It checks all of the new list, beside the landlord's records of what it created, and puts it in place in
one step only when all of it is good. It prints one JSON line:

| Exit | `answer` | What to do |
|---|---|---|
| 0 | `passed`: the list is in place, and `changed` says whether it was another one | Nothing |
| 1 | `failed`: nothing changed, and `problems` names each one by its key, never with a value | Mend them, and run it again |
| 3 | `couldn't check`: `problems` says what couldn't be read or written | Look at the landlord, and run it again |

No two clients may have the same app, database, project, repository, or destination, and each of the
landlord's names and each public name is given once in all. A client's public name can't be one that
`served_here` lists. `server` and `github_app` may be shared.
A record counts while its create is unfinished, and after its client is off the list: the command names
it, and the name or the app stays that record's.

**Never edit the file in place.** If it's changed without the command and it's bad, the landlord doesn't
use it: the last good list stays in use, across a restart too. Its log says `the list in place is bad,
and isn't used`, with each problem, and `/health/ready` is 503 with `list` `failed` until a good list is
in place. With no good list ever read, it refuses every ask.

## The landlord's health and heartbeat

The landlord's `/health/ready` is 200 only when every check below passed, and 503 otherwise. It gives
each check's answer, `passed`, `failed`, or `couldn't check`, and the reason is in
`docker logs <landlord>`. The kit waits for it at the end of a run.

| Name | Passed means | When it isn't |
|---|---|---|
| `firewall` | [The firewall's probe](#the-firewall) passed in the last 12 minutes; `age_s` is its age | No launch starts |
| `list` | [The list in place](#changing-the-landlords-list) is good | Mend the list; the last good one stays in use |
| `coolify` | [Coolify's version](#what-the-landlord-runs-with) is a tested one | Every ask is refused |
| `docker_replies` | Docker answered its last ping | Look at Docker on the server |
| `coolify_replies` | Coolify answered the last ask for its version. `couldn't check` with a status such as 401, or a token that couldn't be read, is the landlord's Coolify token | Look at Coolify, or its token |
| `reaper` | The pass that removes launches past their time limit finished within `SDS_LANDLORD_REAPER_SECONDS` | Look at the log for a pass that failed, and start the landlord again. One thing it can't remove is in the log alone |
| `disk` | Docker's storage has at least `SDS_LANDLORD_DISK_FREE_MIB` free. The landlord reads it on its state volume, which Docker keeps there | Free some disk |
| `state_backup` | The last good copy of [the landlord's own state](landlord-backups.md#the-landlords-own-state) is under 27 hours old. `no backup` is none set up, which doesn't change the status | Look at the log for why the copy failed |

The last five change only this answer and the heartbeat: they never make the landlord refuse an ask.
Docker and Coolify are each asked every `SDS_LANDLORD_CHECK_SECONDS`, never by a request for the
health, and an answer older than `SDS_LANDLORD_STALE_SECONDS` is `couldn't check`. The kit refuses a
settings file without these settings, so add them to an older one from the example's `[landlord]`.

`heartbeat` says `set up`, `not set up` with no address placed, or `couldn't check` when what's placed
can't be read or isn't an address. It doesn't change the status.

`credential_ages` is `passed` when every client's landlord credential is within its age. It doesn't change the
status, but the heartbeat counts it: `failed` is one that's too old, and `couldn't check` one whose time isn't
known. [Make a new one](exposed-secret.md#a-secret-thats-only-old).

**The heartbeat** goes to the self-hosted Healthchecks every `SDS_LANDLORD_HEARTBEAT_SECONDS`, so a
landlord that stops, or loses Docker, still raises an alert. It says success when every check passed,
and failure when one failed. When one couldn't check it sends nothing, and Healthchecks alerts on the
silence. A send that fails is in the log, and the next beat sends again.

**To give it its address,** store it in Bitwarden, in the landlord's project, with its ID in the settings file as
`landlord_heartbeat_address`, in `[secrets]`, and run the kit. A pass puts it back if it's lost. Step 1 makes the
address. With no ID there, place it by hand, with all three steps:

1. In Healthchecks, add a check for this landlord, with a period of `SDS_LANDLORD_HEARTBEAT_SECONDS`, a
   grace time of 10 minutes, so a start or one slow answer raises nothing, and its alerts going to
   alert-hub.
2. On the server, as root, once the kit has made the landlord, run this, paste the check's ping
   address, and press Enter. It's https, with no port, no query, and no closing slash. It's a secret,
   since whoever has it can send a false heartbeat, so it never goes on a command line:

   ```sh
   read -rs address && printf %s "$address" | docker exec -i <landlord> sh -c \
     'f=$(mktemp -p /run/sds) && cat > "$f" && chmod 400 "$f" && mv -f "$f" /run/sds/heartbeat-address'; unset address
   ```

3. Within two beats the check in Healthchecks is up, and `/health/ready` gives `heartbeat` as `set up`.

The same command replaces an address, with no restart. The file is on the landlord's own volume, so a
deploy keeps it.

Whether what runs is the approved release is no part of this health. It has
[a page and a heartbeat of its own](releases.md).

## The instance's health and heartbeat

The instance's `/health/live` says the process is up. Its `/health/ready` is 200 when the record is
ready and the runner's passes finish, and 503 otherwise, with the `reason`. The kit waits for it. To
read it, on the server, as root:

```sh
docker exec <client>-instance /app/.venv/bin/python -c \
  "import urllib.request as u, urllib.error as e
try: print(u.urlopen('http://127.0.0.1:8000/health/ready').read().decode())
except e.HTTPError as error: print(error.read().decode())"
```

| Name | What it says | When it isn't fine |
|---|---|---|
| `status` | `ready`; `not ready`; or `couldn't check`, which a new instance gives until its first pass finishes | Read `reason` |
| `runner` | Whether its passes finish in time: within `pass_every` and `pass_time_limit` together. `it waits for the record's lock` is fine while another process of this instance still acts, as in a deploy | `no pass has finished in time`: the runner hangs, or every pass raises. Look at the log, and start the instance again |
| `lanes` | Whether each lane's last run finished within `lane_time_limit`. One the Warden's stop holds is fine | `late` or `failed`: look at the log for that lane. Start the instance again when it stays late |
| `stop` | What the runner last read of the Warden's stop. `stopped` is fine | `can't be read`: write the file again, `clear` or `stop` |
| `alerts` | Whether alert-hub took what was last sent to it. With nothing taken for `alert_path_time_limit`, a pass checks the path again | Look at the log, then at alert-hub or its token |
| `heartbeat` | `set up`; `not set up`, with no address placed; or `couldn't check`, when what's placed can't be read or isn't an address | Place the address, as below |

Only the record and `runner` change the status.

**The heartbeat** goes to the self-hosted Healthchecks every `heartbeat_every` seconds, from a thread the
runner can't hold up. It says:

- **success** when the runner's passes and every lane finish in time, and alerts arrive. A stop the
  Warden set changes nothing here;
- **failure** when the runner or a lane is late, a lane's last run raised, or alert-hub didn't take
  the last alert;
- **nothing** when something couldn't check: before the first pass, with a stop that can't be read,
  when nothing is known of the path to alert-hub for `alert_path_time_limit`, or while the process
  waits for the record's lock. Healthchecks alerts on the silence.

The instance's log gives the reason for each failure and each silence, with the lane's name. A send that
fails is in the log too, and the next beat sends again.

**To give it its address,** store it in Bitwarden, in the landlord's project, with its ID in the settings file as
`instance_heartbeat_address`, in `[secrets]`, and run the kit. A pass puts it back in each new container. Step 1
makes the address. With no ID there, place it by hand, with all three steps:

1. In Healthchecks, add a check for this instance, apart from the landlord's, with a period of
   `heartbeat_every`, a grace time of 10 minutes, so a deploy or a slow first pass raises nothing, and its
   alerts going to alert-hub.
2. On the server, as root, once the kit has made the instance, run this, paste the check's ping
   address, and press Enter. It has the landlord's shape, and is a secret too:

   ```sh
   read -rs address && printf %s "$address" | docker exec -i <client>-instance sh -c \
     'f=$(mktemp -p /run/sds) && cat > "$f" && chmod 400 "$f" && mv -f "$f" /run/sds/heartbeat-address'; unset address
   ```

3. Within two beats the check in Healthchecks is up, and `/health/ready` gives `heartbeat` as `set up`.

The same command replaces an address, with no restart. Coolify makes a new container at each deploy of
the instance, without the file, so an address placed by hand has to be placed again after each one. If that's
forgotten, Healthchecks alerts on the silence.

## Known vulnerabilities in a member's dependencies

While Update is on for a member, the instance reads the member's npm lock file once every
`npm_read_every` and asks npm's advisory data about every dependency in it: each name and version once,
nested copies and aliases included. What comes of one with a known vulnerability:

| The dependency | What SDS does |
|---|---|
| The member's npm manifest names it, and a fixed version is published | Starts the patch's work (house rule 7) |
| The manifest names it, and no fix is published | Starts the work, which stops at Propose. The stop is an alert, and the Warden gets the alert below too |
| The manifest names it, and SDS can't move it to the fix, or couldn't read the fix | Starts no work. The Warden gets the alert below, and one that says why |
| Any other: another dependency installs it | Starts no work, and doesn't promise a patch. The Warden gets the alert below |

The alert is the warning `A member's dependency has a known vulnerability`. There's one for each member,
dependency, and version, and it says how serious npm calls it: `info`, `low`, `moderate`, `high`, or
`critical`, or `unknown` when npm doesn't say. It also says why SDS doesn't fix it: no fixed version is
published, or SDS starts no work for it. While the vulnerability is still there it's sent again at the
first read after `alert_again_after`. Once a read that npm answered in full no longer finds it, it isn't sent
again. SDS doesn't resolve the alert, so the Warden closes it.

What couldn't be checked is the warning `A report couldn't check`, and never counts as fine:

- **A linked dependency** is skipped, and named. The others are still checked.
- **A failed request to npm** leaves the dependencies it asked about unchecked until the next read. Each request
  asks about at most 250. No alert is taken as over on the strength of a read like that.
- **A dependency whose version npm can't be asked about** is named. So is one that the manifest installs by an
  alias: it's checked for vulnerabilities, but not for a newer release.

## Change Manager's credential

Change Manager calls the instance with a credential, a file the landlord placed in its container. A new
container has none. So every `credential_check_every` seconds the instance asks Change Manager whether
the instance takes the credential it holds:

- **Failed,** since the file isn't there or holds another value: the instance places the store's value
  again through the landlord, and asks for a fresh check. No person is needed.
- **Couldn't check,** such as a Change Manager that doesn't answer, or a file it can't read: nothing is
  placed.

It places nothing while the Warden's stop holds, or from a rotation's switch of this credential until
that rotation ends. It makes no new value: only a rotation does. A place the landlord didn't answer may
still land, so a switch waits three minutes after one, and so does the first after the instance starts.

While a rotation hasn't ended, the instance takes both of its values from its start, so Change Manager
can reach it with either. A switch that the store or a restart interrupted is tried again, up to three
times, `rotation_switch_pause` apart. After that the work is stuck at Release, or waits there past its
time limit, and is raised: retry it once the store takes writes. The retry goes on from what the store
holds. A temporary secret that's gone fails the round, and the next round makes another value. The
work's line says that the old value is back only when Change Manager's own check said so. Once the
rotation has ended or been closed, the instance takes the secret's value alone, at the latest at its
next check.

An instance that can't read the credential or the record at its start doesn't start. It says which and
exits with code 3, and Docker starts it again. A credential that isn't in Bitwarden is code 2.

An alert, `Change Manager's credential isn't known to work`, says which of these it is. There's one for
each, and all stay open until the check passes, so act on the latest. The instance tries again at each
check:

| The alert says | What to do |
|---|---|
| The landlord refused to place it, or couldn't check the place | Look at the landlord's log, and that its list has Change Manager |
| The store didn't give its value | Look at Bitwarden, and the instance's token |
| It's placed again, and the instance still refuses it | Wait for the next check, since Change Manager's container may have been replaced again just after the place. If the instance's log says that one failed too, look in it for `change manager's credential couldn't be listed again`, which says what the instance couldn't read: until it can, it still takes the values it read before |
| It's placed again, and the check couldn't check | Look at Change Manager's log |
| Its check hasn't passed within its time limit, `credential_check_time_limit` | Look at [the put-back pass](#the-put-back-pass)'s last line, when Change Manager is new and has no settings file. Otherwise look at Change Manager, and for a rotation that hasn't ended: once it's closed, the next check puts the credential back |

Each place, and its answer, is a line in the instance's log, with no value in it.

## Rotating every client's secrets

One command rotates the secrets SDS makes for itself, for every client on the server, one client at a time. Run it
on the server, as root, from the repository's root, at the commit the instances run:

```sh
.venv/bin/python deploy/server/rotate_every_client.py --by "<the Warden's name>"
```

It takes the clients in order of name. For each, it asks the instance to rotate one secret, waits until that has
ended, and goes to the next. A rotation takes about five minutes, so allow ten for each client, and up to half an
hour for a secret that has to try again. No look starts after that half hour, but the reply to the last one can come
after it, and a secret it says is rotated counts as rotated. Run it where a lost connection doesn't end it, such as
in `tmux`.

**It stops at the first secret that isn't rotated,** and starts nothing after it. It asks nothing of a client whose
[Warden's stop](#the-wardens-stop) is set, and stops there: that includes a client the kit has only begun to set up,
whose stop nobody has cleared yet. The put-back pass goes on while it waits.

**A stop set while it runs** ends the wait for that client's rotation, which the instance itself holds back once it has
the stop. A stop set during a client's last secret also holds back the next client, even when that secret was rotated:
the client's line then says `rotated`, and the run's line says `couldn't check` and where it stopped. Going on
needs that stop cleared first. Each client has a switch of its own, so a stop set on another client is found when its
turn comes.

Each command names the client it's for. An instance whose settings name another client refuses it and starts nothing,
and the run stops there.

It prints one JSON line for each client, with each secret's `answer`, the `reason`, and `work`, the rotation's name
in the client's record. The last line is the run's, and `not_reached` names each client it didn't get to.

| A client's `answer` | What it means | What to do |
|---|---|---|
| `rotated` | Each secret has a new value in use, and its work finished | Nothing |
| `failed` | A rotation is stuck, stopped, held, closed, or cancelled, or it finished without a new value | [A rotation that's stuck](exposed-secret.md#a-rotation-thats-stuck) |
| `couldn't check` | The Warden's stop is set, the instance couldn't be asked, or the rotation didn't end in half an hour. It may still be going | Read `reason`, and mend that |
| `not reached` | Nothing was asked of it | Go on, as below |

It exits 0 when every client's are rotated, 1 when one failed, and 3 when it couldn't check, as on a server with no
client.

**To go on after a stop,** mend the cause, and run it again with the `ask` its lines gave:

```sh
.venv/bin/python deploy/server/rotate_every_client.py --by "<the Warden's name>" --ask "<the ask>"
```

It finds what was rotated since that ask, and rotates only the rest. Without `--ask` it's a new ask, and rotates
every secret again. A rotation that was closed or cancelled, or that finished without a new value, stays failed
under its own ask, so after that, start a new one. If the command was cut off before it printed a line, the ask is in the name of the rotation it started, on
the Warden's list in Change Manager.

**What it doesn't rotate.** The run's line names them: `only_the_warden_rotates` holds the instance's alert-hub
token, its Bitwarden token, and its landlord credential, and `only_the_client_rotates` the client's model key.
[Rotating the ones only the Warden can](exposed-secret.md#rotating-the-ones-only-the-warden-can) says how. The
landlord's own secrets aren't a client's, so it doesn't name them.

## The login service's sign-out

Signing out ends Change Manager's own session. The login service keeps its own, so the next person
at that browser may be signed in without being asked who they are. The page after signing out says
so.

`login_service_end_session`, in `[change_manager]`, is the login service's address that ends its
session. With it, signing out ends Change Manager's session first, then takes the browser to that
address, a few seconds later or by a link. Change Manager sends no token there, and can't see
whether the login service's session ended, so its page doesn't say that it did.

- The address is https, on the login service's own host, with a path. Change Manager refuses to start
  on another, and names the setting.
- One address serves the client's sign-in and the Warden's.
- For authentik, it's `<host>/application/o/<application slug>/end-session/`. The provider's
  Invalidation Flow must include a User Logout stage: the default one ends only the application's
  session, so the login service would stay signed in.
- Set it only once the server runs a Change Manager image that knows the setting. An older one refuses
  to start on it, as on any setting that it doesn't declare.
- To check it, sign out, then sign in again. The login service must ask who you are.

## The firewall

The rules are in `PREROUTING` of the `mangle` table, where a port Docker publishes still has the server's
own address. Each refuses new connections:

| From | Refused | Setting it matches |
|---|---|---|
| Every client network | The server's own addresses, on any port, its own or a published one (D-161) | `reserved_range` |
| Every client network | Link-local addresses, `169.254.0.0/16`, the hosting provider's metadata service among them | `reserved_range` |
| A launch | Private and shared addresses (D-164) | `launch_subnet` |
| A member's app | Private and shared addresses, but its own network's | `apps_subnet` of each client's file |

So a launch and a member's app reach public addresses alone, and an app also reaches its own network, where
its database and the proxy are. A container still reaches the proxy at the proxy's address on its own network.
Each client's apps have rules of their own, which each run of the kit gives for every client, so one client's app
never reaches another's. Each rule for the apps holds its exception itself, so their order in the chain doesn't matter. The instance and the
landlord's network aren't held to public addresses. An app that needs a service at any other private address,
such as a database on the provider's private network, can't use it.

The boot service, `sds-firewall.service`, puts them in place before Docker starts. If it can't, it tries
again every 10 seconds, and Docker starts all the same, since other work on the server needs it: until it
works, a member's app can reach the server's own addresses, and the landlord refuses every launch.
`systemctl is-active sds-firewall.service` says whether it has worked, and
`.venv/bin/python deploy/dev/verify.py --firewall`, on the server as root, checks each part.

**The landlord's probe** tries three targets from a client network, before each launch and every four
minutes: `probe_port`, which a process on the server itself answers on; `published_port`, which Docker
publishes; and `private_address` at `private_port`, off the server. If any connects, or it couldn't
check, no launch starts. The last result and its age in seconds are in
[the landlord's health](#the-landlords-health-and-heartbeat), and one over 12 minutes old couldn't check.

A refusal proves something only where the target answers others, so each must answer a container on
Docker's own network. Try one before choosing it, with the settings file's probe image:

```sh
docker run --rm --network bridge <probe image> python3 -c "import socket; socket.create_connection(('<address>', <port>), 5)"
```

It prints nothing when the target answers. The provider's metadata service, `169.254.169.254` port 80,
often does. The kit refuses one of the server's own addresses, which shows nothing of the rules on private addresses. A server where no private address answers can't start a launch.

What a passing probe shows depends on `private_address`:

- **A link-local one:** the firewall's script put in every other rule first, since the link-local rule goes in
  last and a rule that can't be put in stops the script. It doesn't show that each rule is still there: one taken
  out later by hand is found by `firewall.sh --check`, which `verify.py --firewall` runs, not by this probe.
- **A private or shared one:** the launches' rule for that one range is there. It shows nothing of the others.
- **Either, while a server that already had rules is brought to newer ones:** the earlier rules stand until every
  new one is in, so the probe passes throughout, even when the script stops partway. The kit's `firewall` step
  and `verify.py --firewall` say whether the new set is whole.

**Names served on this server.** The firewall refuses a client's container that calls a public name
which resolves to this server. So the instance and Change Manager have a host entry for each such name
they call, at the proxy's address on their network. The client's own names are known; `served_here` gives
the others, such as the login service's, alert-hub's, or Healthchecks'. A name the server's proxy doesn't serve doesn't go
there. The landlord calls out through its service's own network, outside the reserved range, so it needs
none.

**DNS.** A container's DNS question leaves from its own network, so a launch can't ask a private DNS
server. `launch_dns` gives the public ones it asks. Every other container on a client's network asks Docker's
own DNS server, which asks the servers in `dns` in `/etc/docker/daemon.json` from the container's network, where
the rules hold. With none there, it asks those in the server's `/etc/resolv.conf`: from the server itself since
Docker 28, and from the container's network before that, but for a loopback one. When one asked from a container's
network is private or link-local, the kit stops at `clients' DNS`, before the rules go in. Then:

1. Set `"dns"` in `/etc/docker/daemon.json` to public servers, such as `["1.1.1.1", "1.0.0.1"]`, and leave the
   rest of the file as it is.
2. Restart Docker with `systemctl restart docker`. It restarts the server's containers, other work's too, so choose
   the time. Every container on the server then asks those servers, so check first that none needs a name only the
   private one knows.
3. Run the kit again.

The kit doesn't see a server given to Docker by `--dns` on its own command line, or to one container by its options.

**Bringing a running server to these rules.** No container restarts, and a connection that's already open stays
open:

1. Look for a member's app that uses a private address outside its own network, in its settings in Coolify. It
   would lose that service, so move the service or the app first.
2. Put this repository's folder at the commit to run, with `uv sync --frozen`, and run `kit.py --check` with the
   settings file. `clients' DNS` must be passed.
3. Run the kit. Its `firewall` step puts the new rules in, takes the earlier ones out after, and gives the boot
   service the new ranges. It comes before every container's step, so it's done even when a later step stops the run.
4. Run `.venv/bin/python deploy/dev/verify.py --firewall`, as root. It must give `passed`.
5. Test from each network, as below.

**Testing from a client's network.** First find a link-local and a private address, each with a port, that answer
from `--network bridge`, with the command above: a refusal proves nothing otherwise. Then run it with
`--network sds-<client>-apps`, and with `--network sds-<client>-instance`:

| Target | From the apps' network | From the instance's |
|---|---|---|
| The link-local address, such as `169.254.169.254` port 80 | No answer | No answer |
| The private address, off the server | No answer | An answer |
| The server's own address, `probe_port` and `published_port` | No answer | No answer |
| The app's database, at its address on the apps' network | An answer | Not on this network |
| The proxy, the last address in the network's subnet, port 443 | An answer | An answer |
| A public address, such as `1.1.1.1` port 443 | An answer | An answer |

An answer prints nothing and exits 0; no answer ends in `TimeoutError` and exits 1. Then ask for a public name in
place of an address, which must answer from both. The landlord's network has no way out, so nothing but its own
members answers there, and the landlord's probe tests a launch's.

## A server an earlier kit set up

A server that has one client from the kit just before this one needs no step by hand. The client's next run keeps
where its settings file is and changes the timer's service, and the run after it changes nothing. A second client's
run may come first: it finds the first one's file by the earlier timer. What follows is about older kits.

This kit's networks keep one address back for the proxy, and an earlier kit's don't. It finds those in
another shape, and stops with them left as they are. [Undo that run](#undoing-a-run) first, before a
landlord of this version starts there: it would move the proxy to its fixed address, and an app created
before would still call it at the old one.

An earlier kit's landlord has more access than this one's, and the kit changes no standing part, so it
stops there too, or waits for that landlord until its time limit when its container is gone. Undo that
run as well, which deletes the landlord's state.

A landlord made by an earlier kit has to be made again: the kit doesn't change its compose file.

## The networks

Each client has three, each in the reserved range:

| Network | On it | Way out |
|---|---|---|
| `sds-<client>-apps` | The members' apps, and the proxy | Yes |
| `sds-<client>-instance` | The instance, the record, Change Manager, and the proxy | Yes |
| `sds-<client>-landlord` | The landlord and this client's instance alone | No |

The proxy has one fixed address on each of the first two, the last in the subnet. Docker gives every
other container one from the subnet's lower half, so none takes it. Launches' networks are cut from
`launch_subnet`, which holds nothing else. No network has IPv6, which the firewall's rules don't cover.

Each time Coolify starts the proxy, by a restart of it or because it was gone, it joins it to
`sds-<client>-landlord` too, since the landlord and the instance are containers of Coolify's. The landlord looks every
30 seconds and takes it off. It knows the network by the two labels the kit gives it, `sds.client` and
`sds.network`, and leaves one it isn't sure of alone. `/health/ready` gives `proxy_off`, which changes no
status, and the heartbeat counts it:

- `failed`: the proxy is still on such a network, or no pass has finished in the last 5 minutes.
- `couldn't check`: no pass has finished yet, something couldn't be read, or a client on the list hasn't exactly
  one network with its labels.

`docker logs <landlord>` gives the reason, with the network or the client.

No network holds two clients' instances, and the landlord alone is on every client's landlord network. The instance and the landlord call each other over plain
HTTP by their containers' names there, and the landlord checks the credential at every ask.

## Undoing a run

It deletes the client's record and the landlord's state. Look at what each holds, and take a copy of
the record, before deleting it. First take out the put-back pass, so that nothing goes back:
`systemctl disable --now sds-put-back.timer`; delete `sds-put-back.timer` and `sds-put-back.service` from
`/etc/systemd/system`; `systemctl daemon-reload`; and delete each `put-back.*` file from
`/opt/sds`. Then, in this order:

1. In Coolify, delete the client's members' apps, `<client>-change-manager`, `<client>-instance`,
   `<client>-record`, and the service `sds-landlord`, each with its volumes. Then delete the two
   destinations, and the projects `sds-<client>` and `sds-landlord`.
2. The networks, for each of the first two:
   `docker network disconnect <network> <proxy>`. With the landlord gone, nothing takes the proxy off the third,
   so do the same there if the proxy is on it. Then
   `docker network rm sds-<client>-apps sds-<client>-instance sds-<client>-landlord`.
3. The firewall, last, since a launch's network must never stand without it:
   `systemctl disable sds-firewall.service`; delete `/etc/systemd/system/sds-firewall.service` and
   `/usr/local/lib/sds/firewall.sh`; `systemctl daemon-reload`; and take out each rule that
   `iptables -w -t mangle -S PREROUTING | grep sds-d161` lists, with
   `iptables -w -t mangle -D PREROUTING` and the rest of its line.
4. Delete `/opt/sds/<client>`, and the kit's token file.
5. A person revokes the Coolify token, the two machine accounts' tokens, and the GitHub App, and
   deletes the secrets.

**When other clients stay on the server,** keep the timer, the landlord, the firewall, and what the clients share,
and pause the put-back pass while you work. Take the client's part, `[clients.<client>]`, off the landlord's list
with [the command](#changing-the-landlords-list). Take a copy of its record. In Coolify, delete the client's
members' apps and databases, `<client>-change-manager`, `<client>-instance`, and `<client>-record`, each with its
volumes, and then its two destinations and the project `sds-<client>`, but not `sds-landlord`. Disconnect the landlord from `sds-<client>-landlord` and the proxy from the
other two, and from that one too if it's on it, and delete the three networks and `/opt/sds/<client>`. In step 5, take only what's this client's alone.
Then run the kit for a client that stays, which takes the rules for the other's apps out, and resume the pass.
The landlord's own records of what it created for the client stay, so ask the Warden before the same client is put
on this server again.

With one client, undo it whole. The landlord's state says what it created, so a Change Manager deleted by itself is
never made again.
