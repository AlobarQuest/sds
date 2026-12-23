# The dev Coolify run

How to stand up the landlord, one instance, and its Change Manager on the dev Coolify for the test
client `devtest` and its test member, and pass one Update work through all seven stages, approved
in Change Manager (R6). Each step gives its exact command, why it's there, and a check of its result
at the source. The secrets and settings are in
[the tables](dev-coolify-secrets-and-settings.md), the member in [its spec](dev-test-member.md), and
the scripts in `deploy/dev/`.

Where the landlord's onboarding asks aren't built yet (B7), a person stands in: each such step says
so, and names the ask that replaces it. The gate's report keeps the by-hand log at the end, as HQ's
call of 2026-12-16 asks.

## Before you start

**The gaps.** The run can't pass all seven stages until each of these is closed. A step blocked by
one names it.

1. **Closed (R6c): the landlord's image.** `images/landlord/Dockerfile`, built and pushed by the
   images workflow, which gives its digest; `/run/sds` and `/var/lib/sds-landlord` are its process
   user's.
2. **Closed (R6d): the instance serves its web application.** `sds-instance` serves the four paths
   and health on port 8000 beside the runner (`src/sds/instance/serving.py`), and `/health/live`
   gives the running commit in the model's one field for it (`COMMIT_FIELD`).
3. **Nothing makes or rotates Change Manager's credential yet** (B2). The instance reads it at its
   start by `change_manager_credential_secret` and holds its fingerprint (R6d), and refuses to start
   without it; until B2, the Warden mints it by hand (W3) and S13 places it in Change Manager.
4. **Closed (R6d): an entry point applies the record's migrations and grants.** S11 runs
   `sds-migrate-record`.
5. **Closed (R6f): the instance reads its record.** `sds.instance.outside` joins the readers of
   members, what's known of each (directives and house rules), version limits, footprints (their
   Release part, Make part, and databases), and repositories to the record through
   `MembersOnTheRecord`, and the npm members and their locked versions through `NpmOnTheRecord`,
   which asks the secret store station for a GitHub token. A member is one whose record holds
   onboarding's entry (S13b); a record that can't be read is couldn't check, never none.
6. **The landlord's onboarding asks (B7)**: creating a member's app and database, the instance, and
   Change Manager, and placing the instance's Bitwarden token. S9 to S13 stand in for them.
7. **The infraops tools for a Coolify destination, a volume, a bind mount, and a file mount aren't
   confirmed.** This repository holds no copy of infraops' tool list. S0 lists it; for each tool it
   lacks, the Warden stands in through Coolify's UI (W6), and the by-hand log says so. Coolify
   4.7.11 also drops `--group-add` from an application's Custom Docker Options, with no error: the
   options it turns into compose keys (`DOCKER_RUN_OPTION_MAPPING`) don't include it. So the
   landlord, whose process needs the Docker socket's group, is a Coolify service made from a
   compose file (S8). 4.7.11 has no `POST /applications/dockercompose` either, so infraops'
   `coolify_create_application_dockercompose` gets a 404.
8. **Closed (R6e): a client network reaches a `*.dev.alobar.net` host by its name.** The name
   resolves to the server's address, which D-161's rule refuses from the client range (S3's
   check), so a client's container resolves each public name it calls to the proxy's address on its
   own network instead, by a host entry. The landlord gives each app it creates one entry for each
   of its client's apps' names, by `SDS_LANDLORD_CLIENT_NAMES`, at the proxy's address it reads
   from Docker at the create (`src/sds/landlord/client_names.py`), through Coolify's
   `custom_docker_run_options`. An app never gets its Change Manager's name (rule 19, D-155).
   Until B7, H1 gives S9 and S12 their entries by hand. The firewall rule stays whole.

**The two private hosts.** The instance and the landlord have no public address: no domain, no
route on the proxy, and no DNS name. Each is called over plain HTTP by its container's name, on a
Docker network S3 makes, and still checks its caller's credential at every request
(`src/sds/identity_and_secrets/private_hosts.py`):
- Change Manager calls the instance, `devtest-instance`, on `sds-devtest-instance`, port 8000.
- Every client's instance calls the landlord, `landlord-<landlord uuid>`, on `sds-landlord`, port
  8080. Only the landlord and instances are on that network, and it has no way out.

**Where commands run.** A read on the dev server is `vps_exec(instance="dev", command="...")`. A
command fed a secret or a script on its standard input runs on the Mac mini, where the dev server is
the OrbStack machine `local-dev-ops-vm`: `orb -m local-dev-ops-vm sudo ...`, since `vps_exec` takes no input. Coolify
changes only through the infraops tool server, with `instance="dev"` (a workshop tool; SDS never
calls it). Bitwarden is read as SDS HQ's account, as sds-hq's page on HQ's own identity, in its `docs/operations/`, says.

**Placing a file by hand (P1).** Until B7, a session places a secret file the landlord would place
(D-168): the value goes from Bitwarden through pipes to the file, and is never in an argument, a
log, or the transcript (rule 23). Docker refuses `docker exec` into a restarting container, and a
container that refuses to start without the file restarts until it's there, so the command first
waits, in the same shell, until the container runs:

