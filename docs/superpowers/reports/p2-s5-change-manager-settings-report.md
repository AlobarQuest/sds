Outcome: done

# Report: Change Manager's settings and application skeleton (step 5, piece e2a)

Worker W-455. Branch `hq/p2-s5-change-manager-settings`, from `origin/main` at `57ee2c0`. `origin/main` hadn't
moved when I last fetched, so there was nothing to merge.

## What I built

- **Change Manager's settings** in `src/sds/change_manager/settings.py` (choice 1):
  - `CHANGE_MANAGER_SETTINGS` holds `LOGIN_SERVICE`, `PUBLISHED_KEYS`, and `CHANGE_MANAGER`, imported from
    `login_settings.py`, plus a new `HttpsAddress`, `CHANGE_MANAGER_ADDRESS` (`change_manager_address`). Its meaning
    is "Change Manager's own address: where the login service sends the person back after they sign in."
  - No `login`, no client secret, and no instance address.
- **Read when it starts** (choice 2). `read_change_managers_settings(path)` returns
  `read_settings(path, Declarations(CHANGE_MANAGER_SETTINGS))`. There's no second reader. Refusals are
  `SettingsRefusedError`, from the instance's reader, unchanged.
- **The application skeleton** in `src/sds/change_manager/application.py` (choice 3):
  - `change_manager_application(build)` builds a FastAPI app with docs, ReDoc, and schema off, and with
    `TELEMETRY_OFF`.
  - It uses the instance's error handlers (`errors.py`) and its request id middleware (`request_ids.py`), in the
    same order as the instance.
  - It has one route, `GET /health/live`. It reads no environment variable or setting, configures no logging, and
    starts nothing.
- **One home for the shared parts** (choice 4). The new module is `src/sds/instance/web/every_application.py`. It
  imports only FastAPI and holds `TELEMETRY_OFF` and `live_routes(build)`, which returns the `/health` router with
  `/live` on it and keeps the blank-build `ValueError`. `health.py` now builds its router with `live_routes(build)` and
  adds `/ready` to it, so the routes, their order, and the 405 `Allow: GET` reply don't change. `application.py`
  imports `TELEMETRY_OFF` and no longer defines it.
- **The area's statement** (choice 6). `src/sds/change_manager/__init__.py` gains two additions:
  - Takes in: the configuration file's path.
  - Gives out: the settings, checked, or a refusal that names each bad one, and whether the process is live and
    which build it runs.

  e1b's text and the D-132 sentence are unchanged.

## Tests and checks

I wrote the tests first and saw them fail:

- With no `settings.py`, the conftest failed to import (`ModuleNotFoundError: No module named
  'sds.change_manager.settings'`).
- With `settings.py` but no `application.py`, `test_application.py` failed to collect, and the light-import test
  failed (`1 failed, 188 passed`).

New test files under `tests/change_manager/`:

| File | Tests | What it proves |
|---|---|---|
| `test_rule_20.py` | 20 | Each of the four settings missing, of the wrong kind, and out of limit refuses and is named. So do `login`, `client_secret`, and another undeclared name. Every bad setting is named at once. No refusal holds a marker made at run time. |
| `test_rule_32.py` | 7 | A missing file, a directory, and a file that isn't UTF-8 each refuse. `change_manager_address` refuses `http://`, a user, a port, and a fragment, each next to a good twin that reads. |
| `test_settings.py` | 4 | The tuple holds exactly four settings, three of them the `login_settings` objects (`is`), and no `login`. Values read as written. |
| `test_application.py` | 12 | `/health/live` answers with a build and with `None`. A build that isn't a name refuses. Every reply gets a fresh request id, and a request id the caller sends is refused. An unknown path and a 405 give the one error shape. `/docs`, `/redoc`, `/openapi.json`, and `/health/ready` give 404. |
| `test_light_settings_and_application.py` | 1 | In a fresh interpreter, importing both modules loads none of `sds.record`, `sds.decide`, `sds.orchestrator.conveyor`, `sds.instance.web.client_paths`, or `sds.instance.web.health`. It also asserts that both modules loaded. |

`tests/change_manager/conftest.py` gains `CHANGE_MANAGER_ADDRESS_VALUE`, `good_setting_lines()`, a
`settings_file` fixture, three imports, and a docstring sentence. No fixture it already held changed.

