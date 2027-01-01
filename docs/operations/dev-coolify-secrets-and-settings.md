# The dev Coolify run: its secrets and settings

The tables for [the dev Coolify run](dev-coolify-run.md). The test client is `devtest`. The
settings tables give every setting of each part, with the value the kit gives it from
`deploy/server/server.example.toml`, whose client is `testclient`: a setting is either in that file or
worked out by the kit, and the dev server's own settings file says where dev differs. A test,
`tests/landlord/server_kit/test_settings_examples.py`, reads what the kit gives each part with that
part's own reader, and checks each settings row below against it, so a name or a value that drifts
fails `make check`.

## Secrets

Every secret is a value only (D-104). A placed secret is a read-only file at a fixed path in its
container, readable only by the process's user, read at each ask, and never in an image, a build
argument, the environment, or a command line (D-168, rule 23). The landlord's own project is
`sds-landlord`; the test client's two projects are `sds-devtest-sds` (SDS's own project for the
client, which the instance's token can change) and `sds-devtest-client` (the client's other
project, which it only reads).

| Secret | Bitwarden project | What it holds | Who reads it | How it's placed |
|---|---|---|---|---|
| `landlord-github-app-key` | `sds-landlord` | The GitHub App's private key, PEM | The landlord, at each GitHub ask | File `/run/sds/github-app-key` in the landlord's container (`SDS_LANDLORD_GITHUB_APP_KEY_FILE`), by the kit |
| `landlord-coolify-token` | `sds-landlord` | A dev Coolify API token with read, `read:sensitive`, write, and deploy | The landlord, at each Coolify ask | File `/run/sds/coolify-token` in the landlord's container (`SDS_LANDLORD_COOLIFY_TOKEN_FILE`), by the kit |
| None: Healthchecks makes it | None: a person copies it from Healthchecks | The landlord's heartbeat's ping address, whole | The landlord, at each heartbeat | File `/run/sds/heartbeat-address` in the landlord's container (`SDS_LANDLORD_HEARTBEAT_FILE`), by the kit when the settings file gives its Bitwarden ID, and otherwise by a person: [how](server-run.md#the-landlords-health-and-heartbeat) |
| None: Healthchecks makes it | None: a person copies it from Healthchecks | The running release's heartbeat's ping address, whole, another than the landlord's | The landlord, at each comparison with the approved release | File `/run/sds/release-heartbeat-address` in the landlord's container, by the kit and the put-back pass when the settings file gives its Bitwarden ID, and otherwise by a person: [how](releases.md#the-alert) |
| None: Healthchecks makes it | None: a person copies it from Healthchecks | The instance's heartbeat's ping address, whole, another than the landlord's | The instance, at each heartbeat | File `/run/sds/heartbeat-address` in the instance's container, by the kit and the put-back pass when the settings file gives its Bitwarden ID, and otherwise by a person, again after each deploy: [how](server-run.md#the-instances-health-and-heartbeat) |
| `devtest-bitwarden-token` | `sds-landlord` | The access token of the test client's machine account, `sds-devtest` | The instance's secret store module, at each login | File `/run/sds/bitwarden-token` in the instance's container, placed by the kit |
| The test client's landlord credential | None: the landlord makes it (D-126) and keeps only its SHA-256 in `SDS_LANDLORD_CREDENTIAL_HASHES` | `sdsl_` and 43 characters | The instance's landlord caller, at each ask | File `/run/sds/landlord-credential` in the instance's container, by the kit and the put-back pass, a new one for each new container: [how](server-run.md#the-instances-landlord-credential) |
| `devtest-record-password` | `sds-devtest-sds` | The password of the record's role, `record_role` | The instance's store, at each new connection; its rotation, which writes a new value into it, has the landlord give the role that value's verifier, and keeps the new value and a copy of the old in two temporary secrets in `sds-devtest-sds` while it runs | Not placed: read from Bitwarden by `record_password_secret` |
| `devtest-record-owner-password` | `sds-devtest-sds` | The password of the record's owner, `record_owner_role`, which applies the migrations | `sds-migrate-record`, once, when the kit runs it | Not placed: given on the command's standard input |
| `devtest-alert-hub-token` | `sds-devtest-sds` | The instance's alert-hub token | The instance's alert sender, at each send | Not placed: read from Bitwarden by `alert_hub_token_secret` |
| `devtest-model-key` | `sds-devtest-client` | The client's model key. The dev run's Update work calls no model, and `model_cost = 0` allows no spend | The model station, at each send | Not placed: read from Bitwarden by `model_secret` |
| `devtest-change-manager-credential` | `sds-devtest-sds`: a secret SDS makes for itself; minted by hand (W3) until B2 makes it | The credential Change Manager presents to its instance | Change Manager's caller, at each call; the instance, at its start and every `credential_check_every`, by `change_manager_credential_secret`, with both values of a rotation that hasn't ended, keeping only fingerprints; house rule 2's rotation, which writes the new value into it and keeps the new value and a copy of the old in two temporary secrets in `sds-devtest-sds` while it runs, their IDs in the work's record and never in settings | In Change Manager's container, file `/run/sds/change-manager-credential`, by the landlord's place-one-secret ask (D-168) into `change_manager_container` at each rotation, and again whenever the instance refuses what Change Manager holds, as after a deploy; the kit places the first. Not placed in the instance's |

The Warden's stop isn't a secret: a file `/run/sds/wardens-stop` in the instance's container, holding
`clear` to let it act, or `stop` (rule 35). A missing file, or any other text, stops it too and is
raised as an alert. The landlord never places it: its name is one the place ask refuses. The server keeps
the switch, and a new container gets it from there ([The Warden's stop](server-run.md#the-wardens-stop)).

## The landlord's names for resources

The landlord's list (at `SDS_LANDLORD_CLIENTS`, written by the kit) names each resource; the member's footprint and the instance use these names, never Coolify's ids (D-126).

| Name | What it stands for | Used by |
|---|---|---|
| `devtest` | The test client: its key in the list and in the hashes file | The landlord, for who is asking |
| `devtest-member` | The repository `AlobarQuest/sds-devtest-member`, and the GitHub App's installation on it | The footprint's Make part, `repository` |
| `devtest-member-app` | The member's Coolify application, by its uuid | The footprint's Release part, `app` |
| `devtest-change-manager` | Change Manager's Coolify application, which the landlord creates | The instance's place-one-secret ask for Change Manager's credential |

## The landlord's settings

Environment variables on the landlord's Coolify service (`src/sds/landlord/settings.py`),
given by the kit. Backups to R2 are off until their two settings
are set; `landlord-backups.md` says how. A member's migrations are off until the three
`SDS_LANDLORD_MIGRATION_*` settings are set; `landlord-migrations.md` says how.

| Setting | Example's value | What it says |
|---|---|---|
| `SDS_LANDLORD_COMMIT` | `"0000000000000000000000000000000000000000"` | The commit its image was built from: the image gives it itself, and the kit never does |
| `SDS_LANDLORD_CLIENTS` | `"/var/lib/sds-landlord/clients.toml"` | Its list of each client's resources and public names, on its state volume, read at each ask: [how to change it](server-run.md#changing-the-landlords-list) |
| `SDS_LANDLORD_CREDENTIAL_HASHES` | `"/var/lib/sds-landlord/hashes.json"` | Each client's credential hash, on its state volume |
| `SDS_LANDLORD_GITHUB_APP_ID` | `"1"` | The GitHub App's id: step W1 gives it |
| `SDS_LANDLORD_GITHUB_APP_KEY_FILE` | `"/run/sds/github-app-key"` | Where the App's key is placed |
| `SDS_LANDLORD_COOLIFY_HOST` | `"coolify.example.test"` | Dev Coolify's host, reached over https with no port: step S1 checks it |
| `SDS_LANDLORD_COOLIFY_TOKEN_FILE` | `"/run/sds/coolify-token"` | Where Coolify's token is placed |
| `SDS_LANDLORD_DOCKER_SOCKET` | `"/var/run/docker.sock"` | Docker's socket, mounted into its container |
| `SDS_LANDLORD_STATE` | `"/var/lib/sds-landlord/launches"` | Its record of each launch, on its state volume |
| `SDS_LANDLORD_LAUNCH_RANGE` | `"10.240.0.0/17"` | The launches' part of the reserved client range (D-161): each launch's network is cut from it, and the firewall refuses it every address that isn't public (D-164) |
| `SDS_LANDLORD_SERVER_ADDRESS` | `"192.0.2.10"` | The server's own IPv4 address: step S1 gives it |
| `SDS_LANDLORD_PROBE_PORT` | `"22"` | A port a process on the server itself listens on, never a port Docker publishes: step S1 checks it |
| `SDS_LANDLORD_PUBLISHED_PORT` | `"443"` | A port Docker publishes on the server, such as the proxy's, which the firewall's probe tries too |
| `SDS_LANDLORD_PRIVATE_ADDRESS` | `"169.254.169.254"` | An address off the server that a launch is refused, which the probe tries too: step S1 finds one |
| `SDS_LANDLORD_PRIVATE_PORT` | `"80"` | A port that answers at that address |
| `SDS_LANDLORD_LAUNCH_DNS` | `'["1.1.1.1", "1.0.0.1"]'` | The public DNS servers a launch asks, since it can't reach a private one |
| `SDS_LANDLORD_SERVED_HERE` | `'["id.example.test"]'` | The public names this server's proxy serves that SDS's own containers call, such as the login service's: a new Change Manager reaches each through the proxy |
| `SDS_LANDLORD_PROBE_IMAGE` | `"docker.io/library/python@<digest>"` | The probe's image, the Python base the SDS images pin (rule 33). The kit reads it from `images/base/Dockerfile`, which gives the digest |
| `SDS_LANDLORD_LAUNCH_IMAGES` | `'["<launch image>"]'` | The only images a launch may start from, each pinned (rule 33). The kit reads the one there is from `src/sds/modules/toolchain/launch_image.py`, which gives the digest |
| `SDS_LANDLORD_PROXY` | `"coolify-proxy"` | The shared proxy's container, which the landlord holds at one fixed address on each client's networks, where those names resolve to, and takes off each client's landlord network; the default when unset |
| `SDS_LANDLORD_LOGS_LINES` | `"1000"` | The most lines of a container's logs it reads at once; the default when unset |
| `SDS_LANDLORD_LOGS_BYTES` | `"262144"` | The most bytes of logs it sends in one reply; the default when unset |
| `SDS_LANDLORD_READ_MIB` | `"2048"` | The most MiB a launch's copy may hold when its changed files are read out, ignored files among them; the default when unset |
| `SDS_LANDLORD_READ_ENTRIES` | `"250000"` | The most files and folders that copy may hold; the default when unset |
| `SDS_LANDLORD_READ_SECONDS` | `"120"` | The time limit on one read-out, in seconds; the default when unset |
| `SDS_LANDLORD_BACKUP_BYTES` | `"268435456"` | The most bytes one database's dump may be; the default when unset |
| `SDS_LANDLORD_BACKUP_SECONDS` | `"900"` | The time limit on one dump, in seconds; the default when unset |
| `SDS_LANDLORD_BACKUP_RETENTION_DAYS` | `"14"` | How many days a backup is kept in R2; the default when unset |
| `SDS_LANDLORD_CHECK_SECONDS` | `"60"` | How often Docker and Coolify are each asked whether they reply, in seconds, from 10 to 120; the default when unset |
| `SDS_LANDLORD_STALE_SECONDS` | `"300"` | The age past which their last answer couldn't check, in seconds, from 300 to 900; the default when unset |
| `SDS_LANDLORD_REAPER_SECONDS` | `"300"` | The time within which the reaper must have finished a pass, in seconds, from 60 to 900; the default when unset |
| `SDS_LANDLORD_DISK_FREE_MIB` | `"5120"` | The free disk Docker's storage must have, in MiB, from 1024 to 1048576; the default when unset |
| `SDS_LANDLORD_HEARTBEAT_SECONDS` | `"60"` | How often the landlord sends a heartbeat, in seconds, from 30 to 300; the default when unset |
| `SDS_LANDLORD_HEARTBEAT_FILE` | `"/run/sds/heartbeat-address"` | Where a person places the heartbeat's address: [how](server-run.md#the-landlords-health-and-heartbeat). With no file there, none is sent |
| `SDS_LANDLORD_RELEASES_ADDRESS` | unset | Where [the list of approved releases](releases.md) is read: a file on a branch of a public GitHub repository, `https://raw.githubusercontent.com/<owner>/<repository>/<branch>/<file>`. This repository's `deploy/releases.toml` on `main` when it's unset |
| `SDS_LANDLORD_RELEASE_LIMIT_SECONDS` | unset | Seconds a part may run another release than the approved one until that raises an alert, from 3600 to 604800; 86400, 24 hours, when it's unset |
| `SDS_LANDLORD_RELEASE_HEARTBEAT_FILE` | unset | Where the running release's heartbeat's address is placed; `/run/sds/release-heartbeat-address` when it's unset, which is where the kit places it, so the kit refuses a settings file that gives this |
| `SDS_LANDLORD_CREDENTIAL_AGE_DAYS` | unset | The age in days, from 1 to 90, from which [a client's landlord credential](exposed-secret.md#a-secret-thats-only-old) raises an alert; 90 when it's unset |
| `SDS_LANDLORD_MIGRATION_CPU_MILLICORES` | unset | The CPU limit on one migration's build and on its run, in millicores, at most 64000; set all three migration settings or none, with no default. Unset, a migrate ask is couldn't check |
| `SDS_LANDLORD_MIGRATION_MEMORY_MIB` | unset | The memory limit on one migration's build and on its run, in MiB, at most 262144; set with the other two |
| `SDS_LANDLORD_MIGRATION_SECONDS` | unset | The time limit on one migration's build and on its run, each, in seconds, at most 1800; set with the other two |

## The instance's settings

`/etc/sds/settings.toml` in the instance's container, placed by the kit.
Rows marked "both" are Change Manager's too, with the same value.

| Setting | Example's value | What it says |
|---|---|---|
| `proposal_size_limit` | `200` | The most items a proposal's list can name |
| `propose_draft_tries` | `3` | The most times a model is asked for a draft in one round at Propose, from 1 to 3 |
| `watch_and_report_wait` | `60` | Seconds before Watch and report reads the running commit again |
| `running_commit_read_pause` | `30` | Seconds each try of a running-commit read waits, at Release and Watch and report, from 0 to 600; 3 of them must be below `release_time_limit` and `watch_and_report_time_limit` |
| `slower_read_every` | unset | Seconds between two running-commit reads for work waiting at Watch and report past its time limit, from 60 to 86400; 900 when it's unset |
| `member_checks_read_pause` | `30` | Seconds each try of a read of the member's checks waits, at Verify and for a rollback, from 0 to 900; 3 of them must be below `verify_time_limit` and `watch_and_report_time_limit` |
| `deploy_try_pause` | `30` | Seconds each try of a deploy ask after the first waits, at Release and for a rollback, from 0 to 600; 2 of them must be below `watch_and_report_time_limit`, and with 3 of `running_commit_read_pause` below `release_time_limit` |
| `raise_held_again_after` | `86400` | Seconds before a held change is raised again |
| `heartbeat_every` | unset | Seconds between two of the instance's heartbeats, from 30 to 300; 60 when it's unset |
| `pass_time_limit` | unset | Seconds a pass of the runner may take, after the wait of `pass_every`, until the instance isn't ready and its heartbeat says failure, from 60 to 3600; 900 when it's unset |
| `lane_time_limit` | unset | Seconds one run of a lane may take until the heartbeat says failure, from 60 to 21600; 1800 when it's unset |
| `alert_path_time_limit` | unset | Seconds the path to alert-hub may go with nothing taken before a pass checks it again, and may go unknown until no heartbeat is sent, from 60 to 3600; 900 when it's unset |
| `alert_again_after` | unset | Seconds before the alert for a condition that's still open is sent again, from 60 to 86400; 21600, 6 hours, when it's unset |
| `credential_check_every` | unset | Seconds between two checks that the instance takes the credential Change Manager holds, from 60 to 3600; 300 when it's unset |
| `credential_check_time_limit` | unset | Seconds that check may go without passing until it's raised, from 60 to 3600; 900 when it's unset |
| `login_service` | `"https://id.example.test"` | Both. Alobar ID's issuer: step W5 gives it |
| `login_service_published_keys` | `"https://id.example.test/.well-known/jwks.json"` | Both. Alobar ID's published keys: step W5 gives them |
| `change_manager` | `"sds-testclient-change-manager"` | Both. Change Manager's audience at Alobar ID |
| `login` | `"testclient-person"` | The test client's one login: step W5 gives its subject |
| `wardens_view` | `"sds-wardens-view"` | Both. The Warden's view's audience at Alobar ID |
| `wardens_login` | `"warden"` | The Warden's login: step W5 gives its subject |
| `bitwarden_organization` | `"00000000-0000-4000-8000-000000000001"` | The Warden's organization: step W2 gives it |
| `bitwarden_sds_project` | `"00000000-0000-4000-8000-000000000002"` | `sds-devtest-sds`: step W2 gives it |
| `bitwarden_client_project` | `"00000000-0000-4000-8000-000000000003"` | `sds-devtest-client`: step W2 gives it |
| `bitwarden_api_server` | `"https://api.bitwarden.com"` | Bitwarden's API server, for the Warden's organization's region |
| `bitwarden_identity_server` | `"https://identity.bitwarden.com"` | Bitwarden's identity server, the same region |
| `bitwarden_time_limit` | `30` | Seconds one call to Bitwarden may take, the default |
| `make_launch_cpu_millicores` | `500` | CPU for each launch |
| `make_launch_memory_mib` | `1024` | Memory for each launch |
| `make_launch_time_limit` | `1800` | Seconds a launch may last |
| `make_install_time_limit` | `600` | Seconds the install may run, below the launch's limit |
| `make_step_ask_pause` | `30` | Seconds each ask after the first of an install or a round's write still running waits, from 0 to 300; 6 of them must be below `make_time_limit`, and with `make_install_time_limit` below `make_launch_time_limit` |
| `rotation_switch_pause` | unset | Seconds each try of a rotation's switch after the first waits, from 10 to 600; 300 when it's unset. It's shortened when two of them wouldn't be below `release_time_limit` |
| `intake_time_limit` | `3600` | Intake's time limit |
| `propose_time_limit` | `3600` | Propose's time limit |
| `decide_time_limit` | `86400` | Decide's time limit, when the proposal version expires |
| `make_time_limit` | `3600` | Make's time limit |
| `verify_time_limit` | `3600` | Verify's time limit |
| `release_time_limit` | `3600` | Release's time limit |
| `watch_and_report_time_limit` | `3600` | Watch and report's time limit, above its wait |
| `decide_reminder_after` | `43200` | Seconds before the client is reminded, below Decide's limit |
| `instance_name` | `"testclient-instance"` | The instance the record names as having acted |
| `pass_every` | `30` | Seconds between the runner's passes |
| `model_attempts` | `1` | Failed rounds and model calls one piece of work may have |
| `model_cost` | `0` | US cents a model may spend: none, since Update calls no model |
| `model_way` | `["client_key"]` | The client's own key at Anthropic's API |
| `model_name` | `"claude-sonnet-5-5"` | The model's name, D-170's first value |
| `model_input_price` | `300` | US cents for a million input tokens |
| `model_output_price` | `1500` | US cents for a million output tokens |
| `model_token_limit` | `0` | Tokens on the Warden's subscription: none, since it isn't the way picked |
| `model_secret` | `"00000000-0000-4000-8000-000000000004"` | `devtest-model-key`'s ID: step W3 gives it |
| `read_timeout` | `10` | Seconds one request to an app, npm, or alert-hub may take in all |
| `npm_read_every` | unset | Seconds between two reads of a member's npm dependencies, from 60 to 86400; 21600, 6 hours, when it's unset |
| `restarts_off_for` | `[]` | Members house rule 4 is turned off for: none. [The Warden's switch](directives-and-limits.md#how-the-warden-switches-house-rule-4-or-5) in a member's record can turn it off too, and never turns on what this turns off. A down app of theirs still raises an alert, each time it goes down, and the alert is resolved when the app is back. The instance refuses to start when this setting, or any of the three below that name members, names one the record holds nothing about |
| `restart_lane_every` | `300` | Seconds between two runs of house rule 4's lane |
| `restart_attempts` | `3` | Restarts house rule 4 may start for one app within the window |
| `restart_window` | `3600` | Seconds the restarts are counted over |
| `backups_off_for` | `[]` | Members house rule 5 is turned off for: none. The Warden's switch in a member's record works beside it, as for house rule 4 |
| `backup_at` | `120` | Minutes after midnight, UTC, when each member's backup and the record's own start |
| `backup_grace` | `7200` | Seconds past a day a last good backup, a member's or the record's, may be old before it's raised |
| `rotation_age` | `7776000` | Seconds after a secret SDS makes for itself last changed that house rule 2 rotates it: 90 days, the most |
| `rotation_lane_every` | `3600` | Seconds between two runs of house rule 2's lane, which also reads the age of `alert_hub_token` and each of the client's own secrets |
| `exposure_raised_again_every` | `86400` | Seconds between two raisings of an exposed credential SDS can't rotate: daily, the most |
| `exposure_raised_again_every_for` | `{}` | Members with their own interval in place of the one above: none |
| `exposure_tells_the_warden` | `true` | Whether the Warden is told of the client's own exposed credential as well as the client. They're always told of [one only they can rotate](exposed-secret.md) |
| `exposure_warden_not_told_for` | `[]` | Members whose exposed credentials go to the client alone: none |
| `client_name` | `"testclient"` | The client, as its secret store knows it |
| `record_host` | `"placeholderdatabaseuuid1"` | The record's container on the instance network, by the name Coolify gives it |
| `record_port` | `5432` | Its port |
| `record_database` | `"sds_record"` | Its database |
| `record_role` | `"sds_running"` | The role the running part connects as |
| `record_owner_role` | `"sds_owner"` | The role that owns the record's database; only `sds-migrate-record` connects as it |
| `record_password_secret` | `"00000000-0000-4000-8000-000000000005"` | `devtest-record-password`'s ID: step W3 gives it |
| `record_connect_time_limit` | `10` | Seconds connecting to the record may take, the default |
| `record_statement_time_limit` | `30` | Seconds one statement on the record may take, the default |
| `alert_hub_host` | `"alert-hub.example.test"` | alert-hub's host: step W3 gives it |
| `alert_hub_token_secret` | `"00000000-0000-4000-8000-000000000006"` | `devtest-alert-hub-token`'s ID: step W3 gives it |
| `change_manager_credential_secret` | `"00000000-0000-4000-8000-000000000007"` | `devtest-change-manager-credential`'s ID: step W3 gives it |
| `landlord_host` | `"landlord-placeholderserviceuuid01"` | The landlord's container, by its name on the client's own landlord network, `sds-<client>-landlord`, which it shares with that client's instance alone; called over HTTP at port 8080: Coolify gives it |
| `change_manager_container` | `"testclient-change-manager"` | The landlord's name for Change Manager's container, as its list gives it; house rule 2's rotation places the new credential there |
| `change_manager_host` | `"change-manager.example.test"` | Change Manager's host, whose `/health/live` the rotation reads at Release and at Watch and report, and whose `/health/credential` it asks at Release, after the new value is placed; the instance asks that one every `credential_check_every` too |

## Change Manager's settings

`/etc/sds/settings.toml` in Change Manager's container, placed by the kit. The four rows marked
"both" above are its too.

| Setting | Example's value | What it says |
|---|---|---|
| `change_manager_address` | `"https://change-manager.example.test/signed-in"` | Its sign-in callback, where Alobar ID sends the person back; its path is none of Change Manager's own |
| `login_service_authorization` | `"https://id.example.test/authorize"` | Where Alobar ID signs a person in: step W5 gives it |
| `login_service_token` | `"https://id.example.test/api/oidc/token"` | Where Alobar ID exchanges the one-use code: step W5 gives it |
| `login_service_end_session` | `"https://id.example.test/end-session/"` | Optional, and unset in the example. Where Alobar ID ends its own session: signing out of Change Manager sends the browser there. Without it, signing out ends Change Manager's session alone, and the page says so. [The login service's sign-out](server-run.md#the-login-services-sign-out) says what to set at the login service |
| `instance_address` | `"testclient-instance"` | The instance's container, by its name on `sds-<client>-instance`; called over HTTP at port 8000: the kit fixes it |