```sh
bws secret get <secret id> --output json --color no | jq -j .value \
  | orb -m local-dev-ops-vm sudo sh -c 'until [ "$(docker inspect -f "{{.State.Running}} {{.State.Restarting}}" <container>)" = "true false" ]; do sleep 1; done
    exec docker exec -i -u 0 <container> sh -c "umask 077 && cat > /run/sds/<name> && chown \"\$(stat -c %u:%g /run/sds)\" /run/sds/<name> && chmod 0400 /run/sds/<name>"'
```

Check: `vps_exec(instance="dev", command="sudo docker exec <container> stat -c '%a %U %s' /run/sds/<name>")`
gives `400`, the process's user, and a size above 0. A file in a container is gone when Coolify
makes a new container, so P1 runs again after each redeploy or restart (R1) of that service. For the
instance, N1 runs again too.

**Joining the instance to the landlord's network by hand (N1).** Coolify puts an application on its
destination's network alone, so until B7 a session joins the instance's container to the landlord's:
`orb -m local-dev-ops-vm sudo docker network connect sds-landlord devtest-instance`. A new container
isn't on it, so N1 runs after each deploy of the instance; until it does, each of the instance's
asks to the landlord is couldn't check. Check, from inside the instance's container:
`vps_exec(instance="dev", command="sudo docker exec devtest-instance /app/.venv/bin/python -c \"import urllib.request; print(urllib.request.urlopen('http://landlord-<landlord uuid>:8080/health', timeout=10).read().decode())\"")`
prints `{"status": "live"}`, and
`vps_exec(instance="dev", command="sudo docker network inspect sds-landlord --format '{{range .Containers}}{{.Name}} {{end}}'")`
lists the landlord's container and each client's instance, and nothing else: not `coolify-proxy`.

**Restarting the landlord (R1).** The landlord is a Coolify service (S8), and Coolify's restart of a
service can delete its image, so a restart, as after a change to its environment, is three acts:
`coolify_control(resource_type="services", uuid="<landlord uuid>", action="stop", instance="dev")`;
`vps_exec(instance="dev", command="sudo docker pull ghcr.io/alobarquest/sds-landlord:<commit>")`;
then the same `coolify_control` with `action="start"`. Then P1 for its two files, and S8's check.

**Host entries by hand (H1).** Until B7, a session gives each container it creates on a client
network an entry for each public name it calls (gap 8), from `SDS_LANDLORD_CLIENT_NAMES` for
`devtest`:
- The member's app (S9), on `sds-devtest-apps`: the client's `apps` names alone,
  `member.dev.alobar.net`. Never Change Manager's: a member's app can't reach its instance's side
  (rule 19).
- The instance (S12), on `sds-devtest-instance`: the client's `change_manager` and `apps` names,
  `change-manager.dev.alobar.net` and `member.dev.alobar.net`, whose health and running commit it
  reads.
- Change Manager (S13): none. It calls the instance by its container's name, which Docker resolves.

The steps:
- Read the proxy's address on each network:
  `vps_exec(instance="dev", command="sudo docker inspect coolify-proxy --format '{{range $n, $e := .NetworkSettings.Networks}}{{$n}} {{$e.IPAddress}} {{end}}'")`
  gives each network with its address. Never guess one: no address for the network means S3
  hasn't run since the proxy's last restart.
- On the create, set `custom_docker_run_options` to one `--add-host <name>:<address>` for each of
  that container's names, separated by spaces, at the proxy's address on that network, such as
  `"--add-host member.dev.alobar.net:10.240.250.2"` for the member's app, and
  `"--add-host change-manager.dev.alobar.net:10.240.251.2 --add-host member.dev.alobar.net:10.240.251.2"`
  for the instance. Coolify gives the container these as `extra_hosts`. When infraops'
  create tool doesn't take `custom_docker_run_options` (S0), the Warden enters the same text in the
  application's "Custom Docker Options" in Coolify's UI before its first deploy (W6), and the
  by-hand log says so.
- Check, once S9 has run, with the proxy's address on `sds-devtest-instance`: a container there
  reaches the member's app by its name through the proxy:
  `vps_exec(instance="dev", command="sudo docker run --rm --network sds-devtest-instance --add-host member.dev.alobar.net:<proxy address> docker.io/library/python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 python3 -c \"import urllib.request; print(urllib.request.urlopen('https://member.dev.alobar.net/health', timeout=10).status)\"")`
  prints `200`; and S3's check of the server's own address still
  gives `exit 0` (refused).
- Check, once S9 has run: the member's app holds no entry but its apps' names:
  `vps_exec(instance="dev", command="sudo docker inspect <member app container> --format '{{.HostConfig.ExtraHosts}}'")`
  lists `member.dev.alobar.net` alone.
- A restart of the proxy can give it a new address on a network when S3 runs again: run the first
  read again, and where an address changed, set each container's options again and redeploy it.

## The session's part, before the Warden

