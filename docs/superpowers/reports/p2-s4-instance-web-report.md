Outcome: done

# Report: p2-s4-instance-web

Worker W-378. Branch `hq/p2-s4-instance-web`, from `03b2e0a`. PR: https://github.com/AlobarQuest/sds/pull/22.

## Scope

The handoff as written, with one amendment from HQ's answer to my question
(`p2-s4-instance-web-question.md`):

- **Scope amendment (HQ, answer 1: choice A).** `src/sds/record/access.py`'s `let_read_and_add` also
  grants the running part `SELECT` on `public.alembic_version`, and nothing else on it.
  `tests/record/test_rule_26.py` proves that the running part can read the version table and can't
  insert into it or delete from it (42501); the existing test already refused `UPDATE`. Nothing else
  in `src/sds/record/` changed. Ready's tests use the running part's engine, granted through
  `let_read_and_add`.
- **Answer 2.** The factory configures no logging. Output configuration is left to the instance's
  startup (see "Standards followed").

## What I built

A subpackage, `src/sds/instance/web/`, with one file for each job:

- **`application.py`: the factory (ORC-312, cut down).** `web_application(build, engine, sender,
  setup)` builds a FastAPI application from its arguments alone. It reads no setting, configures no
  logging, and starts nothing; there's no server, entry point, or startup. FastAPI's docs and
  schema routes are off. FastAPI's own telemetry is off as well: FastAPI 0.165 reads
  `FASTAPI_OTEL_AUTO_CONFIGURE` in its constructor, and the value the factory gives outranks it.
  The middleware, from the outside in: asgi-correlation-id, `BindRequestId`, `ServerErrorAlarm`,
  and then FastAPI's own handlers.
- **`errors.py`: the error shape (ORC-312).** Every error is
  `{"error": {"code", "message", "request_id"}}`, with a generic message. A refused request (404,
  405, or any `HTTPException`) is coded from a fixed table (`not_found`, `method_not_allowed`), or as
  `http_<status>` for any other status. A 405 keeps its `Allow` header. A 422 is `invalid_request`
  and doesn't repeat the caller's input. An exception's detail is never repeated.
- **`request_ids.py`: the request id (ORC-312).** asgi-correlation-id makes a fresh id for every
  request and returns it in `X-Request-ID`. Its validator refuses every id a caller sends, so no
  request uses an outside value as its id (rule 30). `BindRequestId` binds the id into
  `structlog.contextvars`, so every line logged for the request holds it.
- **`health.py`: health (ORC-044).** These are Infra Brain 217's compose paths, which version 1 used.
  - `/health/live` gives `{"status": "live", "build": <build or null>}`. The `build` key is always
    present, and live never opens the database.
  - `/health/ready` goes through `sds.checks.run_check` and `are_applied`, and gives one of three
    answers:
    - Ready: 200, `{"status": "ready"}`.
    - Not ready: 503, `{"status": "not ready", "reason": ...}`, when the migrations are missing or
      extra.
    - Couldn't check: 503, `{"status": "couldn't check", "reason": "...: <ErrorType>"}`, logged as
      `ready couldn't check`.

    Each answer has its own reason, and the reason never holds the error's message. A health answer
    isn't an error, so it has its own shape rather than the error shape.
- **`server_errors.py`: the server-error alarm (ORC-057).** `ServerErrorAlarm` is plain ASGI
  middleware. It catches what no handler answered and keeps only the type's name. It gives a 500
  with the error shape, logs one `server error` line (method, route template, type, and request
  id), and sends one firing alert through the given `AlertSender`.
  - The key and severity come from the caller's `ServerErrorSetup` (a protocol of this piece's own),
    from the route template, or `unmatched`, and the type name.
  - The send runs after the response, on the alarm's own two threads.
  - A refused or couldn't-send answer, or a raise from the setup or the sender, is logged with its
    reason and never raised.
- **The area's statement** in `src/sds/instance/__init__.py` says what the web application takes in
  and gives out, that it doesn't start or listen, and that its alarm only fires.

