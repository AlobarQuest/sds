# The dev Coolify run

How to stand up the landlord, one instance, and its Change Manager on the dev Coolify for the test
client `devtest` and its test member, and pass one Update work through all seven stages, approved
in Change Manager (R6). Each step gives its exact command, why it's there, and a check of its result
at the source. The secrets and settings are in
[the tables](dev-coolify-secrets-and-settings.md), and the member in [its spec](dev-test-member.md).

The server kit creates everything of SDS's, the same way as on any server: its page is
[Putting SDS on a server](server-run.md), and step K here runs it. This page holds what is the dev
run's alone: the dev server's facts, the test member, and the piece of work. `deploy/dev/` holds only
`verify.py`, the run's read-only check of what has a public address. The gate's report keeps the
by-hand log at the end, as HQ's call of 2026-12-16 asks.

## Before you start

**What isn't built yet.** Nothing makes Change Manager's credential, so the Warden mints it by hand
(W3), and the kit places it. A step blocked by anything else says so.

**Names on a client's networks.** `*.<dev domain>` resolves to the server's own address, which D-161's
rule refuses from the client range. So a client's container resolves each public name it calls to the
proxy's address on its own network, by a host entry. The kit gives the instance its entries, the
landlord gives each app it creates its client's apps' names, and H1 gives the test member's app, which
a person makes, the same. An app never gets its Change Manager's name (rule 19, D-155).

**The two private hosts.** The instance and the landlord have no public address: no domain, no
route on the proxy, and no DNS name. Each is called over plain HTTP by its container's name, on a
network the kit makes, and still checks its caller's credential at every request
(`src/sds/identity_and_secrets/private_hosts.py`):
- Change Manager calls the instance, `devtest-instance`, on `sds-devtest-instance`, port 8000.
- The instance calls the landlord, `landlord-<landlord uuid>`, on `sds-devtest-landlord`, port 8080.
  Only the landlord and this client's instance are on that network, and it has no way out. Another
  client would have a landlord network of its own.

**Where commands run.** A read on the dev server is `vps_exec(instance="dev", command="...")`. A
command fed a secret or a script on its standard input runs on the Mac mini, where the dev server is
the OrbStack machine `local-dev-ops-vm`: `orb -m local-dev-ops-vm sudo ...`, since `vps_exec` takes no input. Coolify
changes only through the infraops tool server, with `instance="dev"` (a workshop tool; SDS never
calls it).

**Host entries by hand (H1).** A session gives the test member's app, which a person makes in S9, an
entry for each of its client's `apps` names, `member.<dev domain>` alone, at the proxy's address on
`sds-devtest-apps`. Never Change Manager's name (rule 19).
- Read the address:
  `vps_exec(instance="dev", command="sudo docker inspect coolify-proxy --format '{{range $n, $e := .NetworkSettings.Networks}}{{$n}} {{$e.IPAddress}} {{end}}'")`
  gives each network with its address, the last one in the network's subnet. No address for the network
  means the landlord hasn't put the proxy back yet: it does within a minute.
- On the create, set `custom_docker_run_options` to `--add-host member.<dev domain>:<address>`. When
  infraops' create tool doesn't take it (S0), the Warden enters the same text in the application's
  "Custom Docker Options" in Coolify's UI before its first deploy (W6), and the by-hand log says so.
- Check, once S9 has run: the member's app holds that entry alone:
  `vps_exec(instance="dev", command="sudo docker inspect <member app container> --format '{{.HostConfig.ExtraHosts}}'")`.
- The address is fixed, so a restart of the proxy needs nothing here.

## The session's part, before the Warden

**S0. List infraops' Coolify tools.** Ask the infraops tool server for its tools, and note whether
`coolify_create_application_public` is there and takes `destination_uuid` and
`custom_docker_run_options`. Why: S9 makes the member's app with it, and the Warden stands in through
Coolify's UI for what it lacks (W6). Check: the list is in the gate's report.

**S1. Read the dev server's facts.**
- The server's own IPv4 address: `vps_exec(instance="dev", command="ip -4 -o addr show scope global")`.
  It's `SDS_LANDLORD_SERVER_ADDRESS`.
