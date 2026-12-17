Outcome: done

# B6b: Change Manager's Warden's view (read only), continued from W-614

## What I built
- I merged W-614's local branch `hq/p2-b6b-wardens-view` (head `5fa0588`, eight commits, tests committed before code). Its worktree had no uncommitted changes. Then I checked the work against the handoff and added one fix (`75086bf`).
- **The instance:** `GET /warden/record` (`src/sds/instance/web/wardens_read.py`). It's opened by Change Manager's credential, and the Warden's checker checks the token (`wardens_view` audience, `wardens_login`). The person must be `ActorKind.WARDEN`. It gives every work of this client in the client's read's form. The client's read and the Warden's read now share `record_read.py`, so the client's read refuses the Warden's token and the Warden's read refuses the client's. A read adds nothing to the record.
- **Change Manager:**
  - The Warden signs in by the same PKCE flow as the client, with the Warden's view's audience and client ID, coming back at `/warden/signed-in`. That sign-in has its own pending sign-ins, sessions and `__Host-wardens-*` cookies.
  - `GET /warden` lists each work with its record and has no form but sign-out.
  - The permit gains only `GET /warden/record`, so `/closes`, `/retries` and `/lifts` are still refused (`test_rule_25.py` passes).
  - A new required setting, `wardens_view`, is refused if it equals `change_manager`.
- **Wiring:** none needed. `src/sds/instance/serving.py` has passed `wardens_checker=wardens_login_token_checker(settings, outside.outbound)` since #250, and `web_application` now mounts the Warden's read with it. There's no call for HQ to fold into `wiring.py`.
- **My fix:** the shared read's couldn't-check text said "for the client". The Warden's read gives it too, so it now says "the record couldn't be read".

## Checks
- `SDS_TEST_DATABASE=postgresql://devon@127.0.0.1:5617/sds_test_hq_w_617 make check`: `all checks: passed`, with 19191 tests collected and 19191 passed, including `tests/end_to_end`.
  - It ran on a throwaway trust-auth cluster under `/tmp/w617-pg`, because the shared server asks the test's own roles for a password. That cluster is still running on port 5617, and HQ can stop it.
- `code-standards risk`: high-risk (auth: the `real_logins` tests).
- `/code-review` (medium): 4 nits. I fixed one (the couldn't-check text). The rest are under concerns or my calls.
- `vendor-review`: complete, 2 of 2 seats (Claude, Codex); agy off by configuration.
  - Codex [high, cited]: the new required `wardens_view` setting stops a Change Manager whose settings file doesn't have it from starting. That's rule 20 as designed, but it's a deploy-order risk (below).
  - Claude [low, cited]: sign-out ends both sessions and lands on `/`. This was a choice (below).

## Concerns
- **Deploy order.** Change Manager now requires `wardens_view`, and the settings reader refuses undeclared settings. So the dev Change Manager's `/etc/sds/settings.toml` has to gain `wardens_view` in the same deploy as this code, and lose it if the code is rolled back.
  - `docs/operations/dev-coolify-secrets-and-settings.md` says Change Manager's "first three" settings are shared. It should now say four and add `wardens_view`.
  - That file is on this piece's do-not-edit list, and so is the only other operations page about Change Manager (`dev-coolify-run.md`). So I added no `docs/operations/` section; HQ should fold this into the piece that owns those pages.
- **Alobar ID setup.** The Warden's view's client in Alobar ID must register `<Change Manager origin>/warden/signed-in` as a redirect URI, as a public PKCE client with no secret.
- **No subject check in Change Manager.** Change Manager doesn't check who signed in as the Warden. Any Alobar ID login with the `wardens_view` audience gets a session there, but it reads nothing, because the instance checks `wardens_login` (rule 31), as for the client.

## My calls
- I kept W-614's call to drop a separate checker builder in `src/sds/instance/web/`. `serving.py` (#250) already builds the Warden's checker from settings, and a second builder would copy that fact (build quality 1).
- Sign-out ends both the client's and the Warden's sessions and redirects to `/`. That's one sign-out for the browser, the cautious choice.
- When the instance refuses the Warden's read for a reason other than the login, the page shows fixed text with a 409. A refused login ends the Warden's session (403), and couldn't check gives 503 with no works listed.
- The Warden's page labels a work without a member as the instance's work, and escapes everything it shows.

## Rules followed
- 5, 6, 9, 36: don't apply. This is a read; nothing moves through the flow or rolls back.
- 11: a read names no one and adds nothing (`test_rule_11.py` in both new test folders). Only the Warden's acts name the Warden.
- 12: the instance holds and reads only its own client's work.
- 14: no client-specific code. The Warden's view is a setting (`wardens_view`) that every Change Manager has.
- 15, 33: unchanged. No new dependency or pin.
- 19: unchanged. Change Manager calls the instance, and no member app is involved.
- 20, 32: `wardens_view` is checked at start. It refuses when missing or equal to `change_manager`, naming the setting (`test_rule_20.py`).
- 21: the caller keeps its timeout, and a read can run again without harm.
- 23: the token and Change Manager's credential each go only in their own header, and are never logged, shown, or put in the page (`wardens_view/test_rule_23.py`, `wardens_read/test_rule_23.py`).
- 26: each login goes only to its own path, and each session and cookie only to its own pages. The permit gains only the Warden's read (`test_rule_26.py` in both folders, and `test_rule_25.py`).
- 28: only reads, never writes.
- 30: the credential and then the token are checked before the record is read. An expired, wrong-audience, or unsigned token reads nothing. An unreachable login service is couldn't check with no works (`real_logins/test_rule_30.py`). The instance's reply is judged in Change Manager (`wardens_view/test_rule_30.py`).
- 35: unaffected. The read acts on nothing.

## Standards followed
- Code Brain 5: no token, credential, header or body is logged. Logs hold the path, counts, and error type names only.
- Code Brain 4: each caught error has a comment and becomes couldn't check.
- Code Brain 3: the log lines go through `structlog`'s JSON to stdout.
- Road `auth`: Change Manager stays a public client, with PKCE and no client secret, for both the client's sign-in and the Warden's. It holds nothing but sessions.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: `make check` is green (Ruff, types, tests), and the tests were committed before the code they guard.
