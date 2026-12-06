Outcome: done

# Report: a server error's answer without an alarm, for Change Manager (step 5, piece e2c0)

Branch `hq/p2-s5-server-error-answer`, from `af9d9bf`. `origin/main` was still `af9d9bf` when I merged it before
the final push.

## What I built

- **`src/sds/instance/web/server_error_answer.py` (new): `ServerErrorAnswer(app, *, after=None)`.** Plain ASGI
  middleware. For an `http` scope, it answers an exception the wrapped application raises and never raises it on:
  one `"server error"` log line with `method`, `route`, and `error_type`, then a 500 with
  `error_body(INTERNAL_ERROR, INTERNAL_MESSAGE)` when the response hasn't started. Only the type's name is kept, and
  the rest is handled outside the `except` block. `after`, when given, is awaited in a `finally` after the 500's
  send. If the send fails, its own error goes on unchained after `after` ran. A non-`http` scope passes straight
  through. `ServerError`, `UNMATCHED`, `METHODS`, `OTHER_METHOD`, `_method`, and `_route` moved here.
- **`src/sds/instance/web/server_errors.py`: `ServerErrorAlarm` composes the core.** Its constructor stays
  `(app, sender, setup)`, positional. It builds `ServerErrorAnswer(app, after=self._alert_apart)` and its
  `__call__` awaits that. `ServerErrorSetup`, `ALERT_THREADS`, the threads, `alert`, its log lines, and the alert's
  key, title, and message are unchanged. It keeps no copy of what moved. Neither class subclasses the other.
- **`src/sds/change_manager/application.py`:** mounts `ServerErrorAnswer` with no `after`, added before
  `BindRequestId`. From the outside in: a fresh request id, the id bound into the log's context, the server error's
  answer, then FastAPI's handlers.
- **Docstrings (choice 7):** `change_manager/application.py`'s module docstring, `change_manager/__init__.py`'s
  "Gives out", `instance/web/__init__.py`'s first line, and `server_errors.py`'s module and class docstrings.
  `instance/__init__.py` stays true, so I left it.

## Tests and checks

### Red before green

- `tests/change_manager/test_server_error.py` (2 of 3) and the new function in `tests/change_manager/test_rule_23.py`
  (7 cases) failed per test before the mount, each by the test client raising
  `tests.change_manager.conftest.Failing`. The `HEAVY` edit passed at the base, as HQ found.
- `tests/instance/web/test_server_error_answer.py` and `tests/instance/web/test_rule_23.py` failed at collection
  with `ModuleNotFoundError: No module named 'sds.instance.web.server_error_answer'`, not per test, because the
  module didn't exist yet.
- After the core and the alarm's rebuild, every instance web test passed, including the unchanged
  `test_rule_21.py`, `test_rule_23.py`, and both paths' `test_rule_23.py`. Change Manager's stayed red until the
  mount.

### `make check`, locally

`make check` on `6960dcb` plus this report's first commit, with `SDS_TEST_DATABASE` naming my local database
`sds_test_hq_w_458`, which I created and left in place, as earlier workers did:

- `tests: passed (7886 tests collected, 7886 passed: ...)`; the base had 7,834, so this adds 52.
- `recorded failures: 0 failed`
- `areas: passed (578 files of code)`
- `words: passed (586 files)`
- `secrets: passed (696 files, and 1285 versions of files and 128 commits)`
- `lint`, `format`, and `types`: `passed (577 Python files)`
- `all checks: passed`

### CI

