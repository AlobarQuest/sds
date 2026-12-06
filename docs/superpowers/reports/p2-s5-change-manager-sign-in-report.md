Outcome: done

# Report: Change Manager's sign-in, the code exchange (p2-s5-change-manager-sign-in, W-457)

Branch `hq/p2-s5-change-manager-sign-in`, from `origin/main` at `cfccf05`. `origin/main` was still at
`cfccf05` before the push, so the merge brought in nothing. PR: AlobarQuest/sds#95, not merged.

## What I built

- **Two settings** (choice 2), in `src/sds/change_manager/settings.py`:
  - `LOGIN_SERVICE_AUTHORIZATION` (`login_service_authorization`) and `LOGIN_SERVICE_TOKEN`
    (`login_service_token`), each an `HttpsAddress` with a plain-words `meaning`.
  - They come after the four existing settings in `CHANGE_MANAGER_SETTINGS`, which now holds six.
  - The module docstring says what the six are, and that the sign-in's parts judge the host and
    path. No discovery read.
- **One home for the host split** (choice 2): `sds.instance.kinds.host_and_path(address)`.
  - It gives an allowed https address's host (from `https://` to the first `/`) and its path (the
    rest).
  - `HttpsAddress.allows` uses it in place of its inline split, and keeps its behavior.
  - The sign-in's parts use it for the login service's host and for each sign-in address's host
    and path.
- **The sign-in's parts** (choice 3): `src/sds/change_manager/sign_in_parts.py`,
  `sign_in_parts(settings, outbound) -> SignInParts`.
  - It builds e2b0's `SignInTokenChecker` from `login_service`, `login_service_published_keys`, and
    `change_manager`.
  - A `CheckerRefusedError` about a part becomes a `SettingsRefusedError` naming that part's
    setting, through `login_settings.SETTING_OF`. A refusal about no part is raised as it is.
  - It then judges each sign-in address. It must be on the login service's host
    (`"<setting>: it isn't on the login service's host"`). Its path must match the guard's `PATH`,
    with no dot segment, escaped or not; an empty path refuses (`"<setting>: it has no path, or one
    with a dot segment or a character a path can't hold"`). The checker is built first, so a bad host
    shared with the login service is named by `login_service`. No refusal holds a value.
  - `SignInParts` holds the checker, the outbound guard, the authorization address, the token
    address's host and path, the `change_manager` value (the client ID), and the
    `change_manager_address` value (the `redirect_uri`).
- **The pending sign-ins** (choice 4): `src/sds/change_manager/pending_sign_ins.py`,
  `PendingSignIns(clock)`.
  - `begin()` gives a `Pending` with `state`, `nonce`, and `verifier`, each
    `secrets.token_urlsafe(32)`: 43 characters of RFC 7636's unreserved set. It also records
    `started` from the injected clock. At `MOST` (1000) waiting sign-ins, once the old ones are
    dropped, `begin()` gives `None` and evicts nothing.
  - `take(state)` pops the entry, so each is used once. It gives `None` for a state that isn't
    `str`, for an unknown state, or for an entry older than `OLDEST_SECONDS` (600). Old entries are
    dropped on every call.
  - Both limits are named constants in this module. A lock guards the table, because e2c's routes
    can run in a thread pool.
  - `Pending`'s three values are `field(repr=False)`, and `PendingSignIns`'s `repr` gives only a
    count.
- **The start** (choice 5): `SignIn.start()` in `src/sds/change_manager/sign_in.py`.
  - It gives a frozen `StartAnswer`: `Started.STARTED` with `address` and `state` (both
    `repr=False`), or `Started.COULDNT_CHECK` with a reason at the count limit.
  - The address is `login_service_authorization` followed by a `urlencode` query of
    `response_type=code`, `client_id`, `redirect_uri` (the setting, as written), `scope=openid`,
    `state`, `nonce`, `code_challenge` (S256: base64url of SHA-256, unpadded), and
    `code_challenge_method=S256`.
  - `__post_init__` holds the invariants, and `__bool__` raises `TypeError`.
