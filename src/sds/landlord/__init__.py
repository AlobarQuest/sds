"""The landlord.

Takes in:
An instance's ask, over HTTP on the private network it shares with the landlord, which has no public
address (`sds.identity_and_secrets.private_hosts`): `POST` to one of the asks' paths with the
instance's landlord credential as a bearer token and a JSON body of the ask's contract, as the
instance's landlord caller states it (`sds.identity_and_secrets.landlord*`): a short-lived GitHub
token for one repository, a deploy of one app at one commit, a set of one variable on one app, a
secret value to place in one app's container, one of the six launch asks (start, write, run, close
its network, read out, and remove), one of the three onboarding asks (create a member's app, its
database, or the client's Change Manager, `create_asks`), a restart or a read of logs
(`hosting_asks`), or a backup of one of the client's databases (`backups`). Its settings
(`settings`) come from its environment at start. At each ask it reads its list of each client's
resources, share, and public names (`clients`; `client_list` says which list is in use), the SHA-256
of each client's credential (`credentials`), its record of each launch and each resource it created
(`journal`, `created`), and of each takeover's move (`moves`), and, through its vendor adapters, the
GitHub App's key (`github_app`), a member's code (`members_code`), Coolify's token (`coolify`), and
each client's R2 credential and bucket (`backup_settings`, `r2`), each where it's placed, and Docker
over its socket (`docker`), whose events say that a container started (`docker_events`). At
each heartbeat it reads the address it's sent to, where that's placed (`heartbeat`). It reads the
list of approved releases from the public repository, with no credential (`approved_releases`). Its
tools take: `issue_credential`, a client's name, the hashes file, and the path to write a new
credential to; `change_list`, a new list on its standard input; `take_over`, a client's name and the
uuids of an app that already runs and of its databases; `move_app`, what the client approved of that
on its standard input, or the client and the app to show or to put back; `restore_state`, its own
bucket, credential, and R2 host, a copy of its state by key, and the empty folder to restore it
into; `restore`, a client's name, its record's backup by key, and the container and the empty
database to restore it into.

Gives out:
For an ask, the contract's reply: a token for the one repository, started (202, the ask echoed), set
or placed (200, the value never echoed), a launch's answer (`launch_asks`), created (200, the name),
or backed up (200, the backup's time, size, checksum, and key); the one refusal (403) for a name not
on the asking client's own list or a launch it didn't create for that client, a create's refusal for
limits past the client's share, and a backup's for a database not of Postgres or a dump past its
cap; 401 with no detail for a credential it doesn't know; 400 for a body not of its contract; 413
past its cap on a body; and 503 with no detail when a vendor, its list, its record, its hashes, the
client's share, the firewall's probe, or Coolify's version couldn't check, or the version isn't one
SDS is tested on. `/health` gives 200, `/health/ready` each check's answer (`readiness`) and whether
the heartbeat is set up, and `/version` the commit it was built from. Each request writes one JSON
log line to stdout that holds no secret.
On its schedules (`schedule`), it removes each launch past its time limit (`reaper`), probes the
firewall (`launch_network`), holds the proxy at its address on each client's networks
(`proxy_networks`) and off its landlord network (`proxy_off`), holds each app and database that a
takeover's move names on its client's network (`moves`, `hold_moves`), reads Coolify's version until
it's a tested one (`coolify_version`), asks whether Docker and Coolify reply (`health_checks`),
copies its own state to a bucket of its own each night (`state_copy`), compares what runs with the
approved release (`running_release`), and sends a heartbeat of its health, and one of that
comparison, each to the address placed for it (`heartbeat`).
Its tools: `change_list` puts a new list in place, whole, only when all of it is good, and names
each problem; `issue_credential` writes a new credential to the file given, for the owner alone, and
stores only its SHA-256, which rotates one client's credential alone; `take_over` keeps the list of
what a takeover would take, and proves its databases' backups; `move_app` moves the app and its
databases to the client's network at the commit that runs, writing the move's record, prints that
record (`move_shown`), and puts them back (`put_back_app`); `restore_state` puts a copy of its own
state back whole, or nothing of it; `restore` restores a record's backup into an empty database, and
compares it with the backup's manifest. Those four answer passed, failed, or couldn't check.

It runs outside every instance, as its own image (`python -m sds.landlord`), and no other area
imports it: its code never ships in an instance.
"""
