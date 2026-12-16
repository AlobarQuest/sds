Outcome: done

# R3b: the landlord's launch asks on Docker, place-secret, and D-161's probe

**Built.** The landlord now answers `/v1/launch/start`, `/run`, `/write`, `/read`, `/close-network`, and `/remove`, and `/v1/place-secret`. Its statuses and bodies are the ones the caller's contract files accept; their constants are imported, never copied.

- `docker.py`: Docker Engine API v1.44 over a Unix socket, standard library only. It sits behind the `Docker` Protocol in `vendors.py`.
- `members_code.py`: the commit's files come from GitHub's git API (tree, then raw blobs) through the outbound guard. It uses one token per fetch, and that token never reaches a launch.
- `launch_start.py` and `launch_network.py`: a launch is one container and one network of its own, both named by a fingerprint of the client and the work, round, and number. The network is cut from the reserved range (/28s) and probed before use (D-161). The container is labelled with its client, work, round, number, repository, commit, limits, and expiry. It has no added env, gets the asked CPU and memory, no-new-privileges and a pids limit, and runs `sleep <limit>`, so it stops by itself.
- `launch_steps.py`: run and write share one step sequence. Each step is done once, and its answer is kept in `journal.py`, which outlives a restart.
- `launch_read.py`: compares the launch's copy against the commit, as git does, using `ignored.py` (gitignore rules).
- `reaper.py`: runs every 30 s and removes expired launches, probes, and orphan networks by label.
- `place_secret.py`: places `/run/sds/<name>`, mode 0400, in a 0700 folder.

**New settings:**
- `SDS_LANDLORD_DOCKER_SOCKET` and `SDS_LANDLORD_STATE`: absolute paths.
- `SDS_LANDLORD_LAUNCH_RANGE`: a private IPv4 network of /28 or larger.
- `SDS_LANDLORD_SERVER_ADDRESS`: an IPv4 address.
- `SDS_LANDLORD_PROBE_PORT`
- `SDS_LANDLORD_PROBE_IMAGE`: pinned by digest, and must hold `python3`.
- The clients file also gains `[clients.<c>.share] cpu_millicores, memory_mib`. A client with no share starts no launch.

**What R6 must set up on the dev Coolify:**
- Mount Docker's socket into the landlord.
- Mount a persistent volume at `SDS_LANDLORD_STATE`.
- Choose the reserved range, and add D-161's firewall rule that refuses that range on every server address.
- Set the probe address and port to a port that **listens** on the server: a refused connection counts as "rule in place".
- Pin a `python:3.12-slim@sha256:…` probe image.
- Add a share to each client.
- Confirm that Coolify names an app's container `<uuid>-…`, which place-secret relies on.

**Checks:**
- `tests/landlord`: 318 collected, 318 passed, at c3309bc (merged with origin/main f3d247b).
- `make check` in CI on PR #234: **passed**. Locally: lint, format, types, words, and the other checks pass. `tests` fails locally only because there is no `SDS_TEST_DATABASE` (the record/DB tests), the same as on `main`; the 3 recorded failures listed are `main`'s (#232). CI has the database.
- `/code-review` (high): 10 findings, all fixed.
- `code-standards risk`: high-risk (secrets: place_secret).
- `vendor-review`: Claude and Codex ran; agy is off by configuration. 6 findings: 5 fixed, each with a regression test, and 1 left (see concerns).

**Concerns:**
- Codex's finding is left on purpose: a probe that is refused because nothing listens passes the network. The handoff says refused means the rule is in place, so the probe port must be one that listens.
- A start is synchronous and fetches blobs 8 at a time. Repos near the cap (10k files or 128 MiB) may outlast the caller's timeout. A retry is safe, because it is the same launch.
- A step that was running when the landlord restarted is answered 503 from then on, as is every later step or read of that launch, until its expiry. It is never run twice.
- Docker has no exec-kill, so runs go through coreutils `timeout`, and removals use `rm -f` in the launch. Both need coreutils in the image.
- No capability drop, beyond Docker's defaults, for now. The stronger sandbox is deferred (D-155).
- A placed file is lost when Coolify recreates the container on redeploy.
- The new structure has no standard on container hardening or Docker API versions. The handoff's standards don't cover them.