**S0. List infraops' Coolify tools.** Ask the infraops tool server for its tools, and note whether
each of these is there and takes the arguments named: `coolify_create_project`,
`coolify_create_application_dockerimage` and `coolify_create_application_public` (with
`destination_uuid`), `coolify_create_database` (with `destination_uuid` and `image`),
`coolify_create_app_env`, `coolify_deploy`, `coolify_get_application`, `coolify_create_service`,
`coolify_bulk_update_service_envs`, `coolify_control`, and a tool for a volume, a
bind mount, a file mount, and a destination. Why: gap 7. Check: the list is in the gate's report.

**S1. Read the dev server's facts.**
- The server's own IPv4 address: `vps_exec(instance="dev", command="ip -4 -o addr show scope global")`.
  It's `SDS_LANDLORD_SERVER_ADDRESS`.
- A probe port: `vps_exec(instance="dev", command="sudo ss -H -ltnp '( sport = :22 )'")` shows a
  listener whose process is `sshd`. Why: a port Docker publishes is rewritten before INPUT and goes
  through FORWARD, which the firewall rule doesn't touch, so the probe would connect and the
  landlord would refuse every launch. If 22 has no host process, pick another port that has one.
- The reserved range is free:
  `vps_exec(instance="dev", command="sudo docker network inspect $(sudo docker network ls -q) --format '{{.Name}} {{range .IPAM.Config}}{{.Subnet}} {{end}}'")`
  lists no subnet inside `10.240.0.0/16`, and `ip -4 route` none either.
- Coolify's API is at an https host with no port, as the landlord's outbound guard sends:
  `vps_exec(instance="dev", command="curl -sS -o /dev/null -w '%{http_code}' https://<coolify host>/api/health")`
  gives `200`. That host is `SDS_LANDLORD_COOLIFY_HOST`. On the dev server it's the Mac mini's
  Tailscale name, `devons-mac-mini.tail70f862.ts.net`: the Mac's port 443 is OrbStack's forward to
  the server's `coolify-proxy`, where `/data/coolify/proxy/dynamic/dev-coolify-api-tailscale.yml`
  routes that host's `/api` to `coolify:8080`, with the Mac's `tailscale cert` in
  `/data/coolify/proxy/certs/`. localops' `scripts/run-dev-coolify-cert.sh`, a daily LaunchAgent on
  the Mac, renews the cert and writes both files; its Healthchecks check `dev-coolify-cert` fails
  when the served cert has under 14 days left, and this check then gives `000`.
- The wildcard domain dev Coolify gives apps, from `coolify_get_server(uuid="<server uuid>", instance="dev")`.
  Each `*.dev.example.test` in the examples becomes a host under it; only Change Manager and the
  member's app have one. On the dev server it's
  `https://dev.alobar.net`:
  - Cloudflare holds `*.dev.alobar.net`, a DNS-only A record to the server's address.
  - The Warden's router drops a public name that answers a private address, so Tailscale's DNS
    sends `dev.alobar.net` to `1.1.1.1`. The Mac and the server both resolve through it.
  - The proxy's `letsencrypt-dns` resolver gets a wildcard cert for `dev.alobar.net` and
    `*.dev.alobar.net` by DNS challenge. Coolify's labels ask for an HTTP challenge, which can't
    pass for a private address, so `/data/coolify/proxy/dynamic/dev-alobar-net-wildcard.yml` makes
    that cert the default, and the proxy serves it for every host under the domain.
  - The resolver reads Cloudflare's token from `/data/coolify/proxy/cloudflare-dns-token` (root,
    `600`), through `CF_DNS_API_TOKEN_FILE`. The token is `dev-traefik-cloudflare-dns-token` in
    `sds-landlord`, limited to the `alobar.net` zone's DNS.
  - The resolver's lines are in the proxy's saved configuration in Coolify, so a restart keeps them.
- The images pull: `vps_exec(instance="dev", command="sudo docker pull ghcr.io/alobarquest/sds-instance:<commit>")`,
  where `<commit>` is `main`'s head that the image workflow pushed (its job summary gives the digest).
  A refusal means W4 is needed.

**S2. The firewall rule (D-161).**
`orb -m local-dev-ops-vm sudo bash -s -- 10.240.0.0/16 < deploy/dev/firewall.sh`. Why: the landlord refuses
to make a client network when the server's address is reachable from one. It checks first and
prints each change as a JSON line; it ends `"answer": "passed"` and exits 0. Check:
`vps_exec(instance="dev", command="sudo iptables -w -S INPUT 1")` prints the rule with
`--comment sds-d161`. The rule isn't kept across a reboot: run S2 again after one (the landlord's
probe refuses every launch until then).