- The three targets of the landlord's firewall probe. The first is a port of the server's own: `vps_exec(instance="dev", command="sudo ss -H -ltnp '( sport = :22 )'")` shows a
  listener whose process is `sshd`; if 22 has no host process, pick another port that has one. The
  second is a port Docker publishes, the proxy's 443. The third is a private address off the server,
  and a port that answers there. Why all three: a published port takes another path through the
  firewall than the server's own, and a private address has a rule of its own. Each must answer from
  Docker's own network, or the probe couldn't check and the landlord refuses every launch
  ([how to try one](server-run.md#the-firewall)).
- Whether the login service's name, or alert-hub's, resolves to this server from a container. One that
  does goes in the settings file's `served_here`.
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
  Change Manager's host and the member's app's are each under it, and nothing else has
  one. On the dev server it's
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
- The images pull: `vps_exec(instance="dev", command="sudo docker pull ghcr.io/alobarquest/sds-instance@sha256:<digest>")`,
  where the job summary of the `Images` workflow's run for `main`'s head gives the digest.
  A refusal means W4 is needed.
- Whether an earlier by-hand run still stands: `sudo docker network ls` lists `sds-landlord`, the
  network every client's instance once shared, or a `sds-devtest-*` network the kit didn't make. The
  kit then answers that the reserved range is taken, and changes nothing. Undo that run first (the end
  of this page): it deletes the test client's record, so the Warden says when.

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
  `sds-landlord` as `devtest-bitwarden-token`. Make the
  kit's machine account, with read on `sds-landlord` and `sds-devtest-sds`, and place its access token
  on the dev server as the settings file's `kit_token_file` says ([the kit's page](server-run.md)).
- **W3. The secrets.** Mint, each a value only:
  - in `sds-landlord`, `landlord-coolify-token`: a dev Coolify API token with read, `read:sensitive`,
    write, and deploy;
  - in `sds-devtest-sds`, `devtest-record-password` and `devtest-record-owner-password`: each 40
    random letters and digits, nothing else, as the kit asks;
    `devtest-alert-hub-token`: an alert-hub token for `devtest`, with alert-hub's host; and
    `devtest-change-manager-credential`: 43 random URL-safe characters, Change Manager's credential
    (B2 will make it);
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
- **W6. In dev Coolify's UI:** when step K stops at `place in Coolify`, add the destinations
  `sds-devtest-apps` and `sds-devtest-instance` on the server. Coolify's form fills a destination's
  network with a generated name, and makes that network outside the reserved range: set the network to
  the destination's own name. Check:
  `vps_exec(instance="dev", command="sudo docker exec coolify-db psql -U coolify -d coolify -Atc 'select name, network from standalone_dockers'")`
  gives each destination's network as its name. Also what S0 found infraops can't do.

## The session's part, after the Warden

**S6. The settings file.** `bws project list --color no`, then for each of the three projects
`bws secret list <project id> --output json --color no | jq '[.[] | {id, key}]'`. Why: `secret list`
returns values, so the filter keeps them out of the transcript. Copy
`deploy/server/server.example.toml` to a folder outside every repository, and fill it in for the dev
server: the client `devtest`, S1's facts, W1's ids, W5's addresses, each secret's ID, and each image by
its digest. The dev server has room to spare, so its `[share]` is 4000 millicores and 8192 MiB, and
Make's launches get 1000 millicores and 1024 MiB. Put the file on the server, where only root can
change it.