**My calls:**
- I fetch code through the git API, not the tarball. The guard never follows GitHub's tarball redirect and caps a body at 16 MiB.
- Step state lives in a journal on disk, a new setting. Without it, "each step runs once" and "never started again" would not survive a restart.
- While a step runs, another step is answered 202 and not started, so there is one step at a time.
- A reserved secret name gets 403, the one refusal. A malformed name gets 400.
- Share counts the client's standing launches only, under a per-client lock.
- Timed out means `timeout`'s exit code is 124 or 137 and the limit has passed by the landlord's clock.
- Placing a secret needs exactly one running container named `<uuid>-…` and not `-pr-`; anything else is 503.

## Rules followed
- 5: nothing here moves work between stages; it does not apply.
- 6: does not apply. It is an outside-the-flow service and keeps no stage record.
- 11: each log line names the client that asked, and the journal records the client.
- 12: launches and placements are keyed to one client. Credential rotation is unchanged.
- 18: ownership comes only from the landlord's labels and journal, and any other name gets the one refusal (tests in `test_rule_18`).
- 21: the same start gives the same launch, each step runs once and the record survives a restart, and close and remove can be asked again (tests in `test_rule_21`).
- 23: no token or placed value reaches a container, a label, an archive, or a log line, and Env is `[]` (tests in `test_rule_23`).
- 25: remove and close act on the named launch only, and the reaper logs each name before removing it (tests in `test_rule_25`).
- 28: the record is not touched. The landlord's journal is its own state, not SDS's record.
- 30: every body is checked against the contract (400), and every Docker and GitHub reply is checked (tests in `test_rule_30` and `test_members_code`).
- 34: the landlord runs only the command asked, with no shell. Choosing allowed commands stays at the instance.
- 35: unchanged. `RESERVED_NAMES` (the Warden's stop file included) can't be placed.
- 37: does not apply. There is no model here.

## Build qualities
- 1: limits, keys, and paths are imported from the contract files, and labels and settings are defined once.
- 2: Docker or GitHub failing, a probe that couldn't run, or a lost step is 503, never success.
- 3: each part is a small module.
- 4: the contract files are the check, and the tests read the replies with the caller's own `*_answer_from`.
- 5: 318 tests, including the full flow over a real socket.
- 6: nothing dead is left.
- 7: the module docs are updated.
- 8: lint, types, and words are checked by machine.

## Standards followed
- Code Brain 5: no secret, header, or body is logged. Placed values and tokens are tested absent from the logs.
- Code Brain 4: every except either converts the error to couldn't check or logs it, and says so in a comment.
- Code Brain 3: logs are one JSON line each, on stdout.
- Infra Brain 2, and 591 to 593: no secret is committed, and tests make their values at run time.
- Infra Brain 3: launch and probe images must be pinned by digest. No `:latest` is used.
- Infra Brain 9: R6 is told to pin a `python:3.12-slim` probe image.
- Infra Brain 211: the PR targets `main`.
- Roads (lint, ci-gate, testing): `make check` gates, and the tests are behavioural.

## Fix round 1

HQ's review of `51ac52d` found that a placed secret was owned by root. The tar entries had no uid or gid, so an app running as a non-root user got EACCES on a file the landlord had answered 200 for. Started by W-595 and finished by W-598.

- `place_secret.py`: before placing, the landlord runs `id -u` and `id -g` in the app's container. It uses exec with no shell, as the container's configured user, with a 10 s limit and 64 bytes of output. Both tar entries get that uid and gid.
- The id must be ASCII digits from a clean exit with uncut output, and at most 2³²−2. (2³²−1 is chown's "no change" value.) Anything else answers 503 (couldn't check), and nothing is placed.
- `docker.put_archive(..., keep_owners=True)` leaves out `copyUIDGID`, so Docker keeps the archive's owners.
- Tests: the placed folder and file are owned by the process user, and `id` runs once with `-u` and once with `-g`. There are nine unresolved cases: a non-zero exit, a name, a negative number, empty output, a value over the bound, 2³²−1, cut output, and a gid that fails after a good uid. Each one answers 503 and places nothing.
- `tests/landlord`: 328 passed. CI on #237: `make check` passed.
- The new PR replaces #234 and carries HQ's round-0 follow-ups: the repeat start that ignores changed image, commit, or limits; the probe timeout; and `_new`'s unguarded cleanup.
- An image with no `id` program (distroless, scratch) can't take a placed secret. Such a place answers 503, never 200, as HQ asked.