**S3. The test client's two networks, and the landlord's (D-155).**
`orb -m local-dev-ops-vm sudo bash -s -- devtest 10.240.0.0/16 10.240.250.0/24 10.240.251.0/24 10.240.249.0/24 < deploy/dev/networks.sh`.
Why: the apps network and the instance network, each in the reserved range, with the proxy on both;
and `sds-landlord`, which every client's instance shares with the landlord, with no way out and no
proxy. Every client's run gives the same landlord subnet.
It ends `"answer": "passed"`. Check:
`vps_exec(instance="dev", command="sudo docker network inspect sds-devtest-apps sds-devtest-instance sds-landlord --format '{{.Name}} {{.Internal}} {{range .IPAM.Config}}{{.Subnet}}{{end}} {{range .Containers}}{{.Name}} {{end}}'")`
gives each subnet, with `false` and `coolify-proxy` for the client's two, and `true` and no
`coolify-proxy` for `sds-landlord`. Then check that the rule refuses a client network, as the
landlord's probe will:
`vps_exec(instance="dev", command="sudo docker run --rm --network sds-devtest-apps docker.io/library/python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 python3 -c \"import socket,sys; s=socket.socket(); s.settimeout(5); sys.exit(0 if s.connect_ex(('<server address>', 22)) else 1)\"; echo exit $?")`
gives `exit 0` (refused). `exit 1` means the server answered: stop, the rule isn't working.
A new proxy container leaves the client's two networks, so run S3 again after every restart of the proxy.

**S4. The test member.** In a new scratch folder outside every repository, write the files in
[its spec](dev-test-member.md), then:
- `npm install --ignore-scripts`; `npm ls ms` gives `ms@2.0.0`, and `npm outdated ms` lists `2.1.3`
  as latest. Why: Update needs one dependency behind.
- `gh repo create AlobarQuest/sds-devtest-member --public`, then commit every file with the lock
  file and push `main`. Why: a member starts as a repository; public, since it holds nothing but this
  test, so Coolify builds it with no deploy key.
- The branch rule: `gh api -X PUT repos/AlobarQuest/sds-devtest-member/branches/main/protection --input -`
  with `{"required_status_checks": {"strict": false, "contexts": ["test"]}, "enforce_admins": false, "required_pull_request_reviews": null, "restrictions": null}`.
  Why: Verify reads the required checks from this rule.
- Check: `gh api repos/AlobarQuest/sds-devtest-member/branches/main/protection/required_status_checks --jq .contexts`
  gives `["test"]`, and `gh run list -R AlobarQuest/sds-devtest-member --workflow test.yml -L 1` shows
  `success` on `main`'s head.

**S5. The Coolify projects.** `coolify_create_project(name="sds-landlord-dev", instance="dev")` and
`coolify_create_project(name="sds-devtest", instance="dev")`. Why: one for the landlord, one for the
test client's resources. Check: `coolify_list_projects(instance="dev")` lists both.

## The Warden's part

Only what needs the Warden. Reply on the gate when it's done; never send a value: the session finds
each secret by name, reading ids and names only.

- **W1. The GitHub App.** Create a GitHub App on AlobarQuest, `sds-landlord-dev`, with no webhook
  and these repository permissions: Contents read and write, Pull requests read and write, Checks
  read, Commit statuses read, Administration read, Metadata read. Generate a private key, save it in
  Bitwarden project `sds-landlord` as `landlord-github-app-key`, and delete the downloaded file.
  Install the App on `AlobarQuest/sds-devtest-member` alone. Tell the session the App's id and the
  installation's id; neither is a secret.
- **W2. Bitwarden.** Create the projects `sds-devtest-sds` and `sds-devtest-client` (and
  `sds-landlord` if it isn't there), and the machine account `sds-devtest`, with read and write on
  `sds-devtest-sds` and read on `sds-devtest-client`, nothing else. Mint its access token into
  `sds-landlord` as `devtest-bitwarden-token`. Grant SDS HQ's machine account read on
  `sds-landlord` and `sds-devtest-sds`, which the session's by-hand steps read.
- **W3. The secrets.** Mint, each a value only:
  - in `sds-landlord`, `landlord-coolify-token`: a dev Coolify API token with read, write, and
    deploy;
  - in `sds-devtest-sds`, `devtest-record-password` and `devtest-record-owner-password`: each 40
    random letters and digits, nothing else, so psql's `\set` in S10 takes each whole;
    `devtest-alert-hub-token`: an alert-hub token for `devtest`, with alert-hub's host; and
    `devtest-change-manager-credential`: 43 random URL-safe characters, Change Manager's credential
    (gap 3: B2 will make it);
  - in `sds-devtest-client`, `devtest-model-key`: the client's model key. The run's Update calls no
    model and `model_cost = 0` allows no spend, so a key with no credit does.
- **W4. Only if S1's pull was refused:** let the dev server pull the GHCR images, with a GitHub token
  that reads them, logged in once on the server (`docker login ghcr.io`, the token on its standard
  input).
- **W5. Alobar ID.** Register Change Manager as a client whose audience is
  `sds-devtest-change-manager`, sending back to `https://change-manager.<dev domain>/signed-in`.
  Make the test client's login and note its subject. Tell the session the issuer, the published
  keys', authorization, and token addresses, the login's subject, and the Warden's view's audience
  and login.
- **W6. Only for the tools S0 found missing (gap 7):** in dev Coolify's UI, add the destinations
  `sds-devtest-apps` and `sds-devtest-instance` on the server (they exist from S3, so Coolify uses
  them as they are), and each volume, bind mount, or file mount a step below names, when the session
  asks. Coolify's form fills a destination's network with a generated name, and makes that network
  outside the reserved range: set the network to the destination's own name. Check:
  `vps_exec(instance="dev", command="sudo docker exec coolify-db psql -U coolify -d coolify -Atc 'select name, network from standalone_dockers'")`
  gives each destination's network as its name.

## The session's part, after the Warden

**S6. Read the ids.** `bws project list --color no`, then for each of the three projects
`bws secret list <project id> --output json --color no | jq '[.[] | {id, key}]'`. Why: `secret list`
returns values, so the filter keeps them out of the transcript. Copy each `deploy/dev/*.example.toml`
file to a scratch folder outside every repository, drop `.example` from each name, and fill in
each id, host, and placeholder. Check, from this repository's root, before any is used:
`.venv/bin/python -c 'import sys; from pathlib import Path; from sds.instance.the_instances_settings import read_the_instances_settings as read; read(Path(sys.argv[1])); print("read whole")' <scratch>/instance.settings.toml`
prints `read whole`, and the same with `sds.change_manager.settings`' `read_change_managers_settings`
for Change Manager's file. A bad setting raises, naming it (rule 20).

**S7. The landlord's list.** Fill `clients.toml` with the installation id from W1 (the apps' uuids
come in S9 and S13). It goes on the landlord's volume in S8.