- **The finish** (choices 6, 8, and 9): `SignIn.finish(query_state, cookie_state, code)`.
  - It takes the pending entry for the query's state first, in every case.
  - It then refuses, in this order:
    1. A state that's absent, not `str`, blank, or has no UTF-8 form: `NOT_A_STATE`.
    2. A code that's given but isn't one: `NOT_A_CODE`.
    3. Unequal states, compared with `hmac.compare_digest` on UTF-8 bytes: `STATES_DIFFER`.
    4. No entry, or one too old: `NOT_WAITING`.
    5. No code: `NO_CODE`.
  - Then it sends one POST through `Outbound.send` to the token host and path, with
    `credential=None` and a permit for that one method, host, and path. The body is a
    `urlencode` form of `grant_type`, `code`, `redirect_uri`, `client_id`, and `code_verifier`. The
    headers are `Accept`, `Content-Type: application/x-www-form-urlencoded`, and `User-Agent`.
  - Only the ID token goes on. `SignInTokenChecker.check(token, nonce=<the pending nonce>)` gives
    the answer: signed in with the token and `expires_at`, or the check's refusal or reason.
  - The answer is a frozen `FinishAnswer`. It's signed in (`token`, `repr=False`, and
    `expires_at`), refused (a `Refusal`, `SignInRefusal`, `FinishRefusal`, or `TokenError`), or
    couldn't check, with `__post_init__` invariants and a `__bool__` that raises. It reuses e2b0's
    `SignedIn` enum, so the three answers have one home.
- **The token reply's three answers** (choice 7):
  - A 200 whose body is one JSON object holding an `id_token` string is read on.
  - A 400 whose body is one JSON object with an `error` (a `str`) in RFC 6749's closed set is
    refused. The set is the enum `TokenError`, and the reason names the error, never the
    description.
  - Anything else couldn't check: another status, body, or shape; `NoAnswer`; `Refused`; or a blank
    or padded `id_token`. An access or refresh token in the reply is never read.
- **One JSON reader** (choice 7): `src/sds/change_manager/json_object.py`, with `object_from`,
  `once_each`, and `refuse_constant`, moved from `caller.py`. It's stdlib-only.
  - `caller.py` changes only by its import (`object_from as _object_from`, so no call site
    changes) and by losing the three functions and the `Any` import they used. No caller test
    changed.
- **The area's statement** (choice 10): `__init__.py` now says what the sign-in takes in and gives
  out. `settings.py`'s docstring replaces "The fourth" with all six.

## Tests and checks

Each test was shown failing before its code, with the exceptions that follow.

- `test_host_and_path.py`, `test_json_object.py`, `test_settings.py` (the six), and
  `test_sign_in_parts.py`, `test_pending_sign_ins.py`, `test_sign_in.py`: each was run red first
  (an `ImportError` on the missing name) and then green.
- **Rule 23 and rule 30 functions:** I wrote the new functions in `test_rule_23.py` and
  `test_rule_30.py` after `sign_in.py`, not before it. To show they test the rule, I ran them
  against three mutants of `sign_in.py`, each restored after:
  - The start's `state` shown in its `repr`: 1 failed.
  - A non-answer reply's body put in the reason: 2 failed.
  - The 400 error lookup removed: 6 failed.
- **Added after the code, on review:** the light-import test's module list, the guard's `Refused`
  case and a token with no `nonce` (rule 30), the "logs nothing" assertion (rule 23), and the
  helper's refused-host cases. Each passed when written, because the code was already there.

Local results:

- Before the first commit, I ran Ruff, Pyright on the changed directories, and
  `tests/change_manager` (370 passed). A full `make check` then failed on `types`, from wrong-type
  test values; I fixed those with `Any`-typed names.
- Collected tests: **7,648 at the base** `cfccf05` (counted on a `git archive` copy) and **7,834
  on this branch**, 186 more.
- `code-standards risk --repo .`: `normal` (`{"high_risk": false, "matches": []}`), so I didn't run
  `vendor-review`.