PR [#96](https://github.com/AlobarQuest/sds/pull/96), `make check` job on `7d28d94` (run `47621173948`), passed
in 8m52s. From its log:

- `tests: passed (7886 tests collected, 7886 passed: ...)`
- `recorded failures: 0 failed`
- `areas: passed (578 files of code)`
- `words: passed (586 files)`
- `secrets: passed (696 files, and 1286 versions of files and 130 commits)`
- `all checks: passed`

The commit that adds these lines changes only this report; its CI run is the one the PR shows last.

### Reviews

- `code-standards risk --repo .`: `normal`, so no vendor review ran.
- `/code-review` (medium) on `main...HEAD` gave four nits:
  - **`after` raising would replace the send's error.** Fixed in the docstring: `after` must raise nothing. The
    alarm's `alert` raises nothing. It's a stated contract nothing checks; see Concerns.
  - **`ServerErrorAlarm` has no `.app` attribute.** Nothing in `src/` or `tests/` reads it; Starlette doesn't
    need it. No change.
  - **The `server error` line's logger name is `sds.instance.web.server_error_answer`.** Nothing configures
    structlog or filters by logger name (`grep structlog.configure` finds nothing), and the default renderer
    doesn't print the name. No change.
  - **`NoAlertHub` in the instance's rule 23 test is a stand-in.** Its docstring now says it fills
    `everything_written`'s alerts argument; the answer alone has no sender to wire.
- I then folded in three test fixes: one `answer_only_application` and one `Failing` in
  `tests/instance/web/conftest.py`, a positive control on the single `server error` line, and the core's cases
  run with no `after` and with a recording one.

## Files changed

- `src/sds/instance/web/server_error_answer.py` (new)
- `src/sds/instance/web/server_errors.py`
- `src/sds/instance/web/__init__.py` (first line)
- `src/sds/change_manager/application.py`
- `src/sds/change_manager/__init__.py` ("Gives out")
- `tests/instance/web/test_server_error_answer.py` (new)
- `tests/change_manager/test_server_error.py` (new)
- `tests/instance/web/test_rule_23.py` (one new function, a helper class, imports, one docstring sentence)
- `tests/change_manager/test_rule_23.py` (one new function, imports, one docstring sentence)
- `tests/instance/web/conftest.py` (added `answer_only_application`, and a docstring sentence)
- `tests/change_manager/conftest.py` (added `failing_change_manager`, imports `Failing`, and a docstring sentence)
- `tests/change_manager/test_light_settings_and_application.py` (`HEAVY` gains `sds.modules` and `sqlalchemy`;
  its docstring names them)
- `docs/superpowers/reports/p2-s5-server-error-answer-report.md` (this report)

## Self-review

- **The alarm's behavior is kept.** The alarm's old body is now the core's, line for line: the same `watched`
  send, the same `except` that keeps only the type's name, the same log call, and the same `try` and `finally`
  around the 500. The only difference is that the `finally` awaits `after`, which for the alarm is the same
  `_alert_apart`. Every rule 21 and rule 23 test passes unchanged.
- **The core is light.** It imports the standard library, `structlog`, `asgi_correlation_id`, FastAPI, Starlette,
  and `sds.instance.web.errors`. `test_light_settings_and_application.py` loads `sds.change_manager.application`,
  which mounts it, and `HEAVY` asserts that neither `sds.modules`, `sqlalchemy`, nor `sds.record` loads.
- **Change Manager's positive control.** The rule 23 case asserts the single `server error` line holds the type's
  name and the request id, so its "nowhere" assertions can't pass on empty captures.

### Small choices

- `_method` and `_route` stay private in the core: the alarm no longer needs them, and nothing else does.
- The core's field holding the wrapped application is `app`; the alarm's field holding the core is `_answer`.
- **Change Manager's secret-shape case lives in `tests/change_manager/test_rule_23.py`, not in
  `test_server_error.py`.** The handoff allows either. `test_server_error.py` holds the shape, the log line, and
  "live logs no server error".
- **That rule 23 case quiets the `httpx` logger to `WARNING`.** It sets
  `caplog.set_level(logging.WARNING, logger="httpx")`, because the test client's own request line names the URL it
  sent, query included. That line is the caller's log, not the application's; Change Manager's server logs are e4's
  (Code Brain lesson 6). Every other logger is captured at `DEBUG`. This departs from the letter of "no `caplog`
  line", so I name it here.
- I added a sentence to the module docstrings of both `test_rule_23.py` files and both conftests so each says what
  the file holds. No function or fixture they held changed.

## Concerns

- **"`after` must raise nothing" is a stated contract nothing checks.** Choice 2 is build-as-written: `after` is
  awaited in a bare `finally`. The alarm's `alert` catches and logs everything, so its `after` raises nothing today
  unless the executor itself fails, as before this change. A guard, such as logging a raising `after` by type, would
  be a later piece's choice.
- **The `httpx` client log** in tests: see the preceding small choices.
- **No standard was missing** for this piece's concerns.

## Rules followed

- **1** (no change without a decision): doesn't apply; this piece decides nothing and writes nothing to the record.
- **2** (SDS acts alone only where covered): doesn't apply; the answer acts on no work.
- **7** (only the client approves): doesn't apply; no approval passes through here.
- **8** (house rules): doesn't apply; no house rule is read or set.
- **31** (an approval is proven): doesn't apply; no approval is recorded.
- **4** (one front door): unchanged; the instance's Intake path is still behind the same alarm.
- **5** (the flow runs one way): doesn't apply; no stage moves.
- **6** (every stage is accounted for): doesn't apply; no stage's record is written.
- **21** (work never waits silently): the instance's alarm still alerts on every server error, from the core's
  `after`, after the 500 and whether or not the send succeeded. `tests/instance/web/test_rule_21.py` passes
  unchanged. Change Manager's server error is logged, not alerted, as the handoff sets out; its alert is queued.
- **25** (a module acts only on what its work names): the alarm's call to alert-hub is unchanged and sends one
  alert for the one error; the core calls no module.
- **30** (everything from outside is checked): the method is named only from the closed `METHODS` set, else
  `OTHER_METHOD`; the route is the matched template, never the path. The caller's `X-Request-ID` is still refused.
  Tested in `test_an_unmatched_route_and_another_method_are_named_by_the_closed_words`.
- **9** (a change that breaks the app never rolled out): every existing test passes with no assertion changed but
  the pre-authorized `HEAVY` edit.
- **36** (a rolled-back change is held): doesn't apply; nothing is rolled back.
- **11** (the record names who acted): doesn't apply; nothing is recorded.
- **28** (SDS only adds to the record): doesn't apply; nothing touches the record.
- **19** (a member's app can't reach its instance): unchanged; Change Manager reaches no new place.
- **23** (a secret never appears in a log): the core keeps only the exception type's name and never raises the
  exception on, so no traceback is written. Proven by the instance's new rule 23 function (each secret shape, three
  routes, no alarm) and Change Manager's (each secret shape in the exception text, query, `Authorization` header,
  and cookie: none in the reply, stdout, stderr, or `caplog`, and no `Traceback`), each with a positive control.
