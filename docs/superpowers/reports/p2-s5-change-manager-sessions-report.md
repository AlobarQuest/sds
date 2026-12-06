Outcome: done

# Report: Change Manager's sessions and sign-in routes (step 5, piece e2c)

Worker W-459. Branch `hq/p2-s5-change-manager-sessions`, from `origin/main` at `10efeb1`.

## What I built

- **`src/sds/change_manager/sessions.py` (new).** `Sessions(clock)` is an in-memory store for one
  process, guarded by one `threading.Lock`. The clock gives wall-clock epoch seconds.
  - `begin(token, expires_at)` drops sessions that have ended. It gives None at `MOST` (1,000), or
    when the session would have less than one whole second left. Otherwise it gives a new
    `secrets.token_urlsafe(32)` id. The session holds only the token and its end, which is the
    earlier of `expires_at` and now plus `LONGEST_SECONDS` (12 hours).
  - `token_of`, `seconds_left`, and `end` take any object and give None or do nothing for
    anything that isn't a held id. A session at or past its end is gone, with no leeway.
  - No `repr` holds an id or a token, and nothing in the module logs.
- **`src/sds/change_manager/sign_in_parts.py`.** `SignInParts` gains `callback_path`, the path of
  `change_manager_address`. It's judged as the login service's addresses are, through a shared
  `_judge_path`: a URL path's characters, with no dot segment. It's also refused when it's `/`, one
  of `FIXED_PATHS` (`/health/live`, `/sign-in`, `/sign-out`, `/`), or holds a `%` escape. Each
  refusal names `change_manager_address` and never its value. The fixed paths' constants live here,
  their one home, because the routes module imports this module, so this module can't import it.
- **`src/sds/change_manager/sign_in_routes.py` (new).** These are the plain-`def` routes, as
  choices 3, 4, and 6 describe:
  - `GET /sign-in` gives a 303 with the `__Host-sign-in-state` cookie, whose `Max-Age` is 600. At
    the pending cap, it gives a 503 `sign_in_couldnt_check`.
  - `GET <callback_path>` reads `state` and `code` once each, and passes a repeated one as None. It
    passes the code as None when `error` is present, and never reads `error_description`.
    - Signed in gives a 303 to `/` with `__Host-session`, whose `Max-Age` is the session's seconds
      left.
    - Refused gives a 403 `sign_in_refused`.
    - Couldn't check gives a 503 `sign_in_couldnt_check`.
    - Every outcome clears the state cookie.
  - `POST /sign-out` ends the session, clears the cookie, and gives a 303 to `/`.
  - Each route's answer has `Cache-Control: no-store` and `Referrer-Policy: no-referrer`.
- **`src/sds/change_manager/application.py`.** The function is now
  `change_manager_application(build, *, sign_in_parts, pending, sessions)`. It builds
  `SignIn(sign_in_parts, pending)` and mounts the routes, and it sets `redirect_slashes=False`.
- **`src/sds/change_manager/__init__.py`.** Its "Takes in" and "Gives out" sections now describe
  the sessions and the routes.
- **Tests.** The tests are `test_sessions.py` (new), `test_sign_in_routes.py` (new), and new cases
  in `test_sign_in_parts.py`, `test_rule_20.py`, and `test_rule_23.py`.
  - The conftest gains `inert_change_manager(build)`, `WallClock` (which can step on each
    reading), the `wall_clock`, `sessions`, `parts`, and `change_manager` fixtures, `client_of`,
    and `WrongShape`.
  - `failing_change_manager`'s body uses `inert_change_manager`. The three call sites in
    `test_application.py` use it too, with no assertion changed.
  - `LOADED` gains `sds.change_manager.sessions`.

### Small choices I made

- **A session with less than a whole second left isn't begun.** That keeps a cookie's `Max-Age`
  at one second or more, never 0 or missing.
- **The new session begins before the earlier one ends.** On a signed-in finish, the route
  begins the new session first, then ends the one the cookie named. When no session can begin, the
  answer is the 503, and the person keeps the session they had. A session that runs out between
  `begin` and `seconds_left` is ended, not left without a cookie, and the answer is the 503.
- **A refused or couldn't-check callback ends no session.** The session cookie is Lax, so a link
  from another site could otherwise sign a person out.
- **A `%` in the callback path is refused.** I added this refusal to choice 2's list. Starlette
  matches routes on the path with its escapes undone. A probe confirmed that a route mounted at
  `/signed%2Din/` never answers, and `/sign%2Din` would collide with `/sign-in` after decoding.
- **The 405 for `GET /sign-out` has no `no-store` or `no-referrer` headers.** The router writes
  that 405, not a sign-in route. So does a 404, and so does choice 3's 500.
- **The callback reads the state cookie with `request.cookies.get`.** For a repeated cookie,
  Starlette keeps the last one.
