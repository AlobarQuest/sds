Outcome: done

# The join piece: stations wired, the launch image's one home, the place-one-secret ask

## What I built
- **Stations wired.** `module_stations` registers the health, running commit, GitHub, toolchain and secret store stations. Only `SecretStoreStation` is handed the landlord caller. It passes on `github_token`, `read_out` and `place_secret`. The GitHub and toolchain stations get the secret store station instead, so they receive a token or a read-out and nothing more. Because a GitHub/toolchain station serves one repository, `instance/member_stations.py`'s `EachMembersStation` builds one at each call. It finds the work's member from the record's first entry, and the member's repository from a new `ReadsRepositories` reader.
- **New setting and file.** The new setting `landlord_host` is checked as a DNS name, as alert-hub's host is (`check_the_hosts`). The landlord credential is read from `/run/sds/landlord-credential` (`places.py`). `wire()` now takes a `clock`.
- **The launch image's one home.** The launch image moved to `sds/modules/toolchain/launch_image.py` and is still pinned by digest. `outside.py` reads it there, and the old file is gone.
- **The place-one-secret ask, client side.** The contract is in `identity_and_secrets/landlord_place.py`: POST `/v1/place-secret` with `{resource, name, value}`. `200` must be exactly `{resource, name}`, `403` is the one refusal, and anything else is couldn't check. `LandlordCaller.place_secret` and the `LandlordAsks` protocol add it.
  - The value must be a `SecretValue` of at most 4096 bytes. A value that holds the landlord credential is never sent.
  - Reasons are scrubbed of both the value and the credential.
  - The secret's name is `[a-z][a-z0-9-]*`, at most 63 characters. It may not be the name of a file the landlord places itself (`bitwarden-token`, `landlord-credential`, `wardens-stop`).
- **Follow-ups.**
  - `run.py` (243 lines) is split into `run.py` (entry point, 81 lines), `runner.py` (the loop, 174) and `runner_alerts.py` (68).
  - Runner alerts are the closed enum `RunnerAlert`, each with a fixed title and severity. The alarm's log event is now fixed words too.
  - The write-files contract now says the mode each file is written in, and that the reply names none.

## Checks
- **CI `make check` on PR #230 (commit `fec63dc`): `all checks: passed`, tests passed with 17,741 collected.**
- `make check` at `7aa51b4` (main merged), locally with `SDS_TEST_DATABASE=…/sds_test_hq_w_588`: lint, format, types, areas, words, secrets, pins, image pins and exception text passed.
  - Tests: 17,741 collected, 16,566 passed.
  - Every failure is `psycopg.OperationalError` (2,344 times; the local Postgres refuses the fixtures' roles over TCP), plus `test_make_check`'s nested run, which hits the same error. CI is the proof.
- Targeted runs: `tests/identity_and_secrets`, `tests/modules`, `tests/instance/run` and `tests/instance/start` all pass, except the one DB-backed start test.
- Mutation check: handing `outside.landlord.read_out` to the GitHub station makes the "only the secret store station holds the caller" test fail.
- `/code-review` (high): 3 check failures (a line's length, the listed words "carry" and "cell"), all fixed. 2 nits, below.
- `code-standards risk`: high-risk (secrets). `vendor-review`: claude and codex ran; agy was off by configuration.
  - Codex [high], **reproduced**: a place could overwrite `wardens-stop` or the instance's other placed files. Fixed; the test came first.
  - Codex [high] and Claude [low], cited: the repositories reader isn't stored yet. See concerns.

## Concerns
- **Repositories aren't stored yet.** `NotStoredYet.repository_of` raises, so in a real instance a GitHub or toolchain call raises at each step, and the runner sends a step-raised alert (same key each pass). Before this change those calls went to the person and waited. In practice Make and Release are refused first, because the footprint isn't stored either.
  - The repository store is a named later piece. When it's built, the landlord's name for the repository should have one home with `MakePart.repository`, which already holds it.
- **One repository per member.** The GitHub module's calls don't name a repository, so a member with more than one can't be served yet.
- **Rollout.** Every instance's configuration needs `landlord_host`, and the landlord must place `/run/sds/landlord-credential`, or the instance refuses to start (exit 2).
- **Server side (R3b).** It must refuse the reserved names too. This client refuses them, but the landlord shouldn't rely on that.
- `landlord_place` imports `sds.instance.places`, the one home of the placed files' names. That's an import from identity_and_secrets into instance.

## Calls
- I built the GitHub and toolchain stations per call, from the work's member, rather than adding repository settings. The model says the footprint keeps a resource's landlord name, and a client has many members.
- Other stations ask the secret store station, not a narrowed wrapper of the caller. It matches D-130's "asks it", and a test can walk it.
- The place ask has no module call, because a call's ask goes into the record (rule 23). It's a method only the secret store station exposes.
- The place body reuses the set ask's `name`/`value` keys, matching the existing asks' shape.
- The landlord caller uses the `read_timeout` setting, rather than adding a new one.
- I reserved the three placed-file names on the client side (vendor review).
- I chose the new file names `launch_image.py`, `member_stations.py`, `runner.py` and `runner_alerts.py`.

## Rules followed
- 5, 6, 9, 10, 27, 34, 36, 37: no flow or stage logic changed. Make and Release reach the stations they already call.
- 11: every station replies as its module's actor.
- 12: the landlord caller acts only for this instance's client. The landlord refuses names not on its list.
- 14: the launch image is a constant, and the landlord host is a setting. No per-instance code.
- 15: the start is unchanged, plus one setting and one placed file.
- 18: the instance holds only its landlord credential, read at each ask. Placing over the instance's own credential files is refused.
- 19: n/a, nothing reaches from an app.
- 21: a place asked again is safe. A raise from an unread repository is alerted, never silent.
- 23: tests show the placed value only in the body, never in an answer, reason, repr, log line or exception's text. There is no command line.
- 25: the GitHub and toolchain stations still require what they act on, and the place names its container and secret.
- 26: only the secret store station is handed the caller, proved by walking the object graph.
- 28: no record writes.
- 30: the place reply is checked strictly. Malformed, other-name and echoed replies are couldn't check.
- 33: the launch image is pinned by digest, tested in the toolchain module.
- 35: the Warden's stop file can't be overwritten by a place ask.

## Build qualities
1: the image has one home, alert titles are declared once, and placed names come from `places.py`. 2: couldn't check is never placed. 3: `run.py` is split. 4: the place contract is stated and tested. 5: tests for each behaviour. 6: the old image file was removed. 7: docstrings were updated, including `instance/__init__.py`. 8: n/a.

## Standards followed
- Code Brain 5: no secret is logged or echoed. Reasons are scrubbed, and a test captures the logs.
- Code Brain 4: no new swallow. `send_alert` keeps its justified, logged handler.
- Code Brain 3: structured JSON logs. The alarm event is fixed words.
- Infra Brain 1, 5, 6, 211, 212: not touched (no images, deploys or migrations).
- Infra Brain 2, 591–593, 1032: no secrets committed. Test values are made up and joined at run time. The secrets check passed.
- Infra Brain 3: the image is pinned by digest, not `:latest`.
- Roads (linting, CI gate, testing strategy): `make check` gates. Tests were committed before code.
