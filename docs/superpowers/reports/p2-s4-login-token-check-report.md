Outcome: done

# Build report: the login token check (D-106)

Branch `hq/p2-s4-login-token-check`, from `origin/main` at `cd29130`. Pull request:
[AlobarQuest/sds#29](https://github.com/AlobarQuest/sds/pull/29), open and not merged.

## What I built

`src/sds/identity_and_secrets/login_tokens.py` holds `LoginTokenChecker`, built for one instance from four parts the
caller gives, plus the outbound guard. The four parts are the login service's issuer, the keys address, the audience
(this Change Manager), and the one login. The constructor checks each part and refuses a bad one by naming it, never
repeating its value:

- The issuer is an `https://` address with a host, and no user, query, or fragment.
- The keys address is `https://` on the issuer's host, with no port. Its path is one the guard sends unchanged: no dot
  segment, escaped or not.
- The audience and the login are non-blank text with no space around them.

No setting and no setting kind is declared.

`check(token)` takes the token only as a `SecretValue` (anything else raises `TypeError`, naming nothing) and gives a
`TokenAnswer`. `TokenAnswer` and the `Checked` enum raise on `bool()`. The three answers:

- `Checked.WHO_IT_IS`, with `Actor(PERSON_AT_THE_CLIENT, <the configured login>)`. The actor's name comes from the
  configuration, never from the claim.
- `Checked.REFUSED`, with a `Refusal`: `NOT_A_TOKEN`, `NOT_SIGNED_BY_THE_SERVICE`, `NOT_FOR_THIS_CHANGE_MANAGER`,
  `NOT_THE_LOGIN`, or `OUT_OF_ITS_TIME`. The reason is the refusal's fixed text.
- `Checked.COULDNT_CHECK`, with a reason that's fixed text plus an error's type at most, passed through `scrub`.

How a check runs:

1. A token that isn't ASCII is `NOT_A_TOKEN`. The header is then read without verification. A header that can't be
   read (too deeply nested included), or has no text `alg`, is `NOT_A_TOKEN`. Any other error from reading it gives
   couldn't check.
2. An `alg` that isn't in `ALGORITHMS` (`RS256`, `ES256`) is refused as `NOT_SIGNED_BY_THE_SERVICE`, before any
   fetch. That covers `none`, every HMAC algorithm, and anything else off the list.
3. The keys are fetched: one GET through `Outbound`, with a permit for that one method, host, and path, and no
   credential. A `NoAnswer` or `Refused` from the guard, a status other than 200, a body that isn't JSON, or a reply
   that isn't the documented shape gives couldn't check. A reply has the documented shape only when all of these hold:
   - It's a JSON object with a non-empty `keys` list.
   - Each key has a `kid` no other key shares.
   - No key holds a private part.
   - Each key's `use` is `sig` or absent.
   - Each key's `kty` and `crv` match an allowlisted algorithm, and any `alg` it gives is that algorithm.
   - Each key parses, and no RSA key is under 2048 bits.
4. The token's `kid` must name a published key, and the header's `alg` must equal the algorithm that key was bound to
   (`PyJWK(key, algorithm=...)`, chosen by the code from the key's type, never from the token). Otherwise
   `NOT_SIGNED_BY_THE_SERVICE`.
5. `jwt.decode` runs with that one key, `algorithms=[that algorithm]`, `issuer`, `audience`, `subject`, `leeway=30`,
   `require=["iss", "aud", "sub", "exp"]`, and `strict_aud=True`. Each library exception maps to one refusal in the
   `_FAILED` table, and a missing claim maps to its check through `_MISSING`. Any other exception gives couldn't check
   with its type.

The area's statement in `src/sds/identity_and_secrets/__init__.py` gains one paragraph saying what the checker takes
in and gives out, and that `sub` names the login (HQ's choice).

Choices the handoff left to me:

- **Leeway:** `LEEWAY_SECONDS = 30`, applied by the library to `exp`, `nbf`, and `iat`.
- **`nbf` or `iat` in the future:** the library checks these by default, and I kept that. Such a token is refused as
  `OUT_OF_ITS_TIME` ("it has no expiry, has expired, or isn't valid yet"), not called "expired".
- **A token for several audiences** is refused (`strict_aud`), even when one of them is this Change Manager.
- **A wrong issuer** is refused as `NOT_SIGNED_BY_THE_SERVICE`. The model's four checks put the issuer under "signed by
  the login service".
- **A token header with no `kid`** is refused as `NOT_SIGNED_BY_THE_SERVICE`, since no published key matches it.
- **Keys timeout:** `KEYS_TIMEOUT_SECONDS = 10.0`, a constant, not a setting.
- **User-Agent:** `sds-login-token-check/1`.
- **Short RSA keys:** a published RSA key under 2048 bits (NIST SP 800-131A) makes the key set unusable.

## Tests and checks run

- **TDD:** the rule tests and the contract tests were written first, and failed on import before the module existed.
- **`make check` locally, on `a38f43e`** (the last code commit), with `SDS_TEST_DATABASE` naming `sds_test_hq_w_385`
  (which I created): `all checks: passed`. Lint, format, types, areas, `words`, and `secrets` passed, and tests passed
  with 3419 collected and 3418 passed. The one listed failure is rule 2's, recorded on `main` for step 4.
- **Collected tests:** 3290 before (`cd29130`, matching main's CI log) and 3419 after (129 new, in the six rule-test
  files and `test_login_tokens.py`).
- **Mutations.** Each ran against `tests/identity_and_secrets` on `a38f43e` (354 tests), and each made tests fail:

  | Mutation | Failing tests |
  |---|---|
  | The audience isn't checked (`verify_aud: False`) | 4, including `test_rule_31_a_token_for_another_change_manager_is_refused` |
  | The subject isn't compared (`subject=` removed) | 7, including `test_rule_31_a_token_naming_another_login_is_refused` and all of `test_rule_7_a_login_other_than_the_clients_one_is_refused` |
  | An HMAC algorithm is allowed (`"HS256": ("oct", None)` added to `ALGORITHMS`) | 2: `test_rule_31_an_hmac_token_keyed_with_the_published_key_is_refused` and `test_rule_31_an_algorithm_off_the_allowlist_is_refused_without_a_fetch[HS256]` |
  | A keys fetch error gives refused | 30, including all of `test_rule_30_keys_that_cant_be_fetched_give_couldnt_check` and `test_rule_11_couldnt_check_names_no_one` |

- **`code-standards risk`:** `high-risk` (auth and secrets).
- **`/code-review` (high), on `f6eb579`:** six findings.
  - Fixed: a keys address with an escaped dot segment (`%2e%2e`) passed the constructor, then made every check raise
    `Refused`. The constructor now refuses it, and `_published_keys` maps `Refused` to couldn't check. Tests cover both.
  - Fixed: the test helper's `claims or self.claims()` became `self.claims() if claims is None else claims`.
  - Fixed: the docstring now states the leeway on `exp`.
  - Not changed: one unusable key in the set makes every check couldn't check (my choice beyond the handoff's rule;
    see Concerns 1). The keys aren't cached, as the handoff asks (Concerns 2).
  - Not changed: the rule-test file names, which the handoff gave.
- **`vendor-review`, on `5b262b6`:** Claude and Codex ran, both ok; agy was off by configuration.
  - Reproduced (Codex): a token header nested deep enough to raise `RecursionError` escaped `check()`. A reproduction
    under the review's scratch directory failed with `RecursionError`. It's fixed: the header parse catches
    `RecursionError` as `NOT_A_TOKEN`. The repo test is
    `test_rule_30_a_header_nested_too_deep_to_read_is_refused_without_a_fetch`, and the reproduction passes on the fix.
  - Cited (Claude): one unusable published key makes every check couldn't check. See Concerns 1. The `/code-review`
    run reproduced it on `f6eb579`, with an added `use: enc` key.
  - Cited (Claude): no upper bound on a token's lifetime. See Concerns 3. The `/code-review` run reproduced it with
    `exp=1e20`.
  - Nothing was dropped.
- **Advisor probe after the reviews:** `SecretValue("\udc80.e30.e30")`, a token holding a lone surrogate, made
  `check()` raise `UnicodeEncodeError` from the header parse. The same class as Codex's finding: an exception escaping,
  whose object holds the token. It's fixed by class, in `b384013`: a token that isn't ASCII is refused as `NOT_A_TOKEN`
  before parsing, and any other error from the header read gives couldn't check. Tests:
  `test_rule_30_a_token_that_isnt_ascii_is_refused_without_a_fetch` and
  `test_rule_30_reading_a_header_that_errors_gives_couldnt_check`.
- **`/code-review` (high), on `5b262b6..b384013`,** the two fixes the earlier reviews didn't see. It gave four
  findings. Three are fixed in `a38f43e`:
  - The header-error test's error text now holds the token, and the test asserts the token is absent from the reason.
  - The same test now asserts that no fetch happened.
  - The docstring now states the not-a-token cases.

  The fourth isn't changed: a payload nested too deep gives couldn't check rather than refused (Concerns 8).

### CI

CI on `a38f43e` (run 46731433428), the last code commit: `success`. It reported `tests: passed (3419 tests collected,
3418 passed)`, `words: passed`, `secrets: passed`, and `all checks: passed`.

**`cryptography`:** CI installed the wheel. The `uv sync --frozen` step's log shows `Downloading cryptography (4.5MiB)`
and `+ cryptography==49.0.0`, and its only `Built` line is `Built sds`, so nothing was compiled.

**Timing.** These figures are read from GitHub's step and run timestamps; the checks don't print their own durations.
The handoff's 11m55s at `cd29130` is a figure I couldn't find in that run's log.

| Run | Commit | `make check` step | Whole run |
|---|---|---|---|
| main, 46718761605 | `cd29130` (before) | 8m42s | 9m14s |
| PR #28, 46716564682 | `5f38e80` (#28's last run) | 10m32s | 11m08s |
| this PR, 46728364829 | `a1a4230` | 11m52s | 12m25s |
| this PR, 46729314897 | `b384013` | 8m51s | 9m23s |
| this PR, 46731433428 | `a38f43e` (after) | 12m17s | about 12m50s |

The new tests take about 0.4 seconds locally (`pytest tests/identity_and_secrets`: 354 tests in 0.40s, including the
session's key pairs). This branch's `make check` step took 11m52s on `a1a4230` and 8m51s on `b384013`, two commits
that differ by a few tests. Runner variance of about three minutes explains the spread between before and after; this
change doesn't. Every run is under HQ's 15-minute revisit line.
The report commit starts one more run, with no code change; I waited for it to go green before exiting.

## Files changed

- `src/sds/identity_and_secrets/login_tokens.py` (new)
- `src/sds/identity_and_secrets/__init__.py`: one paragraph added to the statement.
- `tests/identity_and_secrets/test_login_tokens.py` and `test_rule_7_login_token.py`, `test_rule_11_login_token.py`,
  `test_rule_23_login_token.py`, `test_rule_26_login_token.py`, `test_rule_30_login_token.py`,
  `test_rule_31_login_token.py` (new)
- `tests/identity_and_secrets/conftest.py`: additions only, plus a two-line docstring update. It gains the made-up login
  service (key pairs made once per session), `by_hand` for unsigned and HMAC tokens, a recording sender, and
  `WatchedOutbound`, which keeps each permit.
- `pyproject.toml`: `cryptography==49.0.0` and `pyjwt[crypto]==2.13.0`.
- `uv.lock`: adds `pyjwt 2.13.0`, `cryptography 49.0.0`, `cffi 2.1.1`, and `pycparser 3.12`. Without the pin, the lock
  chose `cryptography 50.0.2`.
- This report.

## Self-review

- **One path to who it is.** Only a normal return from `jwt.decode` reaches it. Every refusal comes before that, or
  from a mapped exception, and anything unmapped gives couldn't check.
- **The library is used only to parse keys from a dict and to verify against a key the code chose.** The code never
  calls `PyJWKClient`, never reads a discovery document, and never lets the library pick a key or an algorithm.
- **Nothing is kept between checks,** so the checker has no state.
- **No reason repeats a claim, a `kid`, an `alg`, or any part of the token.** The tests use distinctive values to check
  this.

## Concerns

1. **One unusable key makes the whole set couldn't check.** The handoff asks that each key be of a type the
   allowlist uses, and a key of another type fails the set under that rule. I went further, on my own choice: a key
   fails the whole set if its `use` isn't `sig`, its `alg` isn't the one its type signs with, it has no `kid`, it
   shares a `kid`, or it's an RSA key under 2048 bits. The effect: if Alobar ID publishes an encryption key, or a key of
   another algorithm, beside its signing key, every login gets couldn't check. I haven't checked what Alobar ID
   publishes. Skipping an unusable key and keeping the rest is the other choice: it accepts no token that the strict
   rule refuses, since a token must still name a usable key. It's a small change if HQ wants it.
2. **No key cache.** Each check makes one GET to the login service, with the guard's retries. A caller that checks on
   every request pays that latency each time. An unauthenticated caller can drive one fetch per request with any
   well-formed RS256 or ES256 token, since the `alg` allowlist is the only check before the fetch. The handoff ruled
   out a cache, so I'm reporting it for the route piece, which needs rate limiting or a cache decision.
3. **No upper bound on lifetime.** A token the service signs with a far-future `exp` is accepted until then. Only the
   service can make one, but D-106 doesn't cap it.
4. **Rule-test file names.** `CLAUDE.md` names rule tests `tests/<area>/test_rule_<n>.py`. The handoff asked for new
   files beside the existing ones, such as `test_rule_31_login_token.py`. I followed the handoff. These files don't
   match `recorded_failures`' pattern, which matters only if one of them is ever listed. None is.
5. **`conftest.py` isn't on the owned list.** I added to it: test files can't share a helper module, and every file
   under `tests/` must hold tests. No open PR touches it.
6. **`Client.identification` and the one login.** `Client.identification` holds "one identification method", such as
   the login service. The checker's login is the `sub` value at that service. The two are related but aren't the same
   fact. `identification` may overlap with the checker's issuer instead (build quality 1). The wiring piece needs to
   decide two things: whether the issuer and login settings replace `identification` or derive from it, and where the
   one login's home is, so the fact isn't held twice.
7. **Standards gap.** The handoff's standards don't cover token-verification specifics such as the leeway, the RSA key
   size, or audience strictness. I chose these as stated in the preceding sections.
8. **A signed payload nested too deep** gives couldn't check ("the check raised RecursionError"), not refused, while a
   header nested too deep is refused. The payload is parsed only after its signature verifies, so only the login
   service could send one. I left it as couldn't check.

## Version 1

I read orchestrator `origin/main`'s `src/orchestrator/identity/auth.py` and `src/orchestrator/api/dependencies.py`
with `git show`, without touching that tree. `authenticate_human` believed a forward-auth email header when the peer
IP was in a trusted proxy list and a shared marker header matched. That trust lived in the network path and a proxy
file, not in anything the app could check. This piece replaces it: the instance verifies the signed token itself and
trusts no header or network peer.

Two lessons carried over, as practice rather than code:

- `AuthenticationError`'s refusals disclose no credential detail. The refusals here are fixed texts.
- A human identity never resolves to a machine kind. Here, who it is is only ever `PERSON_AT_THE_CLIENT`, and the
  `TokenAnswer` contract refuses any other kind.

Detail rules:

- **Rule 111 (OC-08, "Assumes one estate").** In version 1, `/api` refused human identity only at Traefik, through one
  hand-written proxy file. **Dropped** as a mechanism. Its intent is **kept as a stated contract and tests** here: a
  person is identified only from a token whose signature verifies against the login service's published keys, never
  from a header or a network peer. The rule 31 tests hold that. Which routes accept a person, and which accept only
  machine callers, **belongs to the later route pieces** ('add an answer' and 'add a request').
- **Rule 134 (ADR-0055 decision 7, the bearer overlap).** It's about self-issued machine bearers overlapping during a
  rotation. **It doesn't apply here and belongs elsewhere:** `machine_callers.py` already holds an old and a new
  credential during a change, and the rotation piece owns the overlap's time limit. Login tokens are issued by the
  login service, and its key rotation is handled by fetching its published key set on each check. More than one key
  is accepted, by `kid`.

## Rules followed

- **Rule 1 (no change without a decision), rule 2, rule 8:** not applicable. The checker approves nothing and changes
  nothing. It identifies who presented a token, for the paths that record a decision.
- **Rule 4 (one front door), rule 5, rule 6:** not applicable. No stage or route is built here. The 'add a request'
  path that enters at Intake comes later and calls this check.
- **Rule 7 (only the client approves):** the checker accepts only the one configured login, as a person at the client.
  Another login, the Warden, or a case or space variant is refused (`test_rule_7_login_token.py`). The Warden's
  sign-in is left out, as the handoff says.
- **Rule 9, rule 10, rule 16, rule 27, rule 34, rule 36:** not applicable. No Verify or Release behavior is here.
  Release will use this check for a client's acceptance in a later piece.
- **Rule 11 (the record names who acted):** who it is names `Actor(PERSON_AT_THE_CLIENT, login)`. Refused and couldn't
  check name no one (`test_rule_11_login_token.py`).
- **Rule 12, rule 18, rule 19:** not applicable. The checker holds no secret of a client, no hosting credential, and
  no route an app reaches.
- **Rule 14 (instances differ only in settings):** all four parts are constructor inputs, with nothing
  client-specific in code. Declaring them as settings is left to the wiring piece, as the handoff says.
- **Rule 15, rule 33:** rule 15 isn't applicable here. For rule 33, the new third-party code is pinned exactly in
  `pyproject.toml` and `uv.lock`.
- **Rule 21 (a retry is safe):** the keys GET changes nothing, and the guard's own retries apply. I added none.
- **Rule 23 (a secret never shows):** the token is taken only as a `SecretValue`. It never appears in an answer, a
  reason, a `repr`, or an error, and it's never sent. No claim value or `kid` shows either. Couldn't check reasons go
  through `scrub`, and nothing logs (`test_rule_23_login_token.py`).
- **Rule 24:** not applicable. A token is a person's short-lived credential, presented and never stored.
- **Rule 26 (only the access its job needs):** one GET per check, to the one keys address, with no credential. The
  permit refuses any other method, host, or path (`test_rule_26_login_token.py`).
- **Rule 28:** not applicable. Nothing is written.
- **Rule 30 (outside input is checked):** both the token and the keys reply are checked before use. A malformed token
  is refused, and a malformed, unreachable, or unusable key set gives couldn't check, never who it is
  (`test_rule_30_login_token.py`).
- **Rule 31 (an approval is proven):** D-106's four checks are all required, the algorithm is pinned to the key, and
  `none` and HMAC are refused (`test_rule_31_login_token.py`). Recording what kind of approval it was comes with the
  paths.
- **Rule 35:** not applicable. The checker doesn't act, so the Warden's stop has nothing to stop here.

Every rule test passes; none is listed in `recorded_failures.toml`. Each test file holds one rule's part, as follows:

- `test_rule_7_login_token.py`: only the client's one login is accepted.
- `test_rule_11_login_token.py`: who it is names the person; other answers name no one.
- `test_rule_23_login_token.py`: no token, part of one, or claim value shows, and the token is never sent.
- `test_rule_26_login_token.py`: one GET, with a narrow permit and no credential.
- `test_rule_30_login_token.py`: token shape, keys reply shape, fetch failures, and a check that errors.
- `test_rule_31_login_token.py`: D-106's four checks, the algorithm allowlist, `none` and HMAC, a forged or altered
  token, and a missing claim.

Build qualities:

1. Each fact has one home. The allowlist lives in `ALGORITHMS`; the guard's `HOST`, `PATH`, `DOT_SEGMENTS`, and
   `without_dot_segments` are reused, not copied. See Concerns 6 for `Client.identification`.
2. Couldn't check is never reported as fine. It's a separate answer, and the tests show it never names an actor.
4. The checker talks through a stated contract: the module docstring, the area's statement, and the `TokenAnswer`
   invariants, all tested.
7. The statement says what the code does.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** every `except` turns the error into couldn't check or a
  refusal that names the error's type. Each one carries a "Not swallowed" comment that says so.
- **Code Brain 5 (never log secrets):** nothing in the module logs. The token appears in no text that leaves it.
- **Code Brain 3 (structured logs):** no logging added.
- **Road `auth` (Alobar ID OIDC):** the checker matches the playbook's shape: issuer, a keys address under it, and
  `sub` as the user's stable identifier. Nothing specific to Alobar ID is built in. An empty `{}` keys reply gives
  couldn't check, as tested.
- **Infra Brain 591, 592, 593:** no Bitwarden token anywhere. Test keys are made when the tests run. No literal key,
  token, or secret-shaped string was written, and no secret-shapes exception was added (`secrets: passed`).
- **Infra Brain 598 (least privilege):** only the one keys address is fetched, GET only.
- **Security standards:** no secret printed, logged, committed, or put on a command line.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff, the format check, and pyright pass with no new
  suppression comment. CI runs `make check`, and the tests prove behavior, with mutations shown.