- **A test-only `WrongShape` outbound provokes the `ValueError`.** No input makes the real guard
  raise one, because e2b's request is always well formed.

## Tests and checks

The handoff asks for tests before the code they guard. I ran each new test file and saw it fail
before writing its code.

- `test_sessions.py` failed on collection, because `sds.change_manager.sessions` didn't exist.
- The new cases in `test_sign_in_parts.py` failed on collection, because their imports didn't
  exist. In `test_rule_20.py`, 5 failed and 24 passed.
- `test_sign_in_routes.py`: this file was **not** shown red against missing code. I wrote it
  before the routes, but I first ran it after writing `sign_in_routes.py` and wiring
  `application.py`. That run's 30 failures came from a fault in the test's own `sent_with` helper
  and two wrong expectations, not from missing code. After the fact, I mutated
  `sign_in_routes.py` one behavior at a time and restored it each time. The routes test file
  failed under every mutation:
  - No state-cookie clear: 14 failed.
  - Earlier session not ended: 1 failed.
  - Code read beside `error`: 1 failed.
  - Session cookie not `Secure`: 2 failed.
  - A repeated parameter not refused: 2 failed.
  - No `Cache-Control: no-store`: 1 failed.
  - A session that runs out as it begins left without its end: 1 failed.
- The two tests added after `/code-review`, the earlier session kept at the cap and the session
  that runs out as it begins, failed before their fix. The route-coverage test added then passed
  on its first run. After the fact, a mutation that mounts an extra `/extra` route made it fail.
- The rule 23 routes test was written after the routes. I checked it with a mutation: a route that
  logs `request.url` makes it fail with the code and the state found, and it passes again once the
  route is restored.