**S8. The landlord.** Its image is `ghcr.io/alobarquest/sds-landlord:<commit>`, deployed as a
Coolify service from `deploy/dev/landlord.compose.yaml`. The file gives the process the Docker
socket's group, which Coolify drops from Custom Docker Options (gap 7), and holds no value.
- The socket's group on the server: `vps_exec(instance="dev", command="stat -c %g /var/run/docker.sock")`.
  It's `SDS_DOCKER_SOCKET_GID`.
- `coolify_create_service(project_uuid="<sds-landlord-dev>", server_uuid="<server uuid>", destination_uuid="<the server's coolify destination>", name="sds-landlord", docker_compose_raw="<the file's text>", instance="dev")`,
  with no `urls`: the landlord has no public address, and instances reach it on `sds-landlord`,
  which the file joins (S3 made it). Then each variable in
  `landlord.environment.example.toml`, filled, and `SDS_DOCKER_SOCKET_GID`, by
  `coolify_bulk_update_service_envs`. The file holds the state
  volume at `/var/lib/sds-landlord` and the bind mount of `/var/run/docker.sock` (HQ's call of
  2026-12-16: the landlord reaches Docker over its socket). Why: the landlord holds the hosting
  credential (rule 18).
- `coolify_control(resource_type="services", uuid="<landlord uuid>", action="start", instance="dev")`.
  Its container is `landlord-<landlord uuid>`, which is the instance's `landlord_host`: put it in
  `instance.settings.toml`. It starts with no list and no hashes, which it reads
  only at an ask. Then its launches folder, which the image doesn't make:
  `orb -m local-dev-ops-vm sudo docker exec <landlord container> mkdir -m 0700 /var/lib/sds-landlord/launches`.
- Put `clients.toml` on the volume:
  `orb -m local-dev-ops-vm sudo docker exec -i <landlord container> sh -c 'cat > /var/lib/sds-landlord/clients.toml' < clients.toml`.
- P1 for `landlord-github-app-key` to `github-app-key`, and `landlord-coolify-token` to
  `coolify-token`. Each is read at each ask, so neither needs a restart.
- Check, from inside its container:
  `vps_exec(instance="dev", command="sudo docker exec <landlord container> /app/.venv/bin/python -c \"import urllib.request as u; got = [u.urlopen('http://127.0.0.1:8080' + p, timeout=10).read().decode() for p in ('/version', '/health')]; print(*got); raise SystemExit('<commit>' not in got[0])\"; echo exit $?")`
  prints its commit, `{"status": "live"}`, and `exit 0`; `exit 1` is another commit or no answer. And `vps_exec(instance="dev", command="sudo docker logs --tail 5 <landlord container>")`
  holds `"started"` with that commit, and no `"start refused"` and no `"a pass of the reaper
  failed"`. `sudo docker inspect --format '{{.HostConfig.GroupAdd}}' <landlord container>` lists the
  socket's group, and `sudo docker exec <landlord container> id` shows it among the groups.
  `sudo docker inspect --format '{{json .Config.Labels}}' <landlord container>` holds no
  `traefik.http.routers`, and N1's second check lists the landlord's container alone.
- Check its way out, since `sds-landlord` has none: Coolify also joins a service's containers to the
  service's own network, which the file doesn't name.
  `vps_exec(instance="dev", command="sudo docker exec <landlord container> /app/.venv/bin/python -c \"import urllib.request as u; print(u.urlopen('https://api.github.com/zen', timeout=10).status)\"")`
  prints `200`. Anything else: stop, since the landlord reaches neither GitHub nor Coolify.