**`make check` at the base**, on a clean copy of `57ee2c0` under `/tmp/w455/base`, with `SDS_TEST_DATABASE` naming my
database `sds_test_hq_w_455`:

```
tests: passed (7459 tests collected, 7459 passed: ...)
recorded failures: 0 failed
areas: passed (557 files of code)
words: passed (565 files)
all checks: passed
```

**`make check` on the branch**, with the same database:

```
lint: passed (564 Python files)
format: passed (564 Python files)
types: passed (564 Python files)
tests: passed (7503 tests collected, 7503 passed: ...)
recorded failures: 0 failed
areas: passed (565 files of code)
words: passed (573 files)
secrets: passed (679 files, and 1239 versions of files and 122 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

That's 44 more tests than the base (20 + 7 + 4 + 12 + 1). The instance's web tests still collect and pass at the
same counts (`test_health.py` 8, `test_errors.py` 10, `test_rule_21.py` 14), and no file under `tests/instance/`
changed. The final local run, after the report's first commit, gave the same lines, except that `secrets` read
`680 files, and 1241 versions of files and 123 commits`. A value that differs from a refused one only by losing the
defect, with the marker kept, reads as good, so each out-of-limit case refuses for its stated defect.

**CI on PR #93** (run `47595144799`, `make check` passed in 7m16s), from the job log:

```
tests: passed (7503 tests collected, 7503 passed: ...)
recorded failures: 0 failed
areas: passed (565 files of code)
words: passed (573 files)
secrets: passed (680 files, and 1241 versions of files and 124 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

**Reviews:**

- `code-standards risk`: `normal`, so I didn't run `vendor-review`.
- `/code-review` (medium) found no correctness bugs and two nits:
  1. The skeleton has no server-error alarm. That's deliberate (choice 3). I added a sentence to the factory's
     docstring that says so and why.
  2. The light-import list could name more modules, such as `sqlalchemy` and `sds.modules.alert_hub`. I kept the
     list HQ named in choice 5. See the concerns.

## Files changed

- `src/sds/change_manager/settings.py` (new)
- `src/sds/change_manager/application.py` (new)
- `src/sds/change_manager/__init__.py` (docstring only)
- `src/sds/instance/web/every_application.py` (new)
- `src/sds/instance/web/health.py` (the live route moved out; the docstring points to its new home)
- `src/sds/instance/web/application.py` (`TELEMETRY_OFF` is imported, not defined)
- `tests/change_manager/conftest.py` (additions only)
- `tests/change_manager/test_rule_20.py`, `test_rule_32.py`, `test_settings.py`, `test_application.py`, and
  `test_light_settings_and_application.py` (new)
- This report

## Self-review

- Every fact has one home. The three login settings are imported, not redeclared. `TELEMETRY_OFF` and the live
  route have one home, which the instance and Change Manager both use.
- The move changes no behavior. `health_routes` still raises the same `ValueError` for a blank build, because
  `live_routes` raises it. `/ready` sits on the same router as before.
- I dropped a planned test that listed the application's route paths. FastAPI's included routers don't expose
  `.path` this way (`_IncludedRouter`). The 404 tests for docs, schema, and ready cover the same promise.
- Small choices the model leaves open:
  - The light module is named `every_application.py`.
  - The reader is named `read_change_managers_settings`, and the tuple `CHANGE_MANAGER_SETTINGS`.
  - The application test asserts the 404 body exactly, including the message `Not Found`.

## Concerns

- **No shaped 500.** The skeleton has no catch-all handler. In the instance, the server-error alarm gives an
  unhandled error the error shape. Here an unhandled exception would get Starlette's plain-text 500. The one
  route can't raise today. The piece that adds the alarm (or e2c's routes) needs to give a 500 the error shape.
- **The light-import list.** Choice 5's list doesn't name `sqlalchemy`, `sds.modules.alert_hub`,
  `sds.instance.web.server_errors`, or `sds.intake`. Today none of them loads. Adding a module to that list is
  cheap if HQ wants Change Manager's image held to a smaller set.
- **Test database.** `make check` needs `SDS_TEST_DATABASE` for a `passed` answer. I created the local database
  `sds_test_hq_w_455` and left it in place, as earlier workers did.