- `/code-review` (high) on `origin/main...HEAD` reported four nits. I fixed one and kept three:
  - **Fixed:** `_exchanged` caught `ValueError` from the guard as couldn't check. For this exchange,
    a `ValueError` can only be a request of the wrong shape, which is a mistake in the code, so it
    now raises. `caller.py` still catches it, and I didn't change that.
  - **Kept, as the handoff says:** a 401 `invalid_client` couldn't check, because choice 7 refuses
    only a 400.
  - **Kept:** an uppercase shared host is already refused by the checker, which
    `test_a_bad_login_service_is_named_before_an_address_on_its_host` pins.
  - **Kept, and listed under "Concerns":** a flood of starts can fill the count limit.

## Final check

- **Local**, on `7dc4f69` (the last code commit, after merging `origin/main`, which brought in
  nothing): `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_457 make check` exited 0. The
  lines were `lint`, `format`, and `types: passed`, `tests: passed (7834 tests collected, 7834
  passed …)`, `recorded failures: 0 failed`, `areas`, `words`, `secrets`, and `secret files:
  passed`, and `all checks: passed`.
- **CI**, run 47617024573 on `7dc4f69`, from the log:
  - `tests: passed (7834 tests collected, 7834 passed: …)`
  - `recorded failures: 0 failed`
  - `areas: passed (575 files of code)`
  - `words: passed (583 files)`
  - `secrets: passed (692 files, and 1275 versions of files and 129 commits)`
  - `secret files: passed (3 patterns of secret files)`
  - `all checks: passed`
- The commit after `7dc4f69` changes only this report. I ran `make check` on it locally before the
  push and read its CI run as green before exiting; those lines aren't recorded here.

## Files changed

Source:

- `src/sds/change_manager/__init__.py`
- `src/sds/change_manager/caller.py`
- `src/sds/change_manager/settings.py`
- `src/sds/instance/kinds.py`
- New: `src/sds/change_manager/json_object.py`
- New: `src/sds/change_manager/pending_sign_ins.py`
- New: `src/sds/change_manager/sign_in.py`
- New: `src/sds/change_manager/sign_in_parts.py`

Tests:

- `tests/change_manager/conftest.py`: additions only, plus two `good_setting_lines` entries.
- `tests/change_manager/test_light_settings_and_application.py`: the module list, and its
  docstring's first words.
- `tests/change_manager/test_rule_20.py`: `DECLARED` only.
- `tests/change_manager/test_rule_23.py` and `test_rule_30.py`: new functions, and one sentence
  added to each docstring.
- `tests/change_manager/test_settings.py`: the six-name unpack, plus new assertions and a new test.
- New: `tests/change_manager/test_json_object.py`, `test_pending_sign_ins.py`, `test_sign_in.py`,
  and `test_sign_in_parts.py`.
- New: `tests/instance/test_host_and_path.py`.

## Self-review

- **Small choices I made:**
  - The module names are `sign_in_parts.py` for the builder and `json_object.py` for the reader.
  - The limits are `OLDEST_SECONDS = 600.0` and `MOST = 1000`.
  - `SignInParts` holds the outbound guard, so `SignIn(parts, pending)` takes no second copy.
  - A state or code with no UTF-8 form (a lone surrogate) is refused, not raised.
  - The finish reuses `login_tokens.SignedIn` for its three answers.
  - The OAuth errors are their own enum, `TokenError`, looked up by value, so no `upper()` on
    arbitrary text can map to a member.
- **Test helper:** `test_host_and_path.py` reads `HttpsAddress`'s existing cases from rule 32's
  `pytestmark` and decodes them with `tomllib`, as the setting reader does, rather than copying
  them.
- **Fixture reuse:** the conftest reuses `tests/identity_and_secrets/conftest.py`'s `login_service`
  fixture through `__all__`, as `tests/intake/conftest.py` does.
- **No logging:** nothing in the new modules logs, and the rule 23 tests read `capsys` and `caplog`
  to show it.

## Concerns

- **A duplicate the handoff lets stand:** `login_tokens._https_host` is a second host split, which
  stays because the file isn't mine. It's a follow-up.
