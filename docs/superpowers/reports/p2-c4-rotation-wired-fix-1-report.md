Outcome: done

# C4 fix round 1: a real rule-16 check that Change Manager took the new value

This replaces PR #269. The branch merges `origin/hq/p2-c4-rotation-wired` (W-632's C4, a fast-forward from `2b47112`) and adds this fix.

## What I built

- **Change Manager's check, `GET /health/credential`** (`change_manager/credential_check.py`, `Caller.check_credential`). Each ask reads the placed credential right then (D-168) and makes one `GET /record` to the instance with that credential and no login. The instance checks the credential before the login, so the answers are: a 400 that is exactly `LOGIN_REFUSED` is passed; a 401 or 403 is failed; anything else, including no reply or an unreadable credential, is couldn't check. The reply is `{"answer": …}`, sent with `no-store`. The path is in `FIXED_PATHS`.
- **The instance's ask** (`instance/change_manager_check.py`, `credential_taken`). It is one GET at `change_manager_host` through the outbound guard, under `read_timeout`. Only a 200 holding exactly `{"answer": "passed"|"failed"}` counts as that answer. Anything else is couldn't check.
- **`Rotation`** takes a new `taken` check. In the switch, after health and after the instance lists only the new value, "the new value opens" asks `taken`. "The old value is refused" still asks the instance's own listing. If `taken` fails, the switch reports `NEW_REFUSED`; if it couldn't check, `PATHS_COULDNT_CHECK`. Either way the old value is put back. Verify's `check` is unchanged.
- The meaning of `change_manager_host` and the settings doc now mention the check. No new setting.

## Checks run

- New tests:
  - Wired, through `wire()`: the full pass now asserts that the check was asked at Change Manager's host. Change Manager keeps the old value: the check fails, Release puts the old value back, `DELETE_KEPT` is never asked, and the kept copy remains. The check couldn't check (four reply shapes): it never passes.
  - Change Manager: real instance passed and failed; status/body → answer table; no reply; unreadable credential sends nothing; only the credential header is sent; the path's reply. Rule 23: no answer, reply, or log holds the credential or its fingerprint.
  - Rule 16: Change Manager didn't take the value, so the switch fails and the old value is put back. This test fails on the old wiring.
  - The instance's ask: its closed form; every other reply is couldn't check.
- Mutation: with `taken` hard-wired to passed, 5 of 7 wired tests fail.
- Local runs:
  - change_manager, identity_and_secrets, instance, checks, modules/bitwarden, secret_store, health: 7870 passed. The errors are tests that need `SDS_TEST_DATABASE`, which I don't have locally. The 51 failures were `test_make_check`. After one fix ("carry" is on the words list), that check fails only `tests`, which is the missing database.
  - members_and_directives/rotation (house rules 1 and 2) and secret_store: passed. `tests/end_to_end` needs the database: CI.
  - Ruff and format are clean; Pyright on the touched areas reports 0 errors.
- `/code-review`: no bugs. Two nits (ordering, already covered by the real-instance test; a cached reply from a proxy, which the `no-store` reply guards against).
- Vendor review: `high-risk`. Claude and Codex ran; agy was off by configuration. Two kept findings, both reproduced outside the repo; see concerns 1 and 2.
- CI `make check` passed (21m27s), including the database and end-to-end tests.

## Concerns

1. **Crossed host (Codex: high; reproduced).** The check trusts whatever Change Manager answers at `change_manager_host`. If that setting points at another healthy Change Manager, the check passes even though this one never took the value, and the kept copy is later deleted. A fix needs a binding: for example, the instance's listing records that the new value opened a call during the check. That changes `ChangeManagerCredential`, which is outside this handoff's areas, so it's HQ's call. The setting is the Warden's, made by one process (rule 15).
2. **The path needs no sign-in (both seats; reproduced).** This is per the handoff. Anyone who can reach Change Manager can set off credentialed record reads (up to 3 tries each) and learn whether its credential works right now. No secret leaves. Options: rate-limit or cache the answer, or keep the path off the public ingress.
3. **Time limits.** The instance gives the check `read_timeout` (dev: 10s), but Change Manager's own call can take up to 3 × 10s plus waits. On a slow instance the check is couldn't check, and the old value goes back. That's safe, but a round can fail again.
4. `tests/change_manager/conftest.py`'s `real_caller` now reads from the `placed` fixture, so a test can place a value the instance doesn't list.

## My calls

- The check reads `/record` with no login (the only read path). It counts as passed only on the exact `LOGIN_REFUSED` 400, since the instance checks the credential first.
- `taken` is a separate `Rotation` parameter, rather than `opens` guessing which value it was given.
- The path is `/health/credential`, defined beside `LIVE_PATH` in `sign_in_parts`. The field name lives in `credential_check.py`; the instance imports both (one home).
- It reuses `NEW_REFUSED` and `PATHS_COULDNT_CHECK`; no new `Why`.
- I left the follow-ups as told: rule 36's hold after a put-back, older settings files missing the two settings, and the 63-character cap stated twice.

## Rules followed

- 5, 6, 9, 10: The flow is unchanged. A failed or couldn't-check check at Release puts the old value back (wired tests).
- 11, 28: Replies name the secret store module; nothing edits the record.
- 12, 26: The check opens nothing else and uses Change Manager's existing permit (GET `/record`). The instance's permit covers that one path at that host.
- 14, 15, 20, 32: No new setting; the host is the existing checked setting.
- 16: The new value is now checked by Change Manager's own call to the instance; the old value by the instance's listing. Tested wired and at `Rotation`.
- 18, 19: Change Manager calls its own instance. The instance reaches Change Manager; no member app is involved.
- 21, 27: Each check runs under a time limit and is a GET, safe to ask again. No change to fingerprints.
- 23: No answer, reply, or log holds the credential or its fingerprint (rule-23 test).
- 25: The check acts on nothing; the deletions are unchanged.
- 30: The instance accepts only the closed reply form; Change Manager accepts only an exact login refusal.
- 33, 34, 35, 37: No new third-party code and no model. The Warden's stop is untouched.
- 36: A follow-up, left as told.

## Standards followed

- Code Brain 3: New log lines are structlog JSON on stdout.
- Code Brain 4: Each `except` is commented and logs the error's type.
- Code Brain 5: Logs name a status and an answer, never a value or a header.
- BWS handling: No secret is added, printed, or committed. The credential stays in its placed file.
