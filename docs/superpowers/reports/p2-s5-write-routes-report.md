Outcome: done

# Report: the instance's routes for adding an answer and adding a request (p2-s5-write-routes, W-444)

Branch `hq/p2-s5-write-routes`, from `origin/main` at `365f1d5`. `origin/main` was still at `365f1d5` when I
pushed, so the merge before the push brought in nothing.

## What I built

- **Change Manager's credential check:** `src/sds/identity_and_secrets/change_manager_credential.py`,
  `ChangeManagerCredential`.
  - It takes one fingerprint, or an old and a new one. The limit is `MOST_FOR_ONE_ACTOR`, imported
    from `machine_callers`, so the fact has one home.
  - It refuses a list that's empty, holds anything but a `Fingerprint`, repeats one, or holds three.
  - `opens(presented)` answers `True` or `False` only. It's `True` only for a `SecretValue` whose
    fingerprint is listed. Every listed fingerprint is compared with `hmac.compare_digest`, with no
    early exit.
  - It never gives an `Actor`. It doesn't touch `MACHINE_CALLERS`, `ActorKind`, or rule 11's lists.
- **The client's paths:** `src/sds/instance/web/client_paths.py`, `client_paths(...)`. It gives one
  `APIRouter` with two `POST` routes, each a plain `def` handler:
  - `POST /answers` takes `work`, `number`, `fingerprint` (as `sha256:<hex>`), `answer` (`approve`
    or `refuse`), and `reason` (optional), and calls `add_an_answer`.
  - `POST /requests` takes `name`, `text`, and `member`, and calls `add_a_request` with the
    client's members.
- **Headers:** `X-Change-Manager-Credential` holds Change Manager's credential, and
  `Authorization: Bearer <token>` holds the login token. The scheme is read in any case. Each value
  is wrapped in `SecretValue` at once.
- **Order:** an async FastAPI dependency (`arrived`) runs the checks in this order. The handlers
  declare no body model, because FastAPI reads and parses a declared body before any dependency
  runs.
  1. **The credential.** A missing header, more than one, a blank one, or a wrong one is a 403 in
     the app's error shape (`code: http_403`), raised before anything else is looked at. One log
     line names the path and the reason (`missing`, `more than one`, `blank`, or `wrong`), never the
     value.
  2. **The bearer token.** Exactly one `Authorization: Bearer` header with a non-blank value is
     required. Anything else is refused as `LOGIN_REFUSED`, and the body isn't read.
  3. **The body.** It's read whole and parsed as JSON. A body that isn't one JSON object, names a
     field twice, or holds a field the path doesn't take arrives with no fields. The path function
     then refuses it as `NOT_AN_ANSWER` or `NOT_A_REQUEST`, after its own token check. A value of
     the wrong type goes to the path function as it arrived, and the path refuses it by name. Only
     `fingerprint` and `answer` are converted, and only when they're well formed.
- **Statuses:**
  - Stored: 200, `{"taken": "stored"}`.
  - Refused: 400, `{"taken": "refused", "refusal": "<Refusal member's name>"}`.
  - Couldn't check: 503, `{"taken": "couldn't check"}`.
  - Credential refused: 403, in the error shape.

  No reply holds a reason, the token, or what arrived. One log line names the path, the answer
  (`taken`), and the refusal.
- **The time and who acted:** `at` comes from the `clock` input, never from the body. A clock that
  gives no time with a zone is the instance's fault, so the answer is couldn't check (503), not a
  refusal. Who acted is the person the login checker names. The body can't name anyone, because a field such as `by` is
  refused.
- **Members:** members that raise are turned into `Unread`, naming the error's type only, so the
  answer is couldn't check (503), not a 500. A log line names the error's type.
- **The factory:** `web_application` takes five new keyword-only inputs, each required with no
  default: `checker` (`ChecksALogin`), `credential` (`ChangeManagerCredential`), `record`
  (`Record`), `members` (`Callable[[], object]`, giving a `Portfolio` or `Unread`), and `clock`
  (`Callable[[], datetime]`). It mounts the router with one `include_router` line. `client_paths`
  refuses a `credential` that isn't a `ChangeManagerCredential`, so no other object can mount the
  paths unchecked.