**S9. The member's app.** A person stands in for B7's create-an-app ask.
`coolify_create_application_public(project="sds-devtest", git_repository="https://github.com/AlobarQuest/sds-devtest-member", git_branch="main", build_pack="dockerfile", ports_exposes="3000", domains="https://member.<dev domain>", destination_uuid="<sds-devtest-apps destination>", limits_cpus="0.5", limits_memory="256m", custom_docker_run_options="<H1's entries for sds-devtest-apps>", instance="dev")`,
then `coolify_deploy(uuid="<app uuid>", instance="dev")`. Why: Release deploys it through the
landlord, by the name `devtest-member-app`. Check: `verify.py` with the member's entry gives
`passed`, and the commit it reports is
`git ls-remote https://github.com/AlobarQuest/sds-devtest-member main`'s. The services file's member
entry holds no commit, since Release changes it.
Before the first deploy, set the app's "Source commit availability" (the Advanced tab in Coolify
4.7.11) to "Available during build" (W6): the member's Dockerfile takes `SOURCE_COMMIT` as a build
argument, and Coolify gives it only at runtime by default. A 503 from `/running-commit` means the
build got no `SOURCE_COMMIT`: set it and deploy again. Put the app's uuid in `clients.toml` as `devtest-member-app` and
copy it to the landlord's volume as in S8.

**S10. The record's database.** A person stands in for the landlord's create-the-instance ask.
- Pin the image: `docker buildx imagetools inspect postgres:17 --format '{{.Manifest.Digest}}'`.
- `coolify_create_database(type="postgresql", name="devtest-record", project="sds-devtest", destination_uuid="<sds-devtest-instance destination>", image="postgres@<digest>", is_public=false, instance="dev")`,
  then start it. The image names the digest alone: Coolify 4.7.11 refuses a tag and a digest
  together (`postgres:17@<digest>`) as a bad image format. Its uuid is the container's name on the network, `record_host`.
- The roles and the database, as the superuser Coolify made, over the container's own socket:

```sh
{ bws secret get <owner password id> --output json --color no | jq -r '"\\set owner " + .value'
  bws secret get <record password id> --output json --color no | jq -r '"\\set running " + .value'
  cat <<'SQL'
SELECT 'CREATE ROLE sds_owner LOGIN PASSWORD ' || quote_literal(:'owner')
  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'sds_owner') \gexec
SELECT 'CREATE ROLE sds_running LOGIN PASSWORD ' || quote_literal(:'running')
  WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'sds_running') \gexec
SELECT 'CREATE DATABASE sds_record OWNER sds_owner'
  WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'sds_record') \gexec
SQL
} | orb -m local-dev-ops-vm sudo docker exec -i <database container> sh -c 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres'
```

  Each statement runs only when what it makes is missing, so a second run changes nothing (rule
  21), and psql prints no statement it runs.
- Check, the query on standard input:

```sh
printf '%s\n' "select rolname from pg_roles where rolname in ('sds_owner', 'sds_running') order by 1;" \
  "select datname || ' ' || pg_get_userbyid(datdba) from pg_database where datname = 'sds_record';" \
  | orb -m local-dev-ops-vm sudo docker exec -i <database container> sh -c 'psql -U "$POSTGRES_USER" -d postgres -At'
```

  prints exactly `sds_owner`, `sds_running`, and `sds_record sds_owner`, one to a line.

**S11. The migrations and grants.** `sds-migrate-record`, from the instance's image, on the
instance network, as the record's owner. It reads the instance's settings file, filled in S6, for
the record's host, port, database, and both roles, and the owner's password on standard input.
First put the settings file on the server, where S12's file mount reads it too (it holds IDs and
names, no secret):

```sh
orb -m local-dev-ops-vm sudo sh -c 'mkdir -p /opt/sds-dev/devtest && cat > /opt/sds-dev/devtest/settings.toml' \
  < <scratch>/instance.settings.toml
bws secret get <owner password id> --output json --color no | jq -j .value \
  | orb -m local-dev-ops-vm sudo docker run --rm -i --network sds-devtest-instance \
    -v /opt/sds-dev/devtest/settings.toml:/etc/sds/settings.toml:ro \
    --entrypoint /app/.venv/bin/sds-migrate-record ghcr.io/alobarquest/sds-instance:<commit> \
    --settings /etc/sds/settings.toml
```

It exits 0 with the last line `"the record's migrations and grants are applied"`; 3 (couldn't
check) when it can't connect, whether the record doesn't answer or refuses the owner's role or
password; 1 when a step fails; 2 on a bad setting or no password.
A second run changes nothing (rule 21), so run it again after a failure.
Why: the instance's role may only read and add (rule 28), and the instance doesn't migrate (gap 4,
closed). Check:
`vps_exec(instance="dev", command="sudo docker exec <database container> psql -U sds_owner -d sds_record -Atc 'select version_num from alembic_version'")`
gives `0002_member_entries`.

