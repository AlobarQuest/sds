Outcome: done

# Report: the login token check's four settings

Worker W-390. Branch `hq/p2-s4-login-settings`, PR [AlobarQuest/sds#34](https://github.com/AlobarQuest/sds/pull/34),
based on `origin/main` at `1a2a43c` (sds #33; `origin/main` hadn't moved at the final merge). Not merged.
I stopped once with a question (the `kinds.py` promise); HQ answered with option 1, keep `BoundedName` as
built with the reworded promise. Rounds: 0.

## What I built

1. **Two setting kinds in `src/sds/instance/kinds.py`,** both on `KINDS`:
   - `HttpsAddress`: one https address. It refuses anything not written `https://` (an upper-case
     scheme included), a missing host, a user (`@`), a port (`:`), a query or fragment (any `?` or `#`,
     empty ones included), a bracketed host or any bracket, a space, a control character (raw or
     percent-encoded `%00`–`%1F`, `%7F`), a non-ASCII character, anything over `LONGEST_ADDRESS`
     (2048) characters, and a value with a secret's shape. It checks the raw text and never calls
     `urlsplit`, which silently drops a tab or line break and raises on an unbalanced bracket. The
     host's form, the same-host rule, and the path rule stay in the checker's constructor.
   - `BoundedName`: one name of ASCII letters, digits, and `. _ - @ +` (`NAME_CHARACTERS`), from 1
     to a declared `longest` (a whole number from 1 to `LONGEST_NAME`, 255), with no secret's shape.
     The character set and the declared length are what the declaration narrows (rule 32).
   - Each states its limit in `limit` and refuses a wrong type with `WrongTypeError` ("it isn't an
     https:// address as text", "it isn't a name as text"); no message holds the value. A wrong form
     goes through `allows`, so `read_settings` says "it's outside what the code allows: <limit>".
   - The module docstring says what the two kinds hold, why what they're declared for isn't a
     secret (the model calls hosts, paths, and identifiers settings; a login service shows each to
     anyone), that each refuses every shape in `sds.checks.secret_shapes`, and what it can't do:
     tell a secret with no listed shape from a name. This replaces the handoff's "neither can hold
     a secret" line, on HQ's answer (option 1).
   - `HttpsAddress.limit` names everything `allows` refuses, brackets and non-ASCII characters
     included, since a refusal quotes it.
2. **Four declarations in `src/sds/identity_and_secrets/login_settings.py`,** beside the checker:
   `LOGIN_SERVICE` (`login_service`, an `HttpsAddress`: the issuer), `PUBLISHED_KEYS`
   (`login_service_published_keys`, an `HttpsAddress`: the keys address), `CHANGE_MANAGER`
   (`change_manager`, a `BoundedName` of up to 255: the audience), and `LOGIN` (`login`, a
   `BoundedName` of up to 255: the subject). `LOGIN_SETTINGS` holds all four, for an instance's
   `Declarations`.
3. **`login_token_checker(settings, outbound)`** builds a `LoginTokenChecker` from read `Settings`.
   When the constructor raises `ValueError`, the builder reads which part it names from the start
   of the message (`the issuer `, `the keys address `, `the audience `, `the login `), and raises
   `SettingsRefusedError(("<setting name>: <the checker's message>",))`, chained from the original.
   The checker's messages already never hold a value. A refusal that names no setting (the
   outbound guard) is raised as it is. A `Settings` without the login settings raises
   `LookupError` from `value_of`. `login_tokens.py` is unchanged.
4. **Area statements.** The instance's `__init__.py` gives out the seven kinds; the identity and
   secrets `__init__.py` says it takes in the read settings and the outbound guard, and gives out a
   checker or a refusal naming the setting.

### Reported choices

- **Names:** `login_service`, `login_service_published_keys`, `change_manager`, `login`.
  `published_keys` alone would be unclear beside other areas' settings.
- **The name kind's character set: ASCII letters, digits, and `. _ - @ +`, up to 255.** I read what
  Authentik issues (goauthentik/authentik `main`; Alobar ID pins `2026.8.5`, and I didn't confirm the
  same lines at that tag):
  - `aud` is always `provider.client_id` (`id_token.py`: `id_token.aud = provider.client_id`). A
    client ID defaults to `generate_id()`, 40 of `[A-Za-z0-9]`, in a field of `max_length=255`.
  - `sub` depends on the provider's `sub_mode`, default `hashed_user_id`: `user.uid`, a SHA-256 hex
    digest (64 lowercase hex). The other modes give the user's integer id, a UUID, the username, the
    email, or a `upn` attribute (falling back to the hashed id).
  - Unverified: the username field's own validators. Authentik's `User` takes `username` from
    Django's `AbstractUser`, which I didn't read; the set assumes an ASCII username.
  - The set fits each default and each mode except a non-ASCII username or email, an email local
    part with characters outside the set, or an admin-typed client ID with them. It leaves out `:`
    and `/`: the Alobar ID playbook's "audience is the API's https URL" convention is for machine
    tokens, and Authentik's source sets `aud` to the client ID.
- **A port is refused on both addresses,** as the handoff lists, though the checker allows one on
  the issuer.
- **The same-host refusal names `login_service_published_keys`,** as the checker's message does,
  even when the issuer's host is the one that's off (an upper-case issuer host, for example).

## Tests and checks run

- Tests written first: rule 32, 20, and 23 tests for the kinds, then the builder's tests.
  I first ran them after the code was written, so no run shows them failing beforehand.
- `make check` with `SDS_TEST_DATABASE` naming `sds_test_hq_w_390` (created for this run):
  `all checks: passed`. The only recorded failure is the existing
  `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`.
- Collected tests: **3518 before, 3651 after** (`uv run pytest --collect-only -q`, and `make check`'s
  count after; +133).
- CI: [run 46792830800](https://github.com/AlobarQuest/sds/actions/runs/46792830800) on `ffbe550`,
  `success`. On the last code commit, `148b39d`:
  [run 46797315152](https://github.com/AlobarQuest/sds/actions/runs/46797315152), `success`. The
  report's commit adds only this file; the PR's checks show its run.
- `code-standards risk`: `high-risk` (auth and secrets matched the identity and secrets files).
- `/code-review` (high): 5 findings.
  - Fixed: an unbalanced bracket (`https://[/a/`) raised `ValueError` from `urlsplit` during
    `read_settings` instead of refusing the setting by name (important). Also fixed: a
    percent-encoded control character passed, an upper-case scheme passed, and one rule 23 case
    was refused by the kind before reaching the builder. Each has a test.
  - Not fixed: the builder's mapping by message prefix (see concerns).
- `vendor-review` (Claude and Codex; agy off by configuration; both seats ok; Codex approved with no
  findings; nothing dropped):
  - Medium, `reproduced`: the kinds docstring claimed neither kind can hold a secret, but a
    128-character random letters-and-digits secret passes `BoundedName.allows`. The reproduction is
    `/tmp/vendor-review-7nn7m58u/repro/test_repro.py` (the review tool's own directory); it failed on
    the code. I reworded the docstring to the guarantee the code gives (`ffbe550`) and asked HQ, who
    kept it (option 1).
  - Low, `cited`: the prefix mapping, the same as `/code-review`'s.

## Files changed

- `src/sds/instance/kinds.py`: `HttpsAddress`, `BoundedName`, `LONGEST_ADDRESS`, `LONGEST_NAME`,
  `NAME_CHARACTERS`; `KINDS`; docstring.
- `src/sds/instance/__init__.py`: statement.
- `src/sds/identity_and_secrets/login_settings.py`: new; the declarations and the builder.
- `src/sds/identity_and_secrets/__init__.py`: statement.
- `tests/instance/test_rule_20.py`, `test_rule_23.py`, `test_rule_32.py`: tests for the kinds.
- `tests/identity_and_secrets/conftest.py`: `LOGIN_SETTING_LINES` and `read_login_settings`.
- `tests/identity_and_secrets/test_login_settings.py`: new; the declarations and the builder.
- `tests/identity_and_secrets/test_rule_20.py`: new; each refusal is named by its setting.
- `tests/identity_and_secrets/test_rule_23.py`: a refused setting is named without its value.
- `docs/superpowers/reports/p2-s4-login-settings-report.md`: this report.

## Self-review

- The checker's same-host and path rules have one home, its constructor; neither kind nor the
  builder restates them.
- Some constructor refusals can't be reached through `read_settings`, because the kinds refuse first
  (an http issuer, a blank audience). `tests/identity_and_secrets/test_rule_20.py` builds `Settings`
  directly for those, through its private field, to show every refusal is named. The reachable
  ones (another host, no path, a dot segment) go through a real configuration file.
- No new suppression comments. No logging added. No dependency added.

## Concerns

1. **`BoundedName` can't tell a secret with no listed shape from a name.** Settled by HQ (option 1):
   the kind stays as built, with no per-setting caps. See the follow-ups.
2. **The builder maps refusals by message prefix** (`_PARTS`). Rewording a constructor message
   breaks the mapping; the builder then re-raises a bare `ValueError` that names no setting. The
   tests pin each message today. A typed refusal carrying its part would need a change to
   `login_tokens.py`, which this handoff kept out of scope.
3. **Authentik's source was read at `main`,** not at the pinned `2026.8.5` tag.
4. **The repository's `CLAUDE.md` and the handoff agree;** I found no disagreement.

## Follow-ups

- The handoff's "neither can hold a secret" line in `kinds.py` was replaced by the reworded promise,
  on HQ's answer: no kind is a secret's home, every listed secret shape is refused, and no refusal
  repeats a value.
- A random secret with no listed shape fits a `BoundedName`. What keeps a secret out of a name
  setting is that the model names these values settings (the audience and the subject appear in
  every token the login service signs), not the form check.

- `Client.identification` (`src/sds/members_and_directives/people.py`) and the `login` setting: the
  model doesn't say they're the same fact, so they aren't linked.
- Give `LoginTokenChecker`'s refusals a typed part, and key the builder on it (concern 2).
- Call the builder from the instance's startup, so a bad login setting stops it (rule 20); that's
  later work.
- #29's follow-ups are unchanged: one unusable published key, rate limiting or a key cache, and a
  cap on a token's lifetime.

## Rules followed

- **1, 2, 7, 8 (Decide):** Not touched. The change adds settings and a builder; nothing decides or
  approves.
- **31 (approval proven):** The checker it builds is unchanged: who it is is always a person at the
  client, named by the login setting.
- **4, 5, 6 (Intake, one way, every stage):** Not touched; no flow code changed.
- **21 (never waits silently):** Not touched. Building is a pure step and can be run again.
- **30 (outside input checked):** A configuration file's values are checked by kind when read, and
  again by the checker's constructor through the builder.
- **9, 10, 16, 27, 34, 36 (Verify, Release):** Not touched.
- **11 (who acted):** Unchanged; the checker names a person at the client by the login.
- **28 (only adds):** Not touched; nothing writes to the record.
- **12 (only its own client's secrets):** The four settings are per instance and hold no secret.
- **18 (no full hosting credential):** Not touched.
- **19 (the app can't reach the instance):** Not touched.
- **23 (a secret never in a log or record):** No refusal repeats a value: `WrongTypeError`, the
  `limit` text, and the builder's message hold names and fixed text only. Both kinds refuse a
  secret's shape. Tested in `tests/instance/test_rule_23.py` and
  `tests/identity_and_secrets/test_rule_23.py`. The follow-ups say what the shape screen can't catch.
- **24 (exposed secret):** Not touched.
- **26 (least access):** The checker still fetches only the one keys address, with no credential.
- **14 (instances differ only in settings and secrets):** The login service and login are settings
  every instance declares, not code.
- **15 (one repeatable process):** Not touched.
- **20 (checks settings at start, names the bad one):** A bad value refuses when read, by name; a
  value the checker refuses is named by its setting through the builder. Tested in both areas'
  `test_rule_20.py`. Nothing calls the builder at startup yet (out of scope).
- **32 (a setting only narrows):** Each kind accepts only the form the code fixes, and a
  declaration can only shorten `BoundedName`'s length, to at most 255. Tested in
  `tests/instance/test_rule_32.py`.
- **33 (pinned):** No dependency added; `uv.lock` unchanged.
- **35 (the Warden's stop):** Not touched.

Build qualities:

1. **One home:** The host, same-host, and path rules stay in the constructor. The character set and
   caps are module constants, each stated once.
2. **Couldn't check isn't fine:** Unchanged in the checker. The builder never drops a refusal.
3. **One job, readable:** The new module is about 70 lines; each kind is one small class.
4. **Stated contract, checked:** The builder relies on the checker's refusal text, pinned by
   `test_a_bad_part_is_refused_by_name` and the new rule 20 tests (concern 2).
5. **Tests prove behavior and run:** 133 more tests; `make check` and CI pass.
6. **Nothing dead:** Everything added is used by tests, and the builder is waiting for the startup.
7. **A document says what the code does:** The `kinds.py` docstring was corrected after the review
   to the guarantee the code gives, and HQ kept it. `HttpsAddress.limit` names all it refuses. The
   area statements are updated.
8. **Checked by a machine:** The kinds' forms and the secret-shape refusal are tested.

## Standards followed

- **Code Brain 3 (structured JSON logs):** No logging added.
- **Code Brain 4 (never silently swallow):** The builder turns a constructor refusal into a named
  `SettingsRefusedError`, chained from the original, and re-raises one it can't name.
- **Code Brain 5 (never log secrets):** Nothing logs. No refusal message holds a setting's value.
- **Roads `auth`, `secrets-config`, `secrets-handling`:** No rules beyond the preceding three; the
  model's "Secrets" text (hosts and names are settings) is what the two kinds follow.
- **Estate code standards:** `/code-review` and `vendor-review` ran; no new suppression comments.