- **Docstrings:** the area statements in `instance/__init__.py` and
  `identity_and_secrets/__init__.py` say what each now takes in and gives out.
  `identity_and_secrets/__init__.py` exports nothing: it was a docstring only, like every other
  area's.

### How an unproven caller's body is bounded (choice 4)

It's never read. A caller without the credential gets 403 before anything asks for the body. A
caller with the credential but no bearer token is refused before the body is read too. A test wraps
the application in plain ASGI that counts each `receive` call. It proves zero reads for a missing,
blank, space-around, and wrong credential, each with a non-JSON body and an oversized one
(8 × `REQUEST_TEXT_BYTES`), and for a repeated credential header with a `{}` body. It also proves zero reads for a missing or non-bearer `Authorization`.

I added no cap for a caller the credential opens. The only size facts are `KEY_TEXT_BYTES` and
`REQUEST_TEXT_BYTES`. A whole-body cap needs JSON's escape overhead, a factor of six that lives only
in a comment in `intake/keeping.py`, plus the field names. Writing it would mean a new number, which
choice 4 rules out. The path functions hold each field to its cap. The concerns section has more.

## Tests and checks run

- **`make check` (local, on `4f3db64`, the last code commit):** `all checks: passed`.
  - That's 6,608 at `365f1d5`, plus 173 new.
  - `recorded failures: 0 failed`
  - `areas: passed (491 files of code)`
  - `words: passed (499 files)`
  - lint, format, and types: passed (490 Python files); secrets and secret files: passed.
  - `tests: passed (6781 tests collected, 6781 passed …)`
- **CI on the PR** (PR #82, run 47527543212, job `make check`: pass, on `4f3db64` merged into
  `365f1d5`). From the log:
  - `tests: passed (6781 tests collected, 6781 passed: …)`
  - `recorded failures: 0 failed`
  - `areas: passed (491 files of code)`
  - `words: passed (499 files)`
  - `all checks: passed`

  This commit, which adds these lines to the report, runs CI again on the PR.
