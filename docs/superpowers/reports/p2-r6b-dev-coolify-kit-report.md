Outcome: done

# R6b: the kit for running SDS on the dev Coolify (W-601)

## What I built
- `docs/operations/dev-coolify-run.md`: the runbook. Steps S0 to S15 are the session's, W1 to W6 the Warden's (only the GitHub App, Bitwarden, the login service, and Coolify UI work that infraops can't do). Each step gives its command, its reason, and a check at the source. It also has P1 (placing a secret by hand, through pipes only), a by-hand log, and an undo section.
- `docs/operations/dev-coolify-secrets-and-settings.md`: the secrets table (name, project, what it holds, who reads it, how it's placed) and every setting of the landlord (14), the instance (47) and Change Manager (7), plus the landlord's names for resources.
- `docs/operations/dev-test-member.md`: the test member (`ms` 2.0.0 behind 2.1.3, `/running-commit`, `/health`, required check `test`, Dockerfile pinned by digest) and its footprint values.
- `deploy/dev/`: `firewall.sh` (D-161), `networks.sh` (D-155), `verify.py` (read-only; reuses SDS's running-commit and health readers through the outbound guard), and four example files holding the dev values in one home.
- Tests, in `tests/landlord/dev_kit/` (49): each shell script runs for real against fake `iptables` and `docker`. `verify` runs over a fake sender. Each example file is read, and the instance's wiring and Change Manager's sign-in parts are built from it, by the code's own reader, and the doc's table is checked against the examples. That test caught one bad value: Change Manager's address needs a callback path.
- `src/sds/checks/area_check.py` and `static_checks.py`: `deploy/<kit>/` counts as in an area, and its Python is linted and formatted. Tests first. `CLAUDE.md` and `README.md` say so.

## Checks
- `make check` (local): lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text passed. Tests: 18,400 collected and 17,219 passed. Every one of the 49 new tests passed. The rest need `SDS_TEST_DATABASE`, which the local Postgres can't serve (as earlier reports found), and `test_the_clean_tree_is_passed` fails for the same reason; 1 recorded failure (rule 33, the landlord's image). CI is the proof: see the PR.
- `shellcheck` on both scripts: clean. `code-standards risk`: `normal` (no vendor review). `/code-review` (medium): 4 nits. I fixed 2 (S10's check made exact and its SQL safe to rerun; `networks.sh` says why one subnet only). I left 2: a commit that can't be read is couldn't check by D-142, and a deploy kit ships in no instance, so the apart-areas rule needn't cover it.

## Concerns (gaps for HQ)
1. The landlord has no image (`images/` has only the instance's and Change Manager's). Blocks S8.
2. `sds-instance` serves no web application, so nothing answers Change Manager's calls (R6a/W-600).
3. Nothing makes Change Manager's credential or holds its fingerprint in the instance (B2/W-602).
4. No entry point applies the record's migrations and grants; S11 runs them by hand.
5. Members, footprints, directives, version limits and npm members are `not_yet`: Update can't start (blocks S15).
6. infraops' tool names and arguments come from HQ's gate files; this machine has no copy of its tool list. S0 checks them first, and W6 covers what's missing (destinations, volumes, mounts).
7. The firewall rule isn't kept across a reboot (the landlord's probe fails closed until S2 runs again). Coolify's `SOURCE_COMMIT` build argument is unverified; S9's check catches it.
8. The areas check now accepts `deploy/<kit>/` (`src/sds/checks`, not named as another worker's). `CLAUDE.md` said only `src/` and `tests/`.

## My calls
- Tests in `tests/landlord/dev_kit/`: the partitions and firewall are the hosting side, and `instance/` is W-600's.
- Shell for the server scripts (the host has no SDS environment); Python for `verify`, so it reads exactly as SDS reads.
- The example files are the one home of the dev values; a test holds the doc's table to them.
- Names: client `devtest`; networks `sds-devtest-apps`/`-instance`; range `10.240.0.0/16`, subnets `.250.0/24` and `.251.0/24`.
- The member repository is public: it holds only the test app, and Coolify then needs no deploy key.
- `model_way = client_key` with `model_cost = 0`: Update calls no model, and a zero budget allows no spend.
- The Warden's stop starts as `stop` and the session sets it to `clear` only on the gate's go (rule 35).
- The by-hand log lives in the gate's report, since no path adds such a row to the instance's record.
- Two word exceptions in `dev-test-member.md`: npm's manifest name and D-142's field.

## Rules followed
- 3: the kit ships nothing into an instance; images come from `main`'s workflow by commit.
- 5, 6: S15 checks a record line for each of the seven stages; Decide's names the approval.
- 11: the by-hand log names who stood in, for each step.
- 12: the test client's own two projects and machine account; its landlord credential is issued for `devtest` alone.
- 14: only settings and secrets differ; the images are the same for every instance.
- 15: one written process, every value from a file or a named step, nothing typed from memory.
- 17: not touched; this is a dev run, not a release.
- 18: the hosting credential and the App key are the landlord's alone; the instance gets a landlord credential.
- 19: the instance network and the apps network are separate; the member holds no SDS secret.
- 20, 32: tests read every example with the code's readers and build the parts as each start does.
- 21: each script and step checks first and can be run again; S10's SQL creates only what's missing.
- 23: secrets go through pipes to files, never into arguments, logs, or the transcript; `bws` lists ids only.
- 26: the machine account reads the client project and changes only SDS's own; each file is the process user's alone.
- 28, 29: the record's role only reads and adds (S11's grants); no data is changed.
- 30: `verify` checks each reply with SDS's own readers.
- 33: every image is pinned by digest (the probe, the member's Node, Postgres in S10).
- 35: the stop is held until the gate says go.

## Standards followed
- Code Brain 5: no script or step prints a secret.
- Code Brain 4: no exception is swallowed; each failure is an answer.
- Code Brain 3: every script prints one JSON object a line.
- Infra Brain 2, 591 to 593: no secret, token, or real UUID in the tree; the examples hold made-up ones.
- Infra Brain 3: no `:latest`; images by commit or digest. Infra Brain 9: the probe is `python` slim.
- Infra Brain 211: the PR targets `main`.
- Roads (`linting-formatting`, `ci-gate`, `testing-strategy`): ruff, pyright and pytest in `make check`; tests before code.
- Secrets quickstart: runtime fetch by id, placed as files, nothing in env or argv.
