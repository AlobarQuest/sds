Outcome: done

# C4: house rule 2's rotation of Change Manager's credential, wired

## What I built

- `wire()` now passes `rotation=` to `SecretStoreStation`. A new `wiring.rotation()` builds the
  `Rotation` from: `Outside`'s new `store`, `writer` and `temporaries`;
  `outside.landlord.place_secret`; the `change_manager_container` setting; Change Manager's
  credential (the same `ChangeManagerCredential` the web app checks); and a `HealthReader` on
  `change_manager_host` + `LIVE_PATH`.
- `instance_secrets.writer_for` builds a `BitwardenWriter` that may write only `ROTATED`.
  `temporaries_for` builds a `BitwardenTemporarySecrets` that may make temporaries for `ROTATED`
  and for `KEPT`'s copy. Both use SDS's own project and the same token as `store_for`.
  `outside_parts` builds them.
- Item 3, the kept copy: `BitwardenTemporarySecrets` takes a new `copies` map (copy name → the
  rotated name it copies). At build time it refuses a copy that has an ID in the map, a copy of a
  name it may not rotate, and a name of the wrong shape. The writer and `checked_writable` are
  unchanged, so the writer still refuses `change_manager_credential_kept`. The copy's ID lives only
  in the work's record.
- Two new settings in `outside_settings`: `change_manager_container` (`BoundedName`, at most 63
  characters, and the start checks it is a name the landlord gives a container) and
  `change_manager_host` (added to `check_the_hosts`). Both are in `OUTSIDE_SETTINGS`, so a missing
  one refuses the start by name.
- Docs: `dev-coolify-secrets-and-settings.md` lists both settings and the rotation's use of the
  credential. `deploy/dev/instance.settings.example.toml` has both, and its test checks the doc's
  table against it. Updated the station's docstring.

## Checks run

- New test `tests/instance/run/test_rotation_wired.py`. Through `wire()` and `Runner`, with the
  real Bitwarden adapters on `FakeSdk`, the real landlord caller over `StandInLandlord`, and a
  made-up Change Manager health:
  - The lane finds the credential due, and one work finishes Make → Verify → Release → Watch and
    report. Change Manager holds the new value; the paths take the new value and refuse the old;
    both temporaries are deleted; every rotation call's reply names what it acted on and deleted
    (two deletions); no entry holds either value.
  - Failure path: Change Manager unhealthy at Release puts the old value back each round.
  - I checked that the end-to-end test fails with the `rotation=` line removed.
- New tests for: copies in `test_temporary.py`; `writer_for`/`temporaries_for` in
  `test_instance_secrets.py`; rule 20 (missing setting, host, container) and rule 32 (container
  length) in `tests/instance/start/outside/`.
- Local test runs: the rotation, Bitwarden, secret store, instance start and run, and dev kit tests
  pass, including house rule 2's and rule 16's tests. The only errors were tests that need
  `SDS_TEST_DATABASE` (no local database access); CI runs those.
- `ruff check` and `ruff format --check` are clean. Pyright on the touched areas: 0 errors.
  `make check` green in CI: RESULT_CI.

## Concerns

- **`opens` can't fail as wired.** It asks the instance's own `ChangeManagerCredential`, the
  listing every path checks. The switch relists the new value alone before it probes, so "the new
  value is refused" and "the old one still opens" can't happen in production. Rule 16's check that
  the new value works therefore rests on Change Manager's health and the listing; nothing proves
  that Change Manager presents the new value. The handoff names no instance address setting, so a
  real HTTP probe of the instance's own paths was out of scope. Because of this, the handoff's
  failure path "the new value doesn't open the paths" can't be reached through `wire()`. It is
  covered at the `Rotation` level (`tests/identity_and_secrets/rotation/test_rule_16.py`). Through
  `wire()` I tested the put-back with an unhealthy Change Manager instead. HQ may want an HTTP
  probe through the instance's public address.
- **Rule 36.** When Release puts the old value back, the work goes round again up to the model
  budget: three new values placed and put back, then it stops. Rule 36 says a rolled-back change
  is held. Whether a rotation's put-back counts as a rollback that should hold belongs to the
  Release stage, outside this handoff's areas.
- The instance's Bitwarden machine account must be able to create and delete secrets in
  `sds-devtest-sds`. The doc already says "the instance's token can change" that project. I didn't
  verify the dev account's actual permissions.

## My calls

- The rotation's client is `client_of(settings)`, the client the store, writer, and temporaries
  serve, so the store's client check always matches.
- The temporaries' ID map holds all three of SDS's secrets, so none can be taken for a temporary.
  The writer's map holds only `ROTATED`.
- The health path is Change Manager's `LIVE_PATH`, imported from `sign_in_parts` (one home).
- The kept copy is a separate `copies` parameter, not a wider `writable` set, so the writer's
  checks don't change.