- **New tests**, all in `tests/instance/web/client_paths/`. They run on the PostgreSQL test database
  `sds_test_hq_w_444` where the record is needed, with a fake login checker and the real credential
  check, unless a file says otherwise.
  - `test_add_an_answer.py` (32):
    - Stored, naming the checker's person and the clock's time.
    - A resend is stored and adds no row.
    - Each refusal the route can reach: `NO_SUCH_WORK`, `NOT_THE_VERSION`, `CANT_ANSWER`,
      `NOT_AN_ANSWER` (wrong types, a bad fingerprint form, a bad answer, an extra field, a body that
      isn't one JSON object, repeated names), `CANT_BE_KEPT`, `A_SECRET`, `ANOTHER_ANSWER`, and
      `LOGIN_REFUSED`.
    - Couldn't check from the checker, and from a record that can't be read.
    - The log line's content.
    - A clock that gives no time with a zone, or no time, is couldn't check (503) on both paths.
  - `test_add_a_request.py` (22):
    - Stored, naming the person, the portfolio's client, and the member.
    - A resend adds no row.
    - Each refusal the route can reach: `NOT_A_MEMBER`, `A_FACTS_NAME`, `NOT_A_REQUEST`,
      `CANT_BE_KEPT`, `A_SECRET`, `ANOTHER_REQUEST`, `ANOTHER_WORK`, and a body that isn't an object.
    - Couldn't check from the checker, from `Unread` members, and from members that raise. These
      give a 503, no alert, and a log line naming the type.
  - `test_the_credential_and_the_token.py` (67):
    - A missing, blank, space-around, or wrong credential gets 403 with a non-JSON or an oversized
      body, and a repeated credential header gets 403 with a `{}` body. The body is never read, and
      the checker is never asked.
    - The refusal's log line holds neither value.
    - The old credential opens the paths.
    - A missing, empty, scheme-only, double-spaced, `Basic`, or scheme-less `Authorization`, or two
      of them, is refused as `LOGIN_REFUSED`, and the body isn't read.
    - The scheme is read in any case.
    - The token is checked once, by the path, before the body.
    - Unit tests of the check itself.
  - `test_another_audience_or_login.py` (9): D-128, with the real `LoginTokenChecker` and the
    made-up login service. The right token is stored on both paths. A token for the Warden's
    system-wide view, for both audiences, for the Warden's login, or with no `sub` is refused as
    `LOGIN_REFUSED` on each path, and adds nothing.
  - Rule tests (43): `test_rule_11.py`, `test_rule_23.py`, `test_rule_28.py`, `test_rule_30.py`,
    and `test_rule_31.py`. The rules section covers them.
- **`/code-review` (high):** 5 nits. I fixed two: a log line naming the error type when the members
  can't be read, and `STATUSES` frozen in a `MappingProxyType`. The other three are in the concerns
  section: the body cap, the members read before the token check, and the reuse of
  `MOST_FOR_ONE_ACTOR`.
- **`code-standards risk`:** `high-risk`. It matched the secrets rules
  (`identity_and_secrets/__init__.py`, `change_manager_credential.py`) and the auth and secrets
  rules on the new tests.
- **`vendor-review`** (directory `/private/tmp/w444-vendor-review.if7uLN/review`):
  `Review complete: 2 of 2 seats succeeded; agy off by configuration`.
  - Claude: `needs-attention`, with 2 low findings.
  - Codex: `approve`, with 0 findings.
  - Dropped: 0.

  It did not approve outright: Claude's seat kept two low findings. Both **reproduced**, with
  `<dir>/repro/test_repro.py` run against the working tree through the repository's conftests as
  pytest plugins:
  1. `a 5 MB body was read for a caller whose token is refused`: once the credential opens and a
     bearer value is present, the body is read before the path refuses the token.
  2. `the members were read before the token was checked`.

  Both follow from the handoff's constraints, and the concerns section explains each. I didn't fix
  either.

## Files changed

- New: `src/sds/identity_and_secrets/change_manager_credential.py`,
  `src/sds/instance/web/client_paths.py`.
- Changed:
  - `src/sds/instance/web/application.py`: the inputs, the docstring, and one `include_router`.
  - `src/sds/instance/__init__.py`: the docstring.
  - `src/sds/identity_and_secrets/__init__.py`: the docstring.
- New tests: `tests/instance/web/client_paths/` (`conftest.py` and the 9 test files named in the
  preceding section).
- **Fixture-construction changes** forced by choice 6. No assertion changed.
  - `tests/instance/web/conftest.py`: new fixtures `credential_text`, `credential`, `checker` (a
    checker that refuses every token), `record` (in memory), `members` (`Unread`), `clock`, and
    `path_inputs`. `application`, `client_with`, and `ready_client` now pass `**path_inputs` to the
    factory.
  - `tests/instance/web/test_errors.py:75-78`
    (`test_an_environment_variable_cant_turn_on_fastapis_telemetry`): takes `path_inputs` and passes
    `**path_inputs`. HQ approved this change in its answer.
  - `tests/instance/web/test_errors.py:85-89` (`test_a_build_that_names_nothing_is_refused`): the
    same. The call stays inside `pytest.raises(ValueError, match="a build is a name")`, and the
    build check still raises first, because `client_paths` is built after `health_routes`.
- `docs/superpowers/reports/p2-s5-write-routes-question-answered.md`: HQ's file, committed as it was
  left in the worktree, recording the question and its answer. Earlier pieces committed theirs the
  same way (for example, `p2-s4-login-settings-question-answered.md` on `main`). `docs/superpowers/reports/
  p2-s5-write-routes-report.md`: this report.

## Self-review

- The credential refusal is decided before any body read. The handler has no body parameter, and
  FastAPI reads a declared body before dependencies (`fastapi/routing.py`, 0.165.0, lines 468-528).
  The `receive`-counting test proves it.
- The token is checked once, by the path function. The route checks only that one bearer value is
  present.
- No reply carries `reason`. The 403 is the generic error shape. Rule 23's test searches every
  response, header, alert, stdout, stderr, and log record for both secrets across 12 cases,
  including a record and members whose errors hold both secrets. Two more cases send a server
  error's alert, and assert that it was sent and holds neither secret.
- Choice 6: every new input is keyword-only and required. A wrong credential object is refused when
  the application is built.
- I wrote the route tests before `client_paths.py`, and ran them red: the factory took no such
  inputs. I wrote `change_manager_credential.py` before its own unit tests, in the same session; they
  run in `test_the_credential_and_the_token.py`.

## Concerns

1. **No whole-body cap for a caller the credential opens** (reproduced by vendor-review). Such a
   caller's body is read into memory whole, before the path function checks the token. Only a holder
   of Change Manager's credential can reach this. Choice 4 forbids a cap that isn't derived from the
   existing constants, and none can be derived without a new number. I recommend the wiring piece
   that adds the server set a request-size limit there, or that HQ name a body-size constant.
2. **A request's members are read before its token is checked** (reproduced). `add_a_request` takes
   the members as a value, so the route calls `members()` before the path checks the token. Nothing
   of the members reaches the caller. Changing that needs `add_a_request` to take a callable, and
   that file is outside this piece. I flagged it in `client_paths.py`'s docstring.
3. **`MOST_FOR_ONE_ACTOR` is reused for the credential's old-and-new limit.** Choice 1 says "as
   `MachineCallers` allows". Build quality 1 puts the fact in one home, so I imported it rather than
   writing 2 again. The constant's name speaks of an actor, though the credential is none. A shared
   name for "the old and the new during a change" would read better, but it's a change to
   `machine_callers.py`, which is outside this piece.
4. **The couldn't-check log line holds no reason,** as choice 5 directs. A couldn't check from the
   login checker or the record is visible only as `taken="couldn't check"` on the path. The
   members' case has its own type-only line. Diagnosing the others needs the reason. I recommend HQ
   allow the reason in the log: it's built to hold no secret, and it's scrubbed of the token.
5. **The new tests sit in a sub-directory,** `tests/instance/web/client_paths/`, which HQ accepted.
   The credential check's unit tests are there too, not under `tests/identity_and_secrets/`, because
   the handoff lists only new test files under `tests/instance/web/`.
6. **Still open from sds #29:** follow-up 2 (a key cache for the login check) and follow-up 3 (a
   token lifetime cap). The checker fetches the keys on every call, so each call that reaches the
   path costs one outbound fetch.