- **Standards coverage.** The handoff's standards cover everything this piece touches.

## Rules followed

- **Rule 1, rule 2, rule 7, rule 8, and rule 31 (Decide):** Don't apply. This piece makes no change to work,
  records no approval, and sets no directive. Rule 31's subject check stays the instance's, which is why
  Change Manager declares no `login`.
- **Rule 5 (the flow runs one way):** Doesn't apply. Nothing here moves work between stages.
- **Rule 6 (every stage is accounted for):** Doesn't apply. Nothing here writes a stage's record.
- **Rule 9 (a breaking change never rolled out):** The existing instance health and error tests pass unchanged after
  the move, with the same counts.
- **Rule 11 (the record names who acted):** Doesn't apply. Nothing here writes to the record.
- **Rule 12 (an instance holds only its own client's secrets):** Change Manager declares no secret.
- **Rule 20 (check settings at start, refuse and name):** `read_change_managers_settings` refuses through
  `SettingsRefusedError`, naming each bad setting. `test_rule_20.py` proves this for every declared setting and for
  undeclared ones.
- **Rule 21 (work never waits silently):** Doesn't apply. Nothing here waits on anything.
- **Rule 23 (a secret never appears in a log or the record):** No secret is declared or logged. Refusals never
  repeat a value, as the run-time markers in `test_rule_20.py` prove.
- **Rule 24 (an exposed secret is dealt with at once):** Doesn't apply. Nothing here holds a secret.
- **Rule 28 (SDS only adds to the record):** Doesn't apply. Nothing here touches the record.
- **Rule 30 (check what arrives from outside):** The configuration file is checked before any value is used. The
  application refuses a caller's request id and makes its own.
- **Rule 32 (a setting only narrows; unreadable refuses):** `change_manager_address` is an `HttpsAddress`, which
  narrows to `https://` with a host and no user, port, query, or fragment. An unreadable file refuses.
  `test_rule_32.py` proves both.
- **Rule 35 (the Warden's stop outranks everything):** Doesn't apply. No setting here acts, so none can override the
  stop.
- **Rule 36 (a rolled-back change is held):** Doesn't apply. Nothing here rolls anything back.

## Build qualities

1. **Every fact has one home:** The login settings are imported, not copied. The live route and `TELEMETRY_OFF`
   have one module, and both apps use it.
2. **Couldn't check isn't fine:** The reader's refusal for an unreadable file is kept, and no default fills in a
   missing setting.
3. **One part does one job:** Settings, the application, and the shared web parts are three small modules.
4. **Stated contracts, checked:** The area's docstring states what it takes in and gives out. Tests check the
   declarations, the refusals, and the routes.
5. **Tests prove behavior and run:** All 44 new tests run in `make check`. There are no skips or recorded failures.
6. **Nothing dead stays:** The old definitions in `health.py` and `application.py` were removed, not left beside the
   imports. The `Final` and `TelemetryConfig` imports that became unused were removed.
7. **Documents say what the code does:** The `health.py`, `application.py` (Change Manager's), and `__init__.py`
   docstrings match the code.
8. **Standards checked by a machine:** The light import, the absence of docs routes, and the refusal shape each
   have a test.

## Standards followed

- **Code Brain 5 (no secrets in logs):** Nothing is logged. Refusals name the setting, never the value, as tested
  with run-time markers.
- **Code Brain 4 (don't swallow exceptions):** No `try` was added. Refusals come from `read_settings`.
- **Code Brain 3 (structured JSON logs):** No log line was added. The factory configures no logging.
- **Code Brain 8 (generic error answers in one shape):** It uses the instance's `errors.py` handlers. Tests check the
  404 and 405 shapes. The missing shaped 500 is listed under concerns.
- **Code Brain 9 (a request id on every request):** It uses `request_ids.py`. A test checks that every reply has a
  fresh id and that a caller's id is refused.
- **Infra Brain 217 (`/health/live`):** The route is at `/health/live`. Readiness is left out, as choice 3 says.
- **The `auth` road:** No client secret is declared. Change Manager's departure from the road (a public client) is
  e2b's to state.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint, format, and types pass. `make check`
  is the gate, and the tests are behavior tests with no skips.