**The traceback.** Version 1 registered an `Exception` handler, so Starlette's
`ServerErrorMiddleware` sent the 500, raised the exception again, and uvicorn logged the traceback.
Here the alarm answers the exception itself, inside `ServerErrorMiddleware`, and doesn't raise it
again. So nothing above the alarm receives it, and nothing in this piece writes the traceback. The
log call happens after the `except` block ends, with no `exc_info`. A test using the default
`TestClient` (`raise_server_exceptions=True`) gets the 500 and raises nothing.

**When the response already started** (a streaming route), the status can't change. The alarm
still logs and alerts, and sends nothing more.

### What moved from version 1, and from where (orchestrator `6d63d245`)

- **`api/error_shape.py` `error_body` and `api/schemas/common.py` `ErrorDetail`:** became
  `errors.error_body`. The shape is kept; `recovery`, `current_state`, `current_version`, and
  `DomainError` have no user yet (build quality 6).
- **`main.py` `create_app`:** became `application.web_application`. Its settings, auth, and routers
  are left out, as the handoff asks.
- **`api/health.py`:** became `health.py`. `revision` is now `build` and is an argument, not
  `ORCHESTRATOR_REVISION`. The migrations are read through `are_applied`. Couldn't check is no
  longer folded into one `configuration` reason (ORC-044's note), and it's logged.
- **`api/server_errors.py`:** became `server_errors.py`. Version 1 had one keyed alert per route
  template and type, no request id in the key, and firing only. The changes:
  - The key and severity are the caller's.
  - The sender is `AlertSender`, not `fire_once`.
  - "No token, no send" is gone: the sender is a required argument.
  - The alarm doesn't raise again, so no traceback is written.
- **`tests/api/test_health.py`, `test_server_errors.py`, and `test_api_errors.py`:** their cases that
  fit (body shape, the same body whatever alert-hub does, the template keying the alert, and no
  secret in the body, alert, or log) are rewritten in `tests/instance/web/`.

### Detail rules 52 and 115

- **52 (ADR-0021 and amendments 1-4).** The part about the server alerting on its own unhandled
  exceptions is kept as tests here: `test_rule_21.py` and `test_rule_23.py` (one keyed alert per
  route template and type, no request id in the key, fire-only, no exception text or traceback).
  The two-ledger split and the bridge lanes' outcome alarms belong to later pieces: Watch and report,
  and Change Manager. "An alert-hub outage loses the alert; the log line holds the fact" is a stated
  contract in `server_errors.py`'s docstring.
- **115 (OC-29, OC-59).** This belongs to a later piece: the instance's startup and release. Rule 29
  covers running the migration before the swap, and deploy verification is Release's. Nothing here
  turns a health check off.

## Tests and checks

- **`make check` on `f1ea967` (the last code and test change is `4bb87d1`), locally:** `all checks:
  passed`, in 405 s, with the same counts as on `0ea5de3`.
- **`make check` on `0ea5de3`, locally:** `all checks: passed`. Lint, format, and types passed (201
  Python files). Tests passed, with 2,798 collected and 2,797 passed; the one is the listed recorded
  failure `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`.
  Areas passed (202 files of code), `words` passed (210 files), and `secrets` passed (238 files, 327
  versions of files, and 27 commits).
- **An earlier run on `8426851` failed one test,** `tests/checks/test_make_check.py::test_a_copy_leaves_out_only_the_proofs`.
  I'd written this report into the tree while that run was copying it, so the test saw an untracked
  file appear. Nothing in the code caused it, and the run on `0ea5de3`, with nothing written during
  it, passed.
- **`make check` on `d1c66c0`** (before the review fixes): `all checks: passed`, 2,795 collected and
  2,794 passed.
- **Baseline at `03b2e0a`:** a clean detached worktree under `/tmp/w378-base/tree`, with the same
  test database: `all checks: passed`, 2,714 collected and 2,713 passed.
- **Collected tests:** 2,714 at `03b2e0a` and 2,798 here, 84 more: `tests/instance/web/` has 81
  (`test_errors.py` 10, `test_health.py` 8, `test_rule_21.py` 14, `test_rule_23.py` 49), and
  `tests/record/test_rule_26.py` has 3 more.
- **Time.** The tests check doesn't print its own time, so I timed whole `make check` runs on this
  machine: 353 s at `03b2e0a`, 385 s at `d1c66c0`, and 378 s at `0ea5de3`. Most of the
  difference is the run-to-run noise earlier reports describe (5 min 45 s to 5 min 55 s for the
  same tree). `tests/instance/web` runs in about 0.9 s by itself.
- **CI:** the `make check` job on `f1ea967` (run 46654276472) passed in 8 min 5 s: `all checks:
  passed`, with 2,798 tests collected and 2,797 passed. Run 46651259605 on `0ea5de3` also passed.
  The commit after `f1ea967` changes only this report. `origin/main` hadn't moved past `03b2e0a`
  when I last fetched.
- **`SDS_TEST_DATABASE`** named my local test database `sds_test_hq_w_378`, which I created and left
  in place, as earlier workers did. The baseline worktree under `/tmp/w378-base/` is removed;
  that directory still holds my logs and a script.

### Mutations

I made each mutation on the committed source and ran `tests/instance/web` (81 tests, all passing
unmutated), then restored the file with `git checkout`.

| # | Mutation | Result |
|---|---|---|
| 1 | Couldn't check reported as ready (200, `ready`) | 2 failed: `test_couldnt_check_when_the_database_doesnt_answer`, `test_couldnt_check_when_the_running_part_cant_read_the_migrations` |
| 2 | The exception's text in the body | 28 failed, among them every `test_rule_23_an_exceptions_secret_reaches_no_body_alert_or_log` case |
| 3 | The request id in the key | 31 failed, among them `test_rule_21_the_key_holds_no_request_id` and `test_rule_21_two_requests_failing_the_same_way_send_the_same_key` |
| 4 | A resolved alert sent | 2 failed: `test_rule_21_an_unhandled_error_sends_one_firing_alert`, `test_rule_21_the_alarm_never_sends_a_resolved_alert` |
| 5 | A sender's refused or couldn't-send answer raised to the caller | 3 failed: `test_rule_21_a_sender_that_couldnt_send_still_gives_the_500`, `..._an_alert_hub_that_refused_still_gives_the_500`, `..._the_body_is_the_same_whatever_alert_hub_does` |
| 6 | A raise from the caller's setup raised again | 1 failed: `test_rule_21_a_setup_that_raises_still_gives_the_500` |
| 7 | The exception raised again after the 500 (version 1's way) | 56 failed |

## Rule tests: what each part holds

All of these are in `tests/instance/web/`. Rule tests from other areas are named as such.

- **Rule 21:**
  - An unhandled error sends one firing alert.
  - Two requests failing the same way send the same key.
  - The key holds no request id; the alert's message does.
  - The route template, not the path, keys the alert.
  - An error before any route matched is keyed `unmatched`.
  - The alarm never sends a resolved alert.
  - A request that succeeds sends nothing.
  - A couldn't-send answer, a refused answer, and a setup that raises each still give the 500, and
    the body doesn't change.
  - An error after the response started is still alerted.
  - The alert is sent off the routes' threads.
  - The alert still goes when the 500 can't be sent.

  Left for others: resolving an alert ("how alerts are set up", not settled, ORCH-046); a time limit
  on a request, which is the instance's startup's (server timeouts).
- **Rule 23:**
  - A secret's shape in an exception's message, one test for each shape in
    `sds.record.secret_samples`, on three routes, reaches no body, header, alert, stdout, stderr, or
    `caplog` line, and no traceback is written.
  - The log line names the type and the request id.
  - The body names no type.
  - A secret in a caller's `X-Request-ID` is never used.
  - A refused request's input isn't repeated.
  - Ready's couldn't-check answer and log line hold no part of the database's address (an ordinary
    test in `test_health.py`).

  Left for the instance's startup: configuring the log's output so that stdlib loggers (uvicorn's
  access log records query strings) can't write a secret.
- **Rule 26, the record's part, in `tests/record/test_rule_26.py` (scope amendment):**
  - The running part holds `SELECT` on `public.alembic_version` and nothing else on it.
  - It reads which migrations are applied.
  - It can't insert into or delete from the version table (42501); the existing test covers
    `UPDATE`.
- **Health's three answers** have ordinary tests in `test_health.py`, on the running part's engine:
  - Ready.
  - Not ready with no migration, and with an extra one.
  - Couldn't check when the database doesn't answer, and when the running part can't read the
    migrations.
  - Not ready and couldn't check give different statuses and reasons.

No rule test was left unwritten because it couldn't pass yet.

## Files changed

- `pyproject.toml`, `uv.lock`: `fastapi==0.165.0`, `structlog==26.1.0`, and
  `asgi-correlation-id==5.0.1`; `httpx==0.29.0` in the dev group. Each was checked on PyPI on
  2026-12-01. `uv.lock` pins the transitive dependencies by hash, among them `starlette 1.10.0`,
  `pydantic 2.14.4`, `anyio 4.16.0`, and `opentelemetry-api 1.45.3` (from FastAPI).
- `src/sds/record/access.py`, `tests/record/test_rule_26.py`: the scope amendment.
- `src/sds/instance/__init__.py`: the area's statement.
- `src/sds/instance/web/`: `__init__.py`, `application.py`, `errors.py`, `health.py`,
  `request_ids.py`, and `server_errors.py`.
- `tests/instance/web/`: `conftest.py`, `test_errors.py`, `test_health.py`, `test_rule_21.py`, and
  `test_rule_23.py`.
- This report. (My question file became HQ's `p2-s4-instance-web-question-answered.md`, which I left untracked.)

## Self-review

`/code-review` (high) on `main...HEAD` raised six findings. I fixed three in `8426851`:

1. **The alert send shared the routes' thread pool.** During an error burst while alert-hub was
   slow, the sends could take every thread and stall `/health/live`. It now runs on the alarm's own
   two-thread executor, with the request's context copied in, so its log lines keep the request id.
   A test checks the thread's name.
2. **A refusal's code came from Python's status phrase,** which changes between Python versions (422
   in 3.13). Codes now come from a fixed table, or are `http_<status>`.
3. **If sending the 500 raised, the alert was skipped.** The alert now runs in a `finally` block,
   and a test covers it.

The other three are under "Concerns".

A second `/code-review` (high) on `d1c66c0..HEAD` covered the fix commit, and found five nits and
nothing important. Before it ran, I'd done two things in `4bb87d1`:
- A test now proves that when the 500 can't be sent, the error raised on is the send's own. It isn't
  chained to the application's exception (`__context__` and `__cause__` are `None`) and holds none
  of its text.
- The alarm's docstring now says that a failing request waits for its alert, that a failed 500 send
  is raised on, and that the alarm runs on asyncio's loop.

The five nits are under "Concerns".

`code-standards risk --repo . --json`, run against `origin/main` (its default base), gave
`{"high_risk": false, "matches": []}` for the whole branch, the grant and the lockfile included. So
no vendor review was needed.

Small choices the model left open:
- The subpackage is named `web`, and the factory `web_application`.
- Live's status is `live`.
- Health's answers aren't in the error shape.
- The alarm's thread count is 2.
- A method outside the standard set is named `another method` in the log and alert (rule 30).
- The 500's body doesn't name the exception's type (road standard 8).
- A server error writes two lines, not one: `server error` when it happens, and then `server error
  alerted` or `server error not alerted` after the send. The handoff asks for one log line; I read
  that as one line for the error itself. The second line records what came of the alert, so a
  person can find an alert that never arrived.
- The rule tests sit in `tests/instance/web/`, not `tests/instance/`, because `tests/instance/`
  already holds the work alarm's `test_rule_21.py` and `test_rule_23.py`. `tests/modules/alert_hub/`
  is the precedent. The recorded-failures name pattern (`tests/<area>/test_rule_<n>.py`) doesn't
  match a nested path, so a test here couldn't go on that list. None needs to.

## Concerns

- **Rule tests weren't written before the alarm's code.** I wrote `server_errors.py` before
  `test_rule_21.py` and `test_rule_23.py`, which goes against the handoff's order. The mutations
  show that the tests guard the code, but the order wasn't kept.
- **I lost the review fixes once.** My first mutation pass restored files with `git checkout` while
  the fixes weren't staged, which put the files back to the last commit. I reapplied the fixes,
  staged them, and ran the mutations and tests again. The numbers in this report are from that
  second pass.
- **The grant runs only when `let_read_and_add` runs.** The record's docstring says that's after each
  migration. A record migrated before this change gets the grant only when its owner next runs
  `let_read_and_add`. The instance's startup has to run it, or ready answers couldn't check
  (`ProgrammingError`), which a test covers.
- **Ready has no time limit of its own.** `open_engine` (the record's) sets no connect or statement
  timeout, so a database that accepts the connection and never answers holds a route thread. That
  belongs to the record's engine or the instance's startup.
- **FastAPI reads environment variables in its constructor.** In 0.165 these are
  `FASTAPI_OTEL_AUTO_CONFIGURE` and, for telemetry, `OTEL_INSTRUMENTATION_HTTP_KNOWN_METHODS`.
  FastAPI also depends on `opentelemetry-api`. The factory turns every telemetry switch off, so
  neither variable changes what the application does, and a test checks that. structlog reads
  `NO_COLOR` and `FORCE_COLOR` at import, which affect only console colors.
- **Starlette deprecates `httpx` for `TestClient`** and asks for `httpx2`, with a
  `StarletteDeprecationWarning` on every run. The handoff named `httpx==0.29.0`, and `httpx2` would
  be a dependency outside the list, so I kept `httpx`.
- **A 5xx raised as an `HTTPException` isn't alarmed.** A route that raises
  `HTTPException(500)` is answered by the refusal handler: no server-error line and no alert. No
  route does that today. A 204 or 304 raised the same way would get a JSON body.
- **A failed send while streaming is alerted as a server error.** If the server raised on a send
  after the client left, the alarm would read it as one. Uvicorn isn't in this piece, so I couldn't
  check its behavior.
- **asgi-correlation-id logs a stdlib warning** ("Generated new request ID (...)") for each request
  that sends `X-Request-ID`. It names only the new id. Startup's log configuration decides whether
  it's kept.
- **The record's test fixtures are borrowed by path.** `tests/instance/web/conftest.py` loads
  `server`, `database`, and `new_database` from `tests/record/conftest.py`, so they keep one home,
  but one area's tests reach into another's conftest. A shared test home for the database fixtures
  would be cleaner; that's a choice for HQ.
- **The alarm's executor** is made once for each application and is never shut down. Its two
  threads start only when an alert is sent, and they aren't daemon threads. So at exit, a send
  blocked on a slow alert-hub delays the process by up to the sender's timeout for each alert in
  the queue. Shutting it down belongs to the instance's startup and its shutdown, which this piece
  doesn't have.
- **The alarm is asyncio-only** (`asyncio.get_running_loop()`). Under anyio's trio backend the
  alert would fail in its `finally` block. `anyio.to_thread.run_sync` with a `CapacityLimiter`
  would work on both, but `anyio` isn't a declared dependency, so I didn't import it directly.
- **Starlette is imported directly** in `src` (`starlette.types`, `starlette.exceptions`) and in the
  tests. It's pinned by hash in `uv.lock` through FastAPI and asgi-correlation-id, but it isn't in
  `pyproject.toml`'s list. Declaring it would add a dependency outside the handoff's list.
- **Refusals other than 404 and 405** are coded `http_<status>` (for example, `http_401`), and the
  message is still Python's phrase for the status, which is free text that changes between Python
  versions. No route gives another refusal today. The first route that does can widen the code
  table.
- **Two test nits from the second review:** the thread test unpacks exactly two thread names, so a
  sender that retried would fail it on unpacking rather than on the assertion. `unused_engine` is
  shared by the applications that one test builds, which is harmless while it's never opened.
- **HQ renamed my question file to `p2-s4-instance-web-question-answered.md`** in this worktree's reports
  directory, untracked. I left it alone.

## Rules followed

- **5** (the flow runs one way): doesn't apply. This piece moves no work.
- **6** (every stage is accounted for): doesn't apply. No stage runs here.
- **21** (work never waits silently): an unhandled error is raised as one firing alert. The key is a
  function of the route and type alone, so a repeat is one open alert, and a send can run again
  without harm. Tested in `test_rule_21.py`.
- **25** (a module acts only on what its piece of work names): the alarm calls the alert sender's one
  action, `send`, with one alert, and deletes nothing.
- **30** (outside input is checked): a caller's request id is never used, a method outside the
  standard set isn't repeated, a refused request's input isn't repeated, and the alert-hub reply is
  checked by the sender.
- **9** (a change that breaks the app never successfully rolled out): ready gives not ready or
  couldn't check, never ready, when the migrations don't match. That's what Release can gate on
  later.
- **36** (a rolled-back change is held): doesn't apply.
- **11** (the record names who acted): doesn't apply. Nothing here adds to the record.
- **28** (SDS only adds to the record): the web application only reads. The running part can read
  the version table and can't change it (`test_rule_26.py`).
- **19** (a member's app can't reach its instance): doesn't apply. No route takes a member's app's
  call; there's no listener yet.
- **23** (a secret never appears in a log): only an exception's type name leaves the alarm, no
  traceback is written, and ready names an error's type. Tested in `test_rule_23.py` and
  `test_health.py`.
- **26** (each part has only the access its job needs): ready runs on the running part's engine.
  The one new grant is `SELECT` on the version table (the scope amendment), with its test.
- **14** (instances differ only in settings and secrets): the factory takes arguments and reads no
  setting. FastAPI's environment-driven telemetry is off.
- **15** (an instance is created by one repeatable process): doesn't apply.
- **33** (everything an instance runs is pinned): the four new dependencies are pinned with `==`, and
  `uv.lock` pins every transitive one by hash.
- **35** (the Warden's stop outranks everything): the alarm reports and doesn't act, so it never
  reads the stop, as with the work alarm.

Build qualities:
- **1:** the made-up host, token, and reply stay in the instance's conftest, the unused engine is
  one fixture, and the database fixtures are the record's own. The one exception is the
  cross-area load (see "Concerns").
- **2:** ready gives three answers through `run_check`.
- **3:** one file for each job.
- **6:** no docs routes, no settings, no unused version 1 helpers.
- **4:** the alert setup is a stated protocol (`ServerErrorSetup`), and the error shape and health
  answers are checked by tests.
- **5:** 84 new tests, all collected and run in `make check`, with seven mutations that each fail at
  least one.
- **7:** the area's statement and each file's docstring say what the code does.
- **8:** doesn't apply. No new standard needs a check here.

## Standards followed

- **`error-logging` 3 (BLOCK), JSON to stdout in production:** left to the instance's startup, as HQ
  confirmed (answer 2). Choosing JSON or console output needs a setting, and the configuration is
  process-wide. The factory configures no logging.
- **`error-logging` lesson 6** (stdlib through `ProcessorFormatter`, `httpx` and `httpcore` at
  WARNING, a `caplog` test): left to startup for the same reason. `httpx` is only the test client
  here.
- **4 (BLOCK), no silent swallow:** each `except` in the alarm, health, and errors says inline why it
  isn't a swallow, and each one logs or answers.
- **5 (BLOCK), no secrets in logs:** only type names, route templates, keys, and the sender's
  screened reasons are logged. Tested.
- **6 (WARN):** `structlog.get_logger()`, no `print()`.
- **7 (WARN), exceptions logged with context:** the request id, method, route, and type, never the
  text or the traceback. Rule 23 outranks a full `logger.exception`.
- **8 (WARN), a generic message to the caller:** the 500, refusal, and 422 messages are generic.
- **9 (WARN), a request id on every request and log line:** asgi-correlation-id with
  `structlog.contextvars`. Tested, including on the alert thread's lines.
- **10 (INFO):** structlog only.
- **`notifications` road:** one alert to alert-hub with a stable key, with no time or counter; the
  sender refuses one that looks like either. `status: resolved` isn't sent.
- **Code Brain 68:** ready asks one question for each answer (`applied is True`, `applied is False`),
  and refuses anything else as couldn't check.
- **Infra Brain 217:** the compose paths `/health/live` and `/health/ready`, which version 1 used,
  because the image and deployment shape aren't decided.
- **Infra Brain 591, 592, and 593:** no token in any file. The `secrets` check passed, and the secret
  tests build their shapes at run time from `sds.record.secret_samples`.
- **`linting-formatting`, `ci-gate`, and `testing-strategy`:** `make check` with Ruff, Pyright,
  pytest, areas, words, and secrets. No suppression comments were added.
- **Not applicable:** Infra Brain 218, 212, and 1032, as the handoff says.
- **A concern the section doesn't cover:** thread use for blocking sends inside an ASGI application.
  I followed the code review's finding; see "Self-review".