- **A second duplicate:** `sign_in_parts._judged` repeats the test of `login_tokens._plain_path`
  (`PATH.fullmatch` and no `DOT_SEGMENTS` after `unquote`). It uses the same `outbound.PATH` and
  `DOT_SEGMENTS` constants, but the one-line test now has two homes. I didn't import the private
  `_plain_path`, and `login_tokens.py` isn't mine to make it public. Follow-up: make one public
  `plain_path` (in `outbound` or `address_characters`) and use it from both.
- **A flood of starts:** a caller who isn't signed in can fill `MOST` waiting sign-ins and keep the
  table full, because each lasts `OLDEST_SECONDS`. Real people then get couldn't check until the
  flood stops. Nothing is evicted, as choice 4 requires, so no sign-in already under way is
  cancelled. e2c and step 6 need a rate limit on the start route, or limits per caller, when the
  limits are reviewed.
- **A 401 `invalid_client`:** RFC 6749 lets a token endpoint answer `invalid_client` with a 401.
  Choice 7 refuses only a 400, so a 401 couldn't check. Check this against Alobar ID's measured
  replies at step 6.
- **For e2c:**
  - The callback path is the `change_manager_address`.
  - The `state` goes in an `HttpOnly` cookie.
  - The callback's query holds the code and state, so no access log may record query strings (Code
    Brain lesson 6). The same applies to e4's server.
  - `SignIn.finish` takes `code=None` for a callback that gives `error`.
- **Unchecked against the real service:** the fake login service's token and reply shapes aren't
  checked against Alobar ID until step 6 (D-133 B).

- **Copies of the JSON reader outside the area:** the handoff leaves these out. They're in
  `identity_and_secrets/landlord.py`, `modules/alert_hub/replies.py`,
  `modules/github/_call_json.py`, `modules/github/replies.py`, and `instance/web/arriving.py`.
  Follow-up: one shared reader.
- **Rule-test order:** the rule 23 and rule 30 functions were written after `sign_in.py`, not
  before it; see "Tests and checks".
- **Edits beyond the listed assertions:** I added one sentence to each of the docstrings of
  `test_rule_23.py` and `test_rule_30.py`, and changed the first words of
  `test_light_settings_and_application.py`'s docstring. I also added
  `asked_only_its_own_addresses` to the made-up login service. No existing assertion outside the
  pre-authorized list changed.
- **Test database:** I created `sds_test_hq_w_457` on the local PostgreSQL for `make check`, as
  earlier workers named theirs. It's still there.

## Rules followed

- **1, 2, 7, 8, 31 (Decide):** don't apply. The sign-in proves who a person is and makes no
  decision. It records nothing and approves nothing; the instance checks the token's subject when
  an answer arrives.
- **5 (the flow runs one way):** doesn't apply. The sign-in isn't part of the flow.
- **6 (every stage is accounted for):** doesn't apply. The sign-in writes no stage's record.
- **21 (work never waits silently; a retry is safe):**
  - A pending sign-in has a time limit, `OLDEST_SECONDS`, and an old one is dropped.
  - The token POST is sent once, never resent, because a one-use code can't be. After couldn't
    check, the person starts again, which is safe.
  - The keys `GET` inside the check is retried by the guard.
- **30 (everything from outside is checked before use):**
  - The token reply is read through `object_from`, with each key once and no constants.
  - It gives one of three answers.
  - The ID token goes through `SignInTokenChecker` with the sign-in's nonce before it's given out.
  - The callback's states and code are type-checked before any comparison.
  - Tests: `test_rule_30_*` (sign-in part) in `tests/change_manager/test_rule_30.py`.
