Outcome: done

# C4: house rule 2's rotation of Change Manager's credential, wired

## What I built

- `wire()` passes `rotation=` to `SecretStoreStation`. `wiring.rotation()` builds the `Rotation`
  from `Outside`'s new `store`, `writer`, and `temporaries`. It also uses
  `outside.landlord.place_secret`, `change_manager_container`, the instance's own
  `ChangeManagerCredential` (for `accepted` and `opens`), and a `HealthReader` on
  `change_manager_host` + `LIVE_PATH`.
- `instance_secrets.writer_for` builds a writer that may write `ROTATED` only. `temporaries_for`
  builds temporaries for `ROTATED` plus `KEPT`'s copy. `outside_parts` builds both, on SDS's own
  project and the store's token.
- Item 3: `BitwardenTemporarySecrets` takes a `copies` map (copy name → rotated name). It refuses
  a copy with an ID in the map, a copy of a name it may not rotate, or a name of the wrong shape.
  The writer and `checked_writable` are unchanged, so the writer still refuses the kept copy. The
  copy's ID lives only in the work's record.
- New settings `change_manager_container` and `change_manager_host`. The container must fit the
  landlord's resource-name pattern; the host is added to `check_the_hosts`. Both are in
  `OUTSIDE_SETTINGS`. Added both to the dev kit example and the settings doc, and updated the
  station's docstring.

## Checks run

- `tests/instance/run/test_rotation_wired.py`, through `wire()` and `Runner`, using real Bitwarden
  adapters on `FakeSdk`, the real landlord caller over `StandInLandlord`, and a made-up Change
  Manager health:
  - The lane finds the credential due and one work finishes all stages. Change Manager is placed
    the new value; the paths take the new value and refuse the old; both temporaries are deleted.
    Each rotation reply names what it acted on and deleted (two deletions), and no entry holds
    either value.
  - Failure path: Change Manager unhealthy at Release puts the old value back.
  - The test fails with the `rotation=` line removed.
- New tests: copies (`test_temporary.py`), the builders (`test_instance_secrets.py`), rule 20
  (missing setting, host, container) and rule 32 (container length) in `tests/instance/start/outside`.
- Local: 9221 passed across instance, modules, identity_and_secrets, house rule 2 and 16, the dev
  kit, and the names, areas, words, and exception-text checks. The only errors were tests needing
  `SDS_TEST_DATABASE`, which I have no local access to; CI runs those. Ruff is clean, and Pyright
  on the touched areas is clean. CI `make check` passed (14m54s), with the database tests.
- `/code-review`: no bugs, three nits (below). Vendor review (`high-risk`; Claude and Codex ran,
  agy off by configuration) kept two findings. (1) Both seats, Codex rating it high: the `opens`
  gap below, not fixed here. (2) Codex: the put-back test passed even with nothing placed. I
  reproduced it and fixed it: the test now requires switch-and-restore pairs and a switch reply
  that names Change Manager unhealthy.

## Concerns

- **`opens` can't fail as wired (high, per the vendor review).** It asks the instance's own credential listing, which the switch
  relists to the new value just before it probes. So "the new value is refused" and "the old
  still opens" can't happen in production, and rule 16's check rests on Change Manager's
  `/health/live`, which doesn't use the credential. Nothing proves Change Manager presents the new
  value. The handoff named no instance address, so I didn't build an HTTP probe. That failure path
  is tested at the `Rotation` level (`test_rule_16.py`); through `wire()` I tested an unhealthy
  Change Manager instead. Risk: if the place answers placed but Change Manager keeps the old value,
  the work still finishes and deletes the old value's copy, and Change Manager is locked out of
  its instance. The fix needs a check that Change Manager itself calls its instance with the new
  value (change_manager area); HQ to decide.
- **Rule 36:** a put-back at Release sends the rotation round again, up to the model budget (3
  rounds, each placing a new value then the old). The Release stage owns whether a put-back
  should hold; it's outside this handoff's areas.
- Two new required settings: any existing instance settings file refuses to start until it gives
  them. Only the dev example is updated.
- I didn't verify that the dev Bitwarden machine account may create and delete secrets in
  `sds-devtest-sds` (the doc says its token "can change" that project).
- Review nits left as they are: the container's 63-character cap is stated both in `BoundedName`
  and in the landlord's pattern; a copy's name passes the temporaries' name gate the same way a
  rotated name does (`Rotation` checks which is which).

## My calls

- The rotation's client is `client_of(settings)`, the client its Bitwarden parts serve.
- The temporaries' ID map holds all three of SDS's secrets, so none can be taken for a temporary.
  The writer's map holds `ROTATED` only.
- `opens` is the instance's own `ChangeManagerCredential` check (see concerns). Health uses
  Change Manager's `LIVE_PATH` (one home).
- The kept copy is a separate `copies` parameter, not a wider `writable` set.

## Rules followed

- 5, 6, 9, 10: The flow is unchanged. Each stage writes its line. A failed Release check puts the
  old value back (tested). Verify is the machine acceptance (`AcceptedByCheck`).
- 11, 28: Replies name the secret store module. Nothing edits the record.
- 12, 26: Store, writer, and temporaries are on this client's SDS project only, and only the
  secret store station holds them. The writer writes `ROTATED` alone.
- 14, 15, 20, 32: Container and host are settings, built by `outside_parts`. A missing or bad one
  refuses the start by name (tested), and each only narrows (63 characters, DNS name).
- 16: Release checks health, new opens, old refused, using `Rotation`'s checks. See the concern
  about `opens`.
- 18, 19: The place uses the landlord's existing ask. The instance only reads Change Manager's
  health.
- 21, 27: Retry-safe `Rotation` steps and the stages' limits. Release switches the fingerprint
  Make gave.
- 23, 25: The test asserts no record entry holds a value, and that both deletions are named
  before and after.
- 30: Replies are checked by the existing adapters and `HealthReader`.
- 33, 34, 35, 37: No new third-party code. No model runs for a rotation. The Warden's stop holds
  the lane and stages as before.
- 36: See concerns.

## Standards followed

- Code Brain 3: No new logging; the runner's JSON stdout logs are unchanged.
- Code Brain 4: No new `except`; failures are typed answers.
- Code Brain 5: No secret is logged; values stay in `SecretValue`, and the test checks the record.
- BWS handling: Secrets are referenced by settings ID, and none is committed. Temporaries' IDs live
  only in the work's record.