`make check` ran with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_459`.

- At the base, `10efeb1`: 7,886 tests collected.
- On `a60b617`: `all checks: passed`, with `tests: passed (7954 tests collected, 7954 passed)`.
- The final run's lines are under [Final check](#final-check).

The rule 23 routes test quiets only the `httpx` logger to `WARNING`, as #96's server error test
does. The test client's own request line holds the query string, and that line is the client's
log, not the server's. The server's access log is e4's.

## Reviews

- **`code-standards risk`:** `high-risk`, matching `auth` on `sessions.py` and `test_sessions.py`.
- **`/code-review` (high):** five findings. I fixed four:
  - **Important, fixed.** A session could be left without a cookie when the clock passed its end
    between `begin` and `seconds_left`. The route now ends it, and a test with a stepping clock
    pins that.
  - **Nit, fixed.** The earlier session was ended before a new one was known to begin. The order
    is reversed, and a test pins it at the cap.
  - **Nit, fixed.** `Sessions.__len__` read without the lock. It takes the lock now.
  - **Nit, fixed.** `FIXED_PATHS` copies the live route's path. A test now asserts that every
    path the application mounts, other than the callback's, is in `FIXED_PATHS`. It reads
    `original_router.routes` from FastAPI's included routers.
  - **Nit, not changed.** Any cross-site link to the callback clears the state cookie. Choice 4
    requires clearing it on every outcome. See [Concerns](#concerns).
- **`vendor-review`:** run in `/tmp/w459-vendor-review.VG5Pm6`. Both seats that ran approved; agy
  is off by configuration. `Review complete: 2 of 2 seats succeeded`.
  - **Claude seat:** approved, with two low findings, both labeled `cited`, not reproduced. Each
    depends on how a browser applies `SameSite=Lax` on cross-site requests, which the test client
    doesn't model.
    - `sign_in_routes.py:70-72`: a cross-site link to the callback clears a pending sign-in's
      state cookie.
    - `sign_in_routes.py:77-79`: sign-out has no form token, so a cross-site POST can clear the
      browser's session cookie, though it can't end the session on the server.
  - **Reproduction attempts,** in `/tmp/w459-vendor-review.VG5Pm6/repro/`:
    - **Finding 1, reproduced on the server side only.**
      `test_junk_state_clears_cookie.py`, run with the repo's pytest, fails with "the junk
      callback cleared the state cookie". That's the behavior choice 4 requires. The cross-site
      half depends on browser `SameSite` handling and isn't reproduced.
    - **Finding 2, `cited`.** The existing `test_sign_out_without_a_session_clears_the_cookie`
      shows the server side: a sign-out with no session cookie still clears the cookie. The
      cross-site half isn't reproduced.
  - **Codex seat:** approved, with no findings.
  - **Dropped findings:** none.

## Files changed

- `src/sds/change_manager/__init__.py`
- `src/sds/change_manager/application.py`
- `src/sds/change_manager/sessions.py` (new)
- `src/sds/change_manager/sign_in_parts.py`
- `src/sds/change_manager/sign_in_routes.py` (new)
- `tests/change_manager/conftest.py`
- `tests/change_manager/test_application.py` (call sites only)
- `tests/change_manager/test_light_settings_and_application.py` (`LOADED` only)
- `tests/change_manager/test_rule_20.py` (new functions)
- `tests/change_manager/test_rule_23.py` (new functions)
- `tests/change_manager/test_sessions.py` (new)
- `tests/change_manager/test_sign_in_parts.py` (new functions)
- `tests/change_manager/test_sign_in_routes.py` (new)
- `docs/superpowers/reports/p2-s5-change-manager-sessions-report.md` (this report)

## Self-review

- **Nothing in the change logs.** It adds no log line, and the rule 23 test captures root logging
  at INFO with two positive controls.
- **No changed or new route catches an exception.**
- **The state-cookie and refusal tests judge the raw `Set-Cookie` headers.** The state, the code,
  the `error_description`, and the token reach no reply or log line. The one exception is the
  start's state cookie and `Location`, which hold the state by design. The handoff exempts only
  the cookie, so I exempt `Location` on the start's reply alone, and the test asserts that the
  state appears in no callback reply.
- **No existing assertion changed.** `test_server_error.py` and `test_rule_23.py`'s existing
  functions are untouched.

## Concerns

- **The state cookie clears on every callback, even a forged one.** Because of choice 4, a
  cross-site link to the callback clears a pending sign-in's state cookie. The cost is that the
  person signs in again, and nothing is exposed. To narrow it, the route could clear the cookie
  only when the query's state equals the cookie's. That's HQ's call.
- **Sign-out has no form token or Origin check.** A cross-site form can clear the browser's
  session cookie, but it can't end the server's session, because the Lax cookie isn't sent. I'd
  raise this for e3, whose pages hold the sign-out form.
- **The added `%` refusal narrows choice 2.** See [Small choices I made](#small-choices-i-made).
- **`begin` departs from choice 5's contract as written.** Choice 5 says `begin` gives None only
  at `MOST`. It also gives None when the session would have less than one whole second left,
  including a token that's already expired, so the cookie's `Max-Age` is never 0 or missing. The
  route answers that None as a 503. HQ can keep this or have the route judge the case.
- **The route-coverage test depends on a FastAPI attribute.** It reads `original_router`, an
  attribute of FastAPI's `_IncludedRouter`. A FastAPI upgrade can break the test, though it can't
  break the code.
- **Sessions live in one process's memory.** A restart signs everyone out, and a second process
  shares nothing. e4 must state that contract, as choice 5 says.
- **Throwaway files remain in `/tmp`, not under one new directory.** Two logs are
  `/tmp/w459-check.log` and `/tmp/w459-vendor-review.VG5Pm6.log`. Two directories are
  `/tmp/w459-vendor-review.VG5Pm6/` and `/tmp/w459-mutations.*/`. The probe script and the routes
  backup I made directly in `/tmp` were deleted.
- **Every standard was covered.** This piece touches no concern that the handoff's Standards
  section leaves out.

## Rules followed

- **Rule 1, no change without a decision:** doesn't apply. This piece is Change Manager's sign-in,
  not work through the flow.
- **Rule 2, SDS acts alone only where something covers the act:** doesn't apply. Change Manager
  takes no action of its own.
- **Rule 5, the flow runs one way:** doesn't apply. No stage is touched.
- **Rule 6, every stage is accounted for:** doesn't apply. No stage record is written.
- **Rule 7, only the client approves:** doesn't apply here. This piece gives the person's signed
  token to a session. Answers go through the instance, which checks the token, in e3.
- **Rule 8, house rules:** doesn't apply.
- **Rule 9, a breaking change never rolled out:** doesn't apply. No release is involved.
- **Rule 11, the record names who acted:** doesn't apply. Nothing writes to the record here, and
  the session holds the person's own token for the instance to judge.
- **Rule 12, an instance holds only its own client's secrets:** met. A session holds only the
  person's login token for their own Change Manager, and nothing else.
- **Rule 20, an instance checks its settings when it starts:** met. `change_manager_address`'s
  path is judged when the parts are built. A path of `/`, a fixed route's path, a dot segment, or
  an escape refuses, naming the setting and never its value (`test_rule_20.py`).
- **Rule 21, work never waits silently:** met as far as it applies. A sign-in waits at most
  `OLDEST_SECONDS`, and a session ends at its token's expiry or `LONGEST_SECONDS`. Starts and
  callbacks are safe to retry: a spent code is refused, never used twice.
- **Rule 23, a secret goes from the store to the thing that uses it:** met. The token and the
  session id travel only in the session store and the `__Host-session` cookie. The code, the
  state, the `error_description`, and the token reach no reply body, other header, or log line
  (`test_rule_23.py`, with positive controls).
- **Rule 24, an exposed secret is dealt with at once:** doesn't apply. No secret is exposed or
  rotated here.
- **Rule 28, SDS only ever adds to the record:** doesn't apply. Nothing writes to the record.
- **Rule 30, everything from outside is checked before it's used:** met.
  - The callback's query is read once for each name, and a repeat is refused.
  - The login service's `error` makes the code none, and its text is never used.
  - The cookies are passed to the sign-in's checks, and `Sessions` takes any object and gives None
    for one it doesn't hold.
- **Rule 31, an approval is proven:** doesn't apply yet. e3 sends the session's token to the
  instance, which proves the person.
- **Rule 32, a setting can only narrow:** met. The callback path's checks only narrow what
  `change_manager_address` allows. `MOST` and `LONGEST_SECONDS` are code constants, and step 6
  decides whether they become settings.
- **Rule 35, the Warden's stop outranks everything:** doesn't apply. Change Manager acts on no
  lane.
- **Rule 36, a rolled-back change is held:** doesn't apply.

## Build qualities

1. **Every fact has one home.**
   - The cookie names, the error codes, and the header set are defined once in `sign_in_routes`.
   - The fixed paths are defined once in `sign_in_parts`, and a test checks them against the
     mounted routes.
   - `CHANGE_MANAGER_BASE` and `CALLBACK_PATH` are derived from `CHANGE_MANAGER_ADDRESS_VALUE`.
   - The one copy is `/health/live` in `FIXED_PATHS`, because `instance/` can't be touched. The
     route-coverage test guards it.
2. **"Couldn't check" is never reported as "fine."** Couldn't check is a 503 with its own closed
   code. The session cap and a session that runs out as it begins are couldn't check too, never a
   303.
3. **One part does one job.** The work is split into the session store, the path judging, the
   routes, and the application wiring.
4. **Parts talk through a stated contract.** The `Sessions` methods, `SignInParts.callback_path`,
   and `change_manager_application`'s keyword arguments are documented and tested.
5. **Tests prove behavior, and they run.** The tests use the raw `Set-Cookie` headers, a clock
   that steps, and threads for the cap. The area holds 454 tests, all passing.
6. **Nothing dead stays.** The application no longer mounts `/health/live` alone, and the old
   wording is gone.
7. **A document says what the code does.** The docstrings of the package, the application, the
   sign-in parts, the sessions, and the routes describe this behavior.
8. **A standard that matters is checked by a machine.** `make check` runs lint, format, types,
   tests, areas, words, and secrets, and all pass.

## Standards followed

- **Code Brain 5 (BLOCK), never log secrets, tokens, or full request bodies:** met. The routes
  log nothing, and the rule 23 test proves that no log line holds the query, a cookie, the code,
  the state, or the token.
- **Code Brain 4 (BLOCK), never silently swallow an exception:** met. The routes catch nothing,
  and a `ValueError` from the exchange reaches `ServerErrorAnswer`, which a test pins.
- **Code Brain 3 (BLOCK), structured JSON logs through `structlog`:** met. This piece adds no log
  line.
- **Code Brain 8 and 9 (WARN), generic error bodies in the one shape, with the request id:** met.
  The 403 and 503 use `error_body` with fixed messages, and refused and couldn't check differ only
  by their closed codes.
- **Code Brain lesson 6, keep the callback's query out of the access log:** carried to e4, as the
  handoff says. The routes write no log line.
- **Road `auth`:** Change Manager is a public PKCE client with no client secret, a departure from
  the road with the model's reason, as the handoff records. The sessions hold only the ID token.
- **Road `secrets-handling`:** met. Every secret-shaped test value is made at run time, and the
  secrets check passed.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** met. Ruff lint, format, and
  types pass through `make check`, and the tests are behavioral, with no skipped test and no
  recorded failure.

## Final check

After the report was committed and `origin/main` merged (no new commits), the local
`make check` on `29e6f84` gave the following lines:

- `tests: passed (7957 tests collected, 7957 passed ...)`
- `lint: passed`, `format: passed`, and `types: passed` (581 Python files)
- `recorded failures: 0 failed`
- `areas: passed (582 files of code)`
- `words: passed (590 files)`
- `secrets: passed (701 files, and 1298 versions of files and 128 commits)`
- `all checks: passed`

CI on PR #97 on commit `29e6f84` (run 47625485915, `make check`, passed in 6m19s) gave the
following lines:

- `tests: passed (7957 tests collected, 7957 passed ...)`
- `recorded failures: 0 failed`
- `areas: passed (582 files of code)`
- `words: passed (590 files)`
- `secrets: passed (701 files, and 1298 versions of files and 129 commits)`
- `all checks: passed`

The base, `10efeb1`, collected 7,886 tests. Later commits change only this report; CI on the
final head is checked after the push.