**K. The kit.** On the dev server, as root, from this repository's root at the commit to run, as
[its page](server-run.md) says: `.venv/bin/python deploy/server/kit.py <settings file>`. The first run
stops at `place in Coolify` for W6; the next goes on from there. Why: it makes the firewall's boot
service, the networks, the landlord, the record, the instance, and Change Manager, and a second run
changes nothing. Check:
- its last line is `"answer": "passed"`, and running it again gives `"changed": []`;
- `--check` gives `passed`;
- `.venv/bin/python deploy/dev/verify.py --firewall`, on the server as root, gives `passed`;
- the firewall refuses a client network, as the landlord's probe does. `<probe image>`, here and
  below, is the image on the `AS python` line of `images/base/Dockerfile`, tag and digest. Run it for
  port 22 and for 443:
  `vps_exec(instance="dev", command="sudo docker run --rm --network sds-devtest-apps <probe image> python3 -c \"import socket,sys; s=socket.socket(); s.settimeout(5); sys.exit(0 if s.connect_ex(('<server address>', 22)) else 1)\"; echo exit $?")`
  gives `exit 0` (refused). `exit 1` means the server answered: stop, the rule isn't working.
  [Testing from a client's network](server-run.md#the-firewall) gives the other addresses to try;
- the landlord has a way out, by its service's own network:
  `vps_exec(instance="dev", command="sudo docker exec <landlord container> /app/.venv/bin/python -c \"import urllib.request as u; print(u.urlopen('https://api.github.com/zen', timeout=10).status)\"")`
  prints `200`;
- nothing on the apps network reaches the instance (rule 19). Run this twice, the first time with
  `--network sds-devtest-instance`, which must give `exit 0`, since otherwise the second shows nothing:
  `vps_exec(instance="dev", command="sudo docker run --rm --network sds-devtest-apps <probe image> python3 -c \"import socket; socket.create_connection(('<its address on sds-devtest-instance>', 8000), 5)\"; echo exit $?")`
  as written gives `exit 1`. `exit 0` means the apps network reached it: stop;
- `verify.py` with Change Manager's entry and its commit gives `passed`.

Run the kit again after each deploy of the instance, Change Manager, or the landlord. The instance
places Change Manager's credential again by itself, but a new Change Manager needs the kit's run for
its settings file.

**S9. The member's app.** A person makes it, since it isn't onboarding's to create here.
`coolify_create_application_public(project="sds-devtest", git_repository="https://github.com/AlobarQuest/sds-devtest-member", git_branch="main", build_pack="dockerfile", ports_exposes="3000", domains="https://member.<dev domain>", destination_uuid="<sds-devtest-apps destination>", limits_cpus="0.5", limits_memory="256m", custom_docker_run_options="<H1's entries for sds-devtest-apps>", instance="dev")`,
then `coolify_deploy(uuid="<app uuid>", instance="dev")`. Why: Release deploys it through the
landlord, by the name `devtest-member-app`. Check: `verify.py` with the member's entry gives
`passed`, and the commit it reports is
`git ls-remote https://github.com/AlobarQuest/sds-devtest-member main`'s. The services file's member
entry holds no commit, since Release changes it.
Before the first deploy, set the app's "Source commit availability" (the Advanced tab in Coolify
4.7.11) to "Available during build" (W6): the member's Dockerfile takes `SOURCE_COMMIT` as a build
argument, and Coolify gives it only at runtime by default. A 503 from `/running-commit` means the
build got no `SOURCE_COMMIT`: set it and deploy again. Put the app's uuid in the
settings file's `[client.apps]` as `devtest-member-app`, and run the kit again (K): it writes the
landlord's list.

**S13b. Onboard the test member.** `sds-onboard`, in the instance's container, with the file in [the
test member's page](dev-test-member.md#its-footprint), as the Warden by name (rule 11). Each run
does the next step and stops, so a second run does no harm (rule 21). The first asks the landlord
for the client's Change Manager, which answers the one the kit's ask created
(`devtest-change-manager`, the instance's `change_manager_container`), runs the readiness checks,
and proposes the onboarding; the test client approves it in Change Manager; the next run adds
onboarding's entry. The first run also pushes one branch to the member's repository, waits up to 30
minutes for its checks, and deletes it, logging its name before each. It pushes nothing while the
Warden's stop holds, and Update is then couldn't check, so do S14 first when Update is to be on. The
checks run once for a proposal: until the member is onboarded, they run again only when the file
changes what it says of the footprint, what onboarding creates, or the checks' secrets. A comment
doesn't count. Once it's onboarded, [each run checks again](onboarding.md#correcting-an-onboarding). The member's app exists already
(S9), so the file creates nothing but Change Manager, and its Deploy readiness is couldn't check:
taking the app over is the Warden's decision (D-174). Nothing reads the features on yet, so Release
still deploys it in S15.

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
  `"nothing changed: the onboarding the client approved stays in force"`, adding nothing. Exit 2 is refused (the file,
  the settings, the landlord, the record, or the client) and 3 couldn't check, each with its
  `reason`.
- Check: `select kind, name, by_kind, by_name from record.member_entries` on the record gives
  `OnboardingProposed`, `OnboardingAnswered`, and `Onboarded`, `onboarding`, `the Warden`, and
  that name.

**S14. Let the instance act.** Only when the gate says go:
on the server, as root, from the repository's root, `.venv/bin/python deploy/server/wardens_stop.py clear devtest`
([what it does](server-run.md#the-wardens-stop)).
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
| S9 | The session | The landlord's create-an-app ask, with H1's host entries | Onboarding a member with no app |
| W3 | The Warden | Making Change Manager's credential | B2 |
| W6 | The Warden | The two destinations, and what S0 found infraops can't do | Nothing: Coolify's API can't add a destination on a network that's there |

## Undoing it

Delete the member's app, then follow [the kit's page](server-run.md#undoing-a-run), and ask the Warden
to delete the App, the machine accounts, and the secrets.

A run made by hand, before the kit, left other names: the project `sds-landlord-dev`, the network
`sds-landlord`, and `/opt/sds-dev`. Look at what each holds first. Then delete the two Coolify
applications, the landlord's service, the database, and the two projects through infraops, the
destinations in Coolify's UI, `sds-devtest-apps`, `sds-devtest-instance`, and `sds-landlord` with
`docker network rm` once `coolify-proxy` is off them, and that folder.
