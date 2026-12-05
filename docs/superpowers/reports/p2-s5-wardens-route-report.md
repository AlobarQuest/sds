Outcome: done

# Report: the Warden's act route, its first act the close (p2-s5-wardens-route)

Worker W-451, branch `hq/p2-s5-wardens-route`, base `b3040fa` (`origin/main` didn't move during the work).

## What I built

- **`src/sds/instance/web/wardens_paths.py`** (new): `wardens_paths(checker, credential, record, clock) -> APIRouter`. One
  route, `POST /closes`, body `{"work": ...}`, given to `close_the_work` as a `CloseArrival(work, token, at)`. It refuses to
  build unless `type(credential) is ChangeManagerCredential`. The docstring says a hold's lift and a retry have no route, and
  why. Log lines: `Warden's path credential refused` (`path`, `why`) and `Warden's path answered` (`path`, `taken`,
  `refusal`).
- **`src/sds/instance/web/arriving.py`** (new): the one home for the steps both routers take, moved from `client_paths.py`
  unchanged in behavior: `CREDENTIAL_HEADER`, `BEARER`, `STATUSES`, `NO_FIELDS`, `NO_TOKEN`, `NO_TIME`, `OpenedCall` (the web
  `Arrival`, renamed), `opened(credential, prefix)` and `arrived(credential, prefix)` (the dependencies, now built from a
  credential), `only`, `given`, `ready`, `reply(prefix, path, answer)`, and the private `_opened`, `_credential_refusal`,
  `_bearer`, `_fields_of`, `_once_each`, and `_RepeatedNameError` (it moves with `_once_each`; the handoff's list left it out).
  The shared names lost their leading underscore because two modules import them.
- **`client_paths.py`**: keeps its routes and path-only helpers; passes the prefix `client path`, so its log texts are
  unchanged ("client path answered", "client path credential refused", and its own "client path read" and others). The
  docstring says there are four paths, all opened by Change Manager's credential, and where each lives; the order of checks
  now points at `arriving`.
- **`application.py`**: `web_application` takes a required keyword `wardens_checker: ChecksALogin` and mounts
  `wardens_paths(wardens_checker, credential, record, clock)` after the client's paths, inside the same middleware
  (`BindRequestId`). The docstring names the four paths and which checker guards which.

## Tests and checks

| Check | Result |
|---|---|
| Tests first: `tests/instance/web/wardens_paths/` committed in `87fae10` before any code | Red for the right reason: `ModuleNotFoundError` for `wardens_paths`, and `web_application() got an unexpected keyword argument 'wardens_checker'` |
| `pytest tests/instance/web` after the code | 388 passed (313 before, 75 new) |
| The swap: checkers swapped by hand in `application.py`, then restored | 6 of 7 tests in `wardens_paths/test_another_audience_or_login.py` failed; restored and green |
| `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_451 make check` on `97f7f4d`'s tree | `all checks: passed`; lint, format, types, areas, `words: passed (552 files)`, secrets, secret files passed; `tests: passed (7253 tests collected, 7253 passed)`; `recorded failures: 0 failed` |
| `code-standards risk` | `high-risk` (auth: the two new test files; secrets: `test_the_credential_and_the_token.py`) |
| `/code-review` (high) | One finding: the words check refused "carries" in `wardens_paths.py`'s docstring. Reworded to "takes"; the rerun passed. No other finding |
| `vendor-review` (review directory `/tmp/vendor-review-_lvq62c7`) | `Review complete: 2 of 2 seats succeeded; agy off by configuration`. Claude: approve; Codex: approve; 0 findings, 0 dropped. Approved |

Collected tests: 7,178 at the base, 7,253 here (75 new, all in `tests/instance/web/wardens_paths/`). The final `make check`
after committing this report is in the PR's description and CI.

The new tests, against the handoff's list:

- D-131 A: `test_d131_a_the_clients_token_is_refused_on_the_wardens_path_for_its_audience`: 400 `LOGIN_REFUSED`, no
  `Closed`; `close_the_work` with the same token gives the reason `its login was refused: it wasn't made for the one audience
  this check accepts` (`NOT_FOR_THIS_AUDIENCE`), which stays off the wire.
- D-128 B over A: `test_d128_b_the_wardens_login_on_the_clients_audience_is_refused_on_the_wardens_path`.
- A good Warden's token closes, names the Warden (`Actor(WARDEN, <the Warden's login>)`): the real checker in
  `test_another_audience_or_login.py`; one `Closed` and nothing else in `test_rule_7.py`; the Warden the token names in
  `test_rule_11.py`.
- The client's paths refusing a good Warden's token. Already present (in `client_paths/test_another_audience_or_login.py` and
  `client_paths/reading/test_another_audience_or_login.py`): the Warden's view with the client's login, both audiences, the
  client's audience with the Warden's login, and no login. Missing, and added in `wardens_paths/test_another_audience_or_login.py`:
  the Warden's own token (the Warden's view and the Warden's login together), on `/answers`, `/requests`, and `/record`.
- Wiring: the Warden's token closes on `/closes` and is refused on `/answers`; the client's token answers on `/answers` and is
  refused on `/closes`. Proven to fail when swapped.
- Credential missing, more than one, blank, space around, or wrong: 403, body never read, checker never asked
  (`test_rule_30.py`, with the client paths' `WatchesTheBody`). No one bearer token: refused as the login's, body never read.
- Bodies that aren't one JSON object, repeat a name, hold another field, lack `work`, or give a number: `NOT_A_REQUEST` after
  the token check (checker asked once); the same bodies with an unknown token give `LOGIN_REFUSED`.
- Rule 23: 11 cases plus a server error's alert; the reply, headers, alerts, stdout, stderr, and log records never hold the
  credential, the token, or the work's name.
- Already closed, cancelled, and didn't come to the Warden: 400 `CANT_CLOSE`; couldn't check: 503; an unknown work: 400
  `NO_SUCH_WORK`; the builder refuses a subclass, another kind, and `None` as the credential.

## Files changed

- `src/sds/instance/web/arriving.py` (new), `src/sds/instance/web/wardens_paths.py` (new),
  `src/sds/instance/web/client_paths.py`, `src/sds/instance/web/application.py`.
- `tests/instance/web/conftest.py`: `path_inputs` gains `wardens_checker`, with a `wardens_checker` fixture that refuses every
  token; the docstring names the Warden's path.
- New: `tests/instance/web/wardens_paths/{conftest.py, test_the_close_route.py, test_the_credential_and_the_token.py,
  test_another_audience_or_login.py, test_rule_7.py, test_rule_11.py, test_rule_23.py, test_rule_30.py}`.
- `tests/instance/web/client_paths/conftest.py` needed no change: `application_with` and the read fixture take
  `path_inputs | changes`, which already holds `wardens_checker`. No test imported a moved name, so there are no import-path
  edits. No existing test assertion changed.
- This report.

## Self-review

- The client's paths behave as before: every existing test under `tests/instance/web/` passes unedited, and the log event
  texts are built from the prefix `client path` into the same strings.
- The Warden's route reads its body only after the credential and one bearer token, and `close_the_work` checks the token
  before any field. A body with a field other than `work` gives `work=None`, which `close_the_work` refuses as
  `NOT_A_REQUEST` after its token check.
- Small choices the model left open: the module name `arriving`; `OpenedCall` for the web arrival; `opened` and `arrived`
  built once for each router, not for each route; the Warden's "credential refused" line keeps `why` (it comes from the
  shared step, and holds no value); `wardens_paths` takes the record as `sds.orchestrator.record.Record`, the narrowest kind
  `close_the_work` needs; the Warden's tests live in `tests/instance/web/wardens_paths/`, and their conftest takes the client
  paths' fixtures as they are, by import, as the existing D-128 tests take the identity area's.

## Concerns

- `src/sds/instance/web/__init__.py`'s docstring names "the error shape, request ids, health, and the server-error alarm",
  and not the client's paths or the Warden's. That was already so at the base. The handoff let me touch only its exports, so I
  left it; it's a build quality 7 follow-up.
- Whether the Warden's and the client's audiences or logins may be equal (#87 follow-up 6): left out, as the handoff says. Nothing
  here checks it. If the settings named one audience and one login for both, one token would open both routers.
- `client_paths.py`'s own log lines ("client path members unread", "client path read", and others) stay as literals rather
  than built from `PREFIX`, to keep the diff to what the move needed. They're that module's alone, so there's no second copy.
- Neither checker nor the credential is wired into the instance's start yet (the store's wiring piece).

## Rules followed

- **1 (no change without a decision):** the close adds no approval or directive; `test_rule_7.py` shows the only entry
  added is a `Closed`.
- **2 (SDS acts alone only where something covers it):** doesn't apply: the route acts only on the Warden's proven call.
- **5 (the flow runs one way):** the close ends the work at Propose; it returns nothing to Decide (from `close_the_work`,
  unchanged).
- **6 (every stage accounted for):** unchanged: `close_the_work` adds no "nothing was needed" lines, as its own tests show.
- **7 (only the client approves):** `test_rule_7.py`: a close adds one `Closed` and nothing else; a refused close adds nothing.
- **8 (house rules):** doesn't apply: the route sets none.
- **11 (the record names who acted):** `test_rule_11.py`: the `Closed` names the Warden the checker names; the credential
  never acts. The real-checker test shows the actor is the Warden's login.
- **12 (an instance holds only its own client's secrets):** doesn't apply: no secret is held or read.
- **14 (instances differ only in settings and secrets):** the Warden's checker is an input built from settings, not code per
  instance.
- **15 (one repeatable process):** doesn't apply: nothing is created.
- **19 (a member's app can't reach its instance):** doesn't apply: the path is for Change Manager's credential only.
- **21 (work never waits silently):** a checker that couldn't check is 503 and adds nothing; a retry is safe, because a
  second close is refused as `CANT_CLOSE` with no new effect.
- **23 (a secret never in a log, a command line, or the record):** `test_rule_23.py`: across 11 cases and a server error, no
  reply, header, alert, or log line holds the credential, the token, or the work's name.
- **24 (an exposed secret):** doesn't apply: nothing here learns of an exposure.
- **26 (only the access its job needs):** the Warden's router gets the Warden's checker, the credential, the record, and the
  clock, and not the client's members or checker.
- **28 (SDS only adds to the record):** the route only adds, through `close_the_work`.
- **30 (everything from outside is checked first):** `test_rule_30.py`: the credential, then the token, then the body; a
  refused credential or no token never reads the body.
- **31 (an approval is proven):** doesn't apply: no approval is made.
- **33 (everything pinned):** no dependency added; `uv.lock` untouched.
- **35 (the Warden's stop):** unchanged: `close_the_work` adds only a record entry, and the stop's handling is the
  orchestrator's.

## Build qualities

1. **One home:** the shared steps live only in `arriving.py`; both routers import them, and each passes its own prefix.
2. **Couldn't check isn't fine:** 503 for couldn't check, from the one `STATUSES` mapping.
3. **One part, one job:** `wardens_paths.py` is the route; `arriving.py` is the shared steps; `client_paths.py` is its
   routes and its path-only helpers.
4. **Stated contracts, checked:** `web_application` requires both checkers, with no defaults; the swap test checks each
   goes to its own router.
5. **Tests prove behavior, and run:** 75 new tests run in `make check`; the swap was shown to fail.
6. **Nothing dead:** the moved helpers are gone from `client_paths.py`; nothing in the new module is unused.
7. **Documents say what the code does:** `client_paths.py`'s, `application.py`'s, and the web conftest's docstrings name the
   four paths; `__init__.py`'s gap is under concerns.
8. **Standards checked by machine:** lint, format, types, words, areas, and secrets passed in `make check`.

## Standards followed

- **Code Brain 3 (structured logs):** the route logs through `arriving`'s `structlog` logger, as the client's paths did.
- **Code Brain 4 (no silent swallow):** the moved `except` blocks keep their inline justifications, and each becomes an
  answer by name.
- **Code Brain 5 (no secrets in logs):** the route's lines hold only `path`, `why`, `taken`, and `refusal`; `test_rule_23.py`
  checks it.
- **Code Brain 8 (generic answer to the caller):** the reply holds only `taken` and the `Refusal` member's name; the audience
  reason is shown only through `close_the_work` in the test, never on the wire.
- **Code Brain 9 (request id on every line):** the router is mounted inside `BindRequestId`, as the client's paths are.
- **Road `auth`:** both checkers check tokens from the one login service (Alobar ID in Phase 2); the tests use the made-up
  service in `tests/identity_and_secrets/conftest.py`.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff, the type check, and pytest pass in `make check`; no
  suppression comment was added.