7. **Standards with nothing to apply here:** the `auth` road (paved: Alobar ID, OIDC) has no rule
   for a shared-credential header. `api-conventions` is unpaved, so the paths, statuses, and field
   names are this piece's choices, listed in the preceding sections.

## Rules followed

- **1** (no change without a decision): not built here. These paths store an answer or a request;
  no change runs from them.
- **2** (SDS acts alone only where something covers it): not built here. The paths act only for a
  proven client login, and SDS doesn't act alone on them.
- **7** (only the client approves the client's work): not built here as new logic.
  `add_an_answer` and `sds.decide.answering` enforce it, unchanged. The paths refuse the Warden's
  login (D-128), as `test_another_audience_or_login.py` proves.
- **8** (house rules): not built here. No house rule applies to these paths.
- **31** (an approval is proven): the stored answer names the person the real checker names, and
  carries the fingerprint computed from the stored version. An answer to another fingerprint isn't
  stored. `test_rule_31.py` proves both. The credential never stands in for who approved.
- **4** (one front door): requests enter only through `add_a_request` (Intake's "someone asked"
  door). The route adds no other way in.
- **5** (the flow runs one way): the paths add an `Answered` or a `Requested` through the existing
  functions, and move nothing back. `add_an_answer` keeps an answer after Decide's line with no
  effect.
- **6** (every stage is accounted for): unchanged. The paths add entries only through the stage
  functions that keep that account.
- **21** (work never waits silently; a retry is safe): a resend is stored again and adds no row, on
  both paths. A couldn't check is its own status (503), so a caller can retry.
- **30** (everything from outside is checked before use): the credential comes first, then the
  bearer token, then the body. Each field is checked by the path, and a field the path doesn't take
  is refused, not dropped. The time comes from the instance's clock, and the member's client comes
  from the portfolio. `test_rule_30.py` proves the order and these points.
- **11** (the record names who acted): the person the checker names. A body field that names anyone
  is refused. `test_rule_11.py` proves both.
- **28** (SDS only adds to the record): a refused call, a couldn't-check call, and a call without
  the credential add no row, and a resend adds none. `test_rule_28.py` proves each on PostgreSQL.
  The paths only call `add`.
- **12** (an instance holds only its own client's secrets): not built here. Placing the credential
  and its fingerprints is the wiring piece's (D-126). The check holds fingerprints, never values.
- **19** (a member's app can't reach its instance): not built here. The paths are for Change
  Manager, which runs outside the instance. They open no way in for a member's app.
- **23** (a secret never appears in a log or the record): neither secret is logged, echoed, or
  stored. A token or credential found in a field is refused as `A_SECRET`. `test_rule_23.py` proves
  it across 12 cases, and for a server error's alert on each path: a clock that raises with both
  secrets in its message gives one alert, which holds neither.
- **24** (an exposed secret is dealt with at once): not built here. Rotation of the credential is
  the wiring piece's. The check takes an old and a new fingerprint, so a rotation has room.
- **26** (each part has only the access its job needs): the paths need no new access. They use the
  record through the running part's existing read-and-add grant, and the checker's existing outbound
  permit. No rule-26 test was needed.
- **14** (instances differ only in settings and secrets): not built here. Nothing is client-specific
  in code. The inputs come from the factory.
- **15** (one repeatable creation process): not built here. It's the instance's creation, not
  touched.
- **33** (everything is pinned): not built here. No dependency was added.
- **35** (the Warden's stop outranks everything): not built here. The paths store an answer or a
  request and act on nothing. The stop governs the conveyor that acts on them.

## Build qualities

1. **One home for each fact:** the credential limit is imported from `machine_callers`, the
   refusals are `Refusal`'s names, and the caps stay in the path functions. The header names and
   paths are constants in `client_paths.py`.
2. **Couldn't check is never reported as fine:** it's a 503 with its own `taken` value, distinct
   from 200 and 400. Members that raise give a 503, not a 500, and a clock with no zone gives a 503,
   not the caller's refusal.
3. **One part does one job:** the credential check is one small class, and the routes are one
   module.
4. **Parts talk through a stated contract:** the router calls the path functions' typed arrivals.
   The factory's inputs are typed protocols (`ChecksALogin`, `Record`).
5. **Tests prove behavior, and they run:** 173 new tests, run in `make check` on PostgreSQL.
6. **Nothing dead stays:** I removed a `callable` check that the types made unreachable.
7. **Documents say what the code does:** both area statements, the factory's docstring, and the
   router's module docstring were updated.
8. **A standard that matters is checked by a machine:** the ordering and secret rules are enforced by
   tests in `make check`.

## Standards followed

- **Code Brain 5 (BLOCK), never log secrets:** neither header is logged or echoed. The credential
  refusal logs only the reason by name, and rule 23's test checks every output.
- **Code Brain 4 (BLOCK), never swallow an exception:** each `except` turns the error into a named
  answer (blank credential, no token, no fields, `Unread`), with a "Not swallowed" comment, as the
  repository does.
- **Code Brain 3 (BLOCK), structured logs:** the code uses the app's structlog logger.
- **Code Brain 8 (WARN), generic errors to the caller:** the reply holds only the answer and the
  refusal's name, and the 403 is the generic error shape.
- **Code Brain 9 (WARN), the request id on every line:** the existing `BindRequestId` middleware
  adds it, and a test asserts `request_id=` on the path's log line.
- **Code Brain 7 (WARN), context on errors:** the log lines name the path, the answer, the refusal,
  or the error's type. Choice 5 limits the couldn't-check line; concern 4 covers it.
- **Code Brain lesson 6, credentials in headers:** both secrets ride in headers, never in a URL or
  the body. A secret found in the body is refused.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`
  (`~/Developer/code-standards/STANDARDS.md`):** ruff and pyright pass, `make check` passes, and
  the new behavior has tests. I ran `/code-review` and `vendor-review`, and added no suppression
  comment.