- **9, 36 (rolling back):** don't apply. Nothing here rolls out.
- **11 (the record names who acted):** doesn't apply. The sign-in writes nothing to the record.
- **28 (SDS only adds to the record):** doesn't apply. Nothing here touches the record.
- **12 (an instance holds only its own client's secrets):** Change Manager holds no client secret.
  The ID token it gets is the signed-in person's, for that client's instance alone.
- **23 (a secret goes from the store to the thing that uses it):**
  - The code, verifier, state, nonce, and ID token appear in no reason, error, `repr`, or log.
  - The start's state and nonce are only in its `address` and `state` fields (`repr=False`).
  - The token is a `SecretValue`, in a `repr=False` field.
  - Access and refresh tokens are dropped unread.
  - Tests: the new `test_rule_23_*` functions, with markers made at run time.
- **24 (an exposed secret is dealt with at once):** doesn't apply. Nothing here detects an exposure.
- **20 (settings are checked at start):** the two new settings are declared and read by the
  instance's reader. Their host and path are refused when the sign-in's parts are built, naming
  the setting. `test_rule_20.py`'s `DECLARED` covers them for missing, wrong-kind, and undeclared
  settings, and `test_sign_in_parts.py` covers the host and path.
- **32 (a setting can only narrow):** each new setting is an `HttpsAddress`, which narrows to one
  address on the login service's host. A setting that can't be read refuses.
- **35 (the Warden's stop):** doesn't apply. The sign-in isn't a lane or an act.

## Build qualities

1. **One home for each fact:**
   - The host split is in `kinds.host_and_path`.
   - The JSON reader is in `json_object`.
   - The three answers are `login_tokens.SignedIn`.
   - The setting map is `SETTING_OF`.
   - The limits are in `pending_sign_ins`.
   - Two known second homes are listed under "Concerns".
2. **Couldn't check is never fine:** the start has two answers, and the finish has three. A reply
   that isn't one of the known shapes couldn't check, never signed in.
3. **One part, one job:** the builder, the pending table, and the start and finish are separate
   modules, each readable in one sitting.
4. **A stated contract, checked:**
   - `StartAnswer` and `FinishAnswer` hold their invariants in `__post_init__`, and tests check
     them.
   - `SignInParts` is the contract between the builder and the sign-in.
5. **Tests prove behavior and run:** 186 more tests than at the base, all collected and
   passing.
6. **Nothing dead stays:** `caller.py`'s three helpers moved and weren't copied, and its unused
   `Any` import is gone.
7. **Documents say what the code does:** `__init__.py`, `settings.py`, and each new module's
   docstring describe this code.
8. **A standard checked by a machine:** the rule 23 and rule 30 tests run in `make check`.

## Standards followed

- **Code Brain 5 (BLOCK), never log secrets:** nothing here logs. No reason, error, or `repr` holds
  the code, verifier, state, nonce, token, or reply body, and the rule 23 tests check it.
- **Code Brain 4 (BLOCK), never swallow an exception:**
  - Each caught error becomes an answer, with a comment saying so: `Refused` and `NoAnswer` in
    `_exchanged`, `ValueError` from `SecretValue`, and `UnicodeEncodeError` in `_utf8`.
  - A `ValueError` from the guard is raised.
- **Code Brain 3 (BLOCK), structured logs:** no log line is added.
- **Code Brain 8 (WARN), name the OAuth error, never its description:** a refusal names the
  `TokenError` value only. A test checks that a description marker never appears.
- **Code Brain lesson 6, a credential in a URL leaks through access logs:** the callback's query
  holds the code and state. This is handed on to e2c and e4 under "Concerns".
- **The `auth` road, departed from on purpose:** the road's home, the `sso-integration` skill,
  makes every web app a confidential client with a client secret in BWS. Change Manager is a public
  client with PKCE (S256) instead. The model says Change Manager holds nothing but sessions and has
  one credential, good only for its instance, so it has no client secret to hold. The model stands
  over the road, and the road has no rules.
- **`secrets-handling` road:** no secret is written to a file. Every test secret, including
  tokens, codes, and markers, is made at run time, and the secrets check passed.
- **`linting-formatting`, `ci-gate`, and `testing-strategy`
  (`~/Developer/code-standards/STANDARDS.md`):**
  - Ruff lint and format and Pyright passed.
  - No suppression comment was added; wrong-type test values use `Any`-typed names, as existing
    tests do.
  - Tests are behavioral, and `make check` is the gate.