- **24** (an exposed secret is dealt with at once): doesn't apply; no secret is exposed or rotated.
- **26** (each part has only the access its job needs): Change Manager's answer has no alert sender and imports no
  module, the record, or SQLAlchemy (`HEAVY`).
- **14** (instances differ only in settings and secrets): no setting or per-instance code; the core is shared.
- **15** (one repeatable process creates an instance): doesn't apply.
- **33** (everything is pinned): no dependency was added; `pyproject.toml` and `uv.lock` are untouched.
- **35** (the Warden's stop outranks everything): doesn't apply; the answer acts on no lane.

## Build qualities

1. **Every fact has one home:** `ServerError`, the method and route words, and the readers live only in
   `server_error_answer.py`; `server_errors.py` imports them. In the tests, one `Failing`, one set of failing
   routes, and one `answer_only_application` in `tests/instance/web/conftest.py`.
2. **"Couldn't check" is never "fine":** the answer gives a 500, never a 200; the local run had
   `SDS_TEST_DATABASE` set so `tests` answered `passed`, not `couldn't check`.
3. **One part does one job:** the core answers and logs (107 lines); the alarm adds the alert.
4. **Parts talk through a stated contract:** `after` takes a `ServerError` and must raise nothing. The type is
   checked by `make check`'s type check; the no-raise part isn't checked (see Concerns).
5. **Tests prove behavior, and they run:** 52 new collected tests, each shown red first, all green.
6. **Nothing dead stays:** the alarm's copies of the moved names and readers are gone.
7. **A document says what the code does:** the choice 7 docstrings are rewritten; `instance/__init__.py` stays
   true.
8. **A standard that matters is checked by a machine:** the lightness is checked by `HEAVY`; rule 23 by its tests.

## Standards followed

- **Code Brain 5 (BLOCK), never log secrets:** the line holds the method from a closed set, the route template,
  the type's name, and the request id; never the path, query, headers, or exception text. Tested with every secret
  shape.
- **Code Brain 4 (BLOCK), never swallow an exception:** the `except` keeps the type's name and logs it, with the
  "Not swallowed" comment.
- **Code Brain 3 (BLOCK), structured logs to stdout through structlog:** the core logs through `structlog`, as the
  alarm did.
- **Code Brain 8 (WARN), a generic message to the client:** the 500 is the one error shape with
  `INTERNAL_MESSAGE`, naming no type.
- **Code Brain 9 (WARN), the request id in the log and the body:** the mount order puts the id in both; tested in
  `test_server_error.py` and the rule 23 functions.
- **Code Brain lesson 6 (httpx and uvicorn access logs):** not this piece's; e4 carries it. The test-side `httpx`
  quieting is noted under Small choices.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** `make check` runs lint, format, types, and tests
  and ends with `all checks: passed`; no suppression comment was added.