**S12. The instance.** A person stands in for the landlord's create-the-instance ask.
- `coolify_create_application_dockerimage(project="sds-devtest", docker_registry_image_name="ghcr.io/alobarquest/sds-instance", docker_registry_image_tag="<commit>", ports_exposes="8000", autogenerate_domain=false, custom_internal_name="devtest-instance", destination_uuid="<sds-devtest-instance destination>", limits_cpus="1", limits_memory="1024m", custom_docker_run_options="<H1's entries for the instance>", instance="dev")`,
  with S11's `settings.toml` as a host file mount (W6: Coolify's "Host file mount", from
  `/opt/sds-dev/devtest/settings.toml`) at `/etc/sds/settings.toml`. It has no domain: Coolify
  makes one up unless `autogenerate_domain` is false. `custom_internal_name` fixes its container's
  name, `devtest-instance`, which Change Manager's `instance_address` gives, across deploys. When
  infraops' create tool takes neither (S0), the Warden clears the domain and sets the consistent
  container name in Coolify's UI before the first deploy (W6), and the by-hand log says so.
- Deploy it. Until the token is there the instance refuses to start and Coolify restarts it, so
  each file below waits for it to run, as P1 does; the window between restarts is short.
- The Warden's stop, held, before the token, so the instance never runs a pass without it:
  `orb -m local-dev-ops-vm sudo sh -c 'until [ "$(docker inspect -f "{{.State.Running}} {{.State.Restarting}}" devtest-instance)" = "true false" ]; do sleep 1; done; printf "stop\n" | docker exec -i -u 0 devtest-instance sh -c "cat > /run/sds/wardens-stop && chown \"\$(stat -c %u:%g /run/sds)\" /run/sds/wardens-stop"'`.
  Why: the instance acts on nothing until S14 (rule 35).
- P1 for `devtest-bitwarden-token` to `bitwarden-token`.
- The landlord credential (D-126), made in the landlord's container and moved from file to file:

```sh
orb -m local-dev-ops-vm sudo docker exec <landlord container> /app/.venv/bin/python -m sds.landlord.issue_credential \
  --hashes /var/lib/sds-landlord/hashes.json --client devtest --to /var/lib/sds-landlord/devtest-credential
orb -m local-dev-ops-vm sudo docker exec <landlord container> cat /var/lib/sds-landlord/devtest-credential \
  | orb -m local-dev-ops-vm sudo docker exec -i -u 0 devtest-instance sh -c \
    'umask 077 && cat > /run/sds/landlord-credential && chown "$(stat -c %u:%g /run/sds)" /run/sds/landlord-credential && chmod 0400 /run/sds/landlord-credential'
orb -m local-dev-ops-vm sudo docker exec <landlord container> rm /var/lib/sds-landlord/devtest-credential
```

- N1, once the instance has started.
- The instance reads Change Manager's credential, `devtest-change-manager-credential`, from
  Bitwarden once at its start, and refuses to start without it, naming
  `change_manager_credential`: it starts only once the Bitwarden token is placed. Coolify restarts
  it after a refusal; P1's file stays while the container does.
- Check: `vps_exec(instance="dev", command="sudo docker logs --tail 20 devtest-instance")` holds
  `"the instance started"` with the commit, and after it neither `"refuses to start"` nor `"the
  server couldn't start"`: the refusals before it are the ones before the token was placed. P1's
  check passes for each placed file, and N1's checks pass. From inside its container,
  `vps_exec(instance="dev", command="sudo docker exec devtest-instance /app/.venv/bin/python -c \"import urllib.request as u; got = [u.urlopen('http://127.0.0.1:8000/health/' + p, timeout=10).read().decode() for p in ('live', 'ready')]; print(*got); raise SystemExit('<commit>' not in got[0])\"; echo exit $?")`
  prints the running commit, `ready`, and `exit 0`, once S11 has run; `exit 1` is another commit, or
  an instance that isn't live or ready.
- Check that nothing on the apps network reaches it (rule 19): its labels
  (`sudo docker inspect --format '{{json .Config.Labels}}' devtest-instance`) hold no
  `traefik.http.routers`. Then run this twice, the first time with `--network sds-devtest-instance`,
  which must give `exit 0`, since otherwise the second shows nothing:
  `vps_exec(instance="dev", command="sudo docker run --rm --network sds-devtest-apps docker.io/library/python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 python3 -c \"import socket; socket.create_connection(('<its address on sds-devtest-instance>', 8000), 5)\"; echo exit $?")`
  as written gives `exit 1`. `exit 0` means the apps network reached it: stop.

