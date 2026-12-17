Outcome: done

# R6e: client networks reach `*.dev.alobar.net` through the proxy (gap 8), continued from W-615

## What I built

- Carried over W-615's work. Its branch had no commits, so there was nothing to merge, and I
  committed its one untracked test file as it was. Then I finished the piece.
- `src/sds/landlord/client_names.py`: `host_entries` reads the proxy's (`coolify-proxy`) address on
  the client's network from Docker, at each create, and returns one `HostEntry` per client name. An
  address Docker doesn't give raises `VendorFailed`, which gives couldn't check (503).
- `docker.py` `address_on(name, network)`: `GET /containers/{name}/json`. It reads that network's
  `IPAddress` and checks that it's an IPv4 address. Anything else is `None`.
- `create_asks.py`: an app and a Change Manager get the entries, read before the journal records
  anything, so a failed read creates nothing. A database gets none.
- `coolify.py`: the entries go in `custom_docker_run_options` as `--add-host <name>:<address>`.
- Setting `SDS_LANDLORD_CLIENT_NAMES`: the hosts, separated by commas. It's required, and a value
  that isn't a list of hosts refuses the start.
- Runbook `dev-coolify-run.md`: gap 8 is closed. A new step, H1, gives the by-hand entries: how to
  read the proxy's address, the options text, a UI fallback, and a check that reaches
  `https://landlord.dev.alobar.net/health` from a client network while S3's refusal check still
  holds. S9, S12, and S13 now pass `custom_docker_run_options`, and S13's check now reads the
  instance from Change Manager. The by-hand log says which steps carry the entries.

## Checks

- Coolify API evidence (coollabsio/coolify v4.x): `openapi.yaml` accepts the string
  `custom_docker_run_options` on `POST /applications/private-github-app` and on
  `/applications/dockerimage`. No create endpoint has a field for host entries. In
  `constants.php`, `DOCKER_RUN_OPTION_MAPPING` maps `'--add-host' => 'extra_hosts'`, and that
  option may be repeated.
- `pytest tests/landlord`: 629 passed. The new tests show:
  - one entry per name at the proxy's address on that client's network, for an app and for a Change
    Manager;
  - a database gets no entries;
  - an unreadable address gives 503, with nothing created and nothing in the journal;
  - Docker's address read, and the Coolify request body;
  - the setting being missing or malformed.
- `pytest tests/end_to_end` against my local test database: 2 passed.
- `make check` (local, `SDS_TEST_DATABASE=…/sds_test_hq_w_618`): every check passed except tests.
  Tests: 17,923 of 19,133 passed. The failures are the local Postgres refusing password logins for
  the roles the record tests make (`fe_sendauth: no password supplied`), the same failure earlier
  reports give. CI's database is the authority. See the PR's checks.
- CI's first `make check` failed one test, `test_rule_18_two_clients_asking_one_free_name_at_once_create_it_once`.
  When client-b's ask ran first, its network had no proxy address in the test fixture, so it got
  503 where the test expects the name-taken refusal. The code was right. I fixed the fixture so
  client-b's networks have addresses too, and pushed the fix. CI's `make check` on that commit (`ac15d80`) passed.
- `code-standards risk`: `normal`.

## Concerns

- The landlord reads the proxy's address once, at the create. If the proxy restarts and S3
  reconnects it at a new address, existing containers keep stale entries. The runbook says to
  re-read the address and redeploy, but nothing in code checks for it. Possible fixes are pinning
  the proxy's address in `networks.sh` (`--ip`) or a check in Watch and report. HQ's call.
- The client names are one setting for the whole landlord, not one per client. Every client's
  containers get every name. That's fine for one dev client. With several clients, a per-client list
  (in `clients.toml`) may be wanted.
- I changed files outside the handoff's list, each only to carry the new required setting:
  - `deploy/dev/landlord.environment.example.toml`
  - `docs/operations/dev-coolify-secrets-and-settings.md` (one table row, which the dev-kit test
    requires)
  - `tests/end_to_end/conftest.py` (one environment line)
  - `tests/fakes/docker/conftest.py` (`address_on`)
- The Coolify endpoints and `--add-host` come from Coolify's source. I haven't run them against the
  dev Coolify. The first S9 or S13 with H1 will.

## My calls

- The names are an explicit list, not a domain suffix: `/etc/hosts` can't hold a wildcard.
- `PROXY = "coolify-proxy"` is a constant, not a setting: it's Coolify's fixed container name.
- `HostEntry` lives in `vendors.py` beside `NewResource`, which avoids an import cycle. I moved
  W-615's test import to match.
- The entries are an extra argument to `create_app` and `create_image_app`, as W-615's test
  expected. I didn't add them to `NewResource`, since a database takes none.
- No change to launches: a launch's network is closed after install.
- The `creating` fixture now gives the proxy an address by default. The failure test clears it.

## Rules followed

- 5: no flow change. This is landlord hosting only.
- 6: not applicable. No stage record is touched.
- 21: a create asked again answers from the journal, and the address is read again on a new create.
- 25: the read touches only the proxy on the asking client's own network, and nothing is deleted.
- 30: the address comes from Docker and is checked as IPv4, never from the ask. Coolify's reply is
  checked as before.
- 9, 10, 27, 36: not applicable. No Verify or Release change.
- 11, 28: not applicable. No record entries.
- 18: only the landlord reads Docker and creates, for the asking client's networks.
- 19: unchanged. The entries name hosts through the proxy, and Change Manager or an app reaching the
  instance goes through its own paths, as before.
- 23: no secret is involved. The entries are names and private addresses.
- 26: the containers gain name resolution only, and D-161's firewall rule stays whole.
- 14: a setting that every landlord has, not per-instance code.
- 15: the runbook's H1 is exact commands, with nothing typed from memory.
- 33: no new image. The check uses the pinned probe image.
- 35: not affected.
- Build quality 2: an unreadable address is couldn't check, never a guessed address.

## Standards followed

- Code Brain 5: logs and reasons hold no secret. The reason names only the missing address.
- Code Brain 4: no new swallow. `_ipv4`'s `ValueError` returns `None`, with its justification.
- Code Brain 3: unchanged JSON logging.
- Infra Brain 2, 591-593: no secrets or tokens committed. The scanner passed.
- Infra Brain 3: no `:latest` tag. Images stay pinned by digest.
- Infra Brain 211: the PR targets `main`.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: Ruff and Pyright pass, and the tests
  prove behaviour.
- Secrets quickstart: no secret handled.