**S13. Change Manager.** A person stands in for onboarding's create-Change-Manager ask.
`coolify_create_application_dockerimage(project="sds-devtest", docker_registry_image_name="ghcr.io/alobarquest/sds-change-manager", docker_registry_image_tag="<commit>", ports_exposes="8000", domains="https://change-manager.<dev domain>", destination_uuid="<sds-devtest-instance destination>", limits_cpus="0.5", limits_memory="256m", instance="dev")`,
with `settings.toml` from `change_manager.settings.example.toml`, filled, as a host file mount (W6)
at `/etc/sds/settings.toml`, then deploy. First put the file on the server beside the instance's:
`orb -m local-dev-ops-vm sudo sh -c 'cat > /opt/sds-dev/devtest/change-manager.settings.toml' < <scratch>/change_manager.settings.toml`. Put its uuid in `clients.toml` as `devtest-change-manager`.
P1 for `devtest-change-manager-credential` to `change-manager-credential` in Change Manager's
container: the same value the instance holds the fingerprint of. A person stands in for the
landlord's place-one-secret ask until B7, and for making the credential until B2 (gap 3). Check:
`verify.py` with Change Manager's entry and its commit gives `passed`, and Change Manager's
container reaches the instance by its container's name:
`vps_exec(instance="dev", command="sudo docker exec <change manager container> python3 -c \"import urllib.request; print(urllib.request.urlopen('http://devtest-instance:8000/health/live', timeout=10).status)\"")`
prints `200`.

**S13b. Onboard the test member.** `sds-onboard`, in the instance's container, with the file in
[the test member's page](dev-test-member.md#its-footprint), as the Warden by name (rule 11). Each
run does the next step and stops, so a second run does no harm (rule 21). The first asks the
landlord for the client's Change Manager, which answers the name S13 listed by hand
(`devtest-change-manager`, the instance's `change_manager_container`), runs the readiness checks,
and proposes the onboarding; the test client approves it in Change Manager; the next run adds
onboarding's entry. The member's app exists already (S9), so the file creates nothing but Change
Manager, and its Deploy readiness is couldn't check: taking the app over is the Warden's decision
(D-174). Nothing reads the features on yet, so Release still deploys it in S15.

```sh
orb -m local-dev-ops-vm sudo docker exec -i devtest-instance sh -c 'cat > /tmp/footprint.toml' < footprint.toml
orb -m local-dev-ops-vm sudo docker exec devtest-instance /app/.venv/bin/sds-onboard \
  --settings /etc/sds/settings.toml --footprint /tmp/footprint.toml --by "<the Warden's name>"
```

- The first run exits 4, its last log line `"the onboarding is proposed: the client approves it in
  Change Manager"`, with `approve_at`, the member's onboarding page in Change Manager. A run before
  the client answers exits 4, `"the client hasn't answered the onboarding proposed last"`, and
  asks and adds nothing.
- The test client opens `approve_at`, signed in at Alobar ID, and approves.
- The next run exits 0, `"onboarding's entry is on the record"`; a run after it,
  `"onboarding's entry is already on the record"`, adding nothing. Exit 2 is refused (the file,
  the settings, the landlord, the record, or the client) and 3 couldn't check, each with its
  `reason`.
- Check: `select kind, name, by_kind, by_name from record.member_entries` on the record gives
  `OnboardingProposed`, `OnboardingAnswered`, and `Onboarded`, `onboarding`, `the Warden`, and
  that name.

**S14. Let the instance act.** Only when the gate says go:
`printf 'clear\n' | orb -m local-dev-ops-vm sudo docker exec -i -u 0 devtest-instance sh -c 'cat > /run/sds/wardens-stop'`.
Check: the next pass's log lines show the reporters ran.

**S15. One Update work through the seven stages.** The npm reporter reads the member onboarded
in S13b from the record, and reports `ms` behind; Intake takes it in; Propose writes the proposal;
the test client approves it in Change Manager, signed in at Alobar ID; Make builds the candidate in
a launch; Verify reads the required check `test`; Release moves `main` and asks the landlord to
deploy `devtest-member-app`; Watch and report reads the running commit and health after its wait. Check at the source:
- the record:
  `vps_exec(instance="dev", command="sudo docker exec <database container> psql -U sds_owner -d sds_record -Atc 'select stage, kind, name, by_kind from record.entries order by work, number'")`
  gives a line for each of the seven stages, Decide's naming the client's approval;
- `gh api repos/AlobarQuest/sds-devtest-member/commits/main --jq .sha` is the merged commit, and its
  lock file holds `ms` `2.1.3`;
- `verify.py` gives `passed` for the member, reporting that commit (its entry holds none).

## The by-hand log

The gate's report holds one row for each step a person stood in for:

| Step | Done by | What it stood in for | What replaces it |
|---|---|---|---|
| S9 | The session | The landlord's create-an-app ask, with H1's host entries | B7 (the landlord gives the entries, R6e) |
| S10, S12 | The session | The landlord's create-the-instance ask, its database and token, H1's host entries, and N1 | B7 |
| S13 | The session | Onboarding's create-Change-Manager ask, and placing its credential | B7, and B2 for making the credential (gap 3) |
| W6 | The Warden | infraops tools that aren't there (gap 7) | infraops' tools |

## Undoing it

In reverse: delete the two Coolify applications, the landlord's service, the database, and the
two projects through infraops; `orb -m local-dev-ops-vm sudo docker network rm sds-devtest-apps sds-devtest-instance sds-landlord`;
`orb -m local-dev-ops-vm sudo iptables -w -D INPUT -s 10.240.0.0/16 -m addrtype --dst-type LOCAL -m conntrack --ctstate NEW -m comment --comment sds-d161 -j REJECT`;
and ask the Warden to delete the App, the machine account, and the secrets.
