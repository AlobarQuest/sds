Outcome: done

# Build report: one home for what an address may hold

Handoff: `sds-hq/state/handoffs/p2-s4-address-one-home.md`. Worker W-393. Branch
`hq/p2-s4-address-one-home`, PR [AlobarQuest/sds#37](https://github.com/AlobarQuest/sds/pull/37),
opened against `main` and not merged. Base `8ab4944`; `origin/main` was still `8ab4944` when the
branch was pushed, so the merge was a no-op.

## What I built

1. **One home for the characters an address may hold** (build quality 1). The new module
   `src/sds/identity_and_secrets/address_characters.py` holds `holds_only_address_characters`
   (printable ASCII `[!-~]+`, and no escaped control `%00`-`%1F` or `%7F`) and
   `QUERY_OR_FRAGMENT` (`?` and `#`). Both expressions moved there unchanged from `kinds.py`.
   - `HttpsAddress.allows` calls `holds_only_address_characters`, and its `_LEFT_OUT` is
     `QUERY_OR_FRAGMENT | frozenset("[]")`. The same values pass and fail as before. The length,
     scheme, bracket, secret-shape, and host checks stay in the kind.
   - `_https_host` in `login_tokens.py` calls the same function in place of
     `CONTROL_CHARACTERS` (removed). The checker now refuses an escaped control character, which
     `PATH` accepted before, and a space or non-ASCII character, which it already refused through
     `strip()`, `HOST`, or `PATH`. The refusal names the part and holds no value.
2. **A bare `?` or `#` is refused by the constructor,** on the raw address before `urlsplit`,
   through `QUERY_OR_FRAGMENT`. The message is `the <part> is an https:// address, with no query or
   fragment`, with `Part.ISSUER` or `Part.KEYS_ADDRESS`.
3. **`_plain_path` drops the `without_dot_segments(path) == path` test** (build quality 6). The
   import of `without_dot_segments` in `login_tokens.py` is gone; the guard in `outbound.py`
   still uses it.

Code that the new refusals made dead in `_https_host` is removed (build quality 6):

- The `address != address.strip()` test: any leading or trailing whitespace is a space, a control
  character, or a non-ASCII character, and the character test refuses each one first.
- `parts.query or parts.fragment`: `urlsplit` gives a query or fragment only after a `?` or `#`,
  and both are refused first.

The `except ValueError` stays, because a port that isn't a number still reaches it.

The `login_tokens` module docstring and the `_https_host` docstring say what the code now does
(build quality 7).

### Reported choice: the home

I chose a new module under `identity_and_secrets`, not `outbound.py`, for the following reasons:

- It imports nothing from SDS, so `sds.instance.kinds` (which `login_settings` imports) and
  `login_tokens` can both import it without a cycle. Both modules import in a fresh interpreter,
  and `make check` passes.
- `outbound.py` is the outbound guard, and the guard doesn't use this test. Putting the test there
  would give that file a second job (build quality 3).

`kinds.py` (the instance) importing from `identity_and_secrets` is a new direction of import. No
check in this repository governs import direction between areas (`area_check.py` checks only where
files sit).

I also moved `?` and `#` into the module, because the kind and the constructor both refuse them;
a second copy would break build quality 1. The brackets stay in the kind, because they concern the
host's form, which the kind's docstring leaves to the code that uses an address.

### Item 3: why the `without_dot_segments` test can't fail on its own

`_plain_path` first requires `PATH.fullmatch(path)`, so `path` starts with `/`. Two facts make the
argument:

- **No raw dot segment means no change.** Suppose no segment of `path.split("/")[1:]` is `.` or
  `..`. Then `without_dot_segments` keeps every segment, and its trailing-slash branch doesn't
  run, so it returns `"/" + "/".join(segments)`, which is `path`. So if
  `without_dot_segments(path) != path`, some raw segment is `.` or `..`.
- **`unquote` keeps a raw dot segment whole.** A raw `.` or `..` segment holds no `%`, so
  `unquote` leaves it as it is. `unquote` never removes a `/`, so the segment's boundaries remain.
  That segment is therefore also a segment of `unquote(path).split("/")`, and the `unquote` test
  fails.

Together: whenever the `without_dot_segments` test would fail, the `unquote` test fails too. I
checked this by brute force over every path of `/` plus one to seven tokens from
`/ . a %2e %2E %2f %2F %25 %`. Of the 2,419,506 paths that `PATH` accepts, none passes the
`unquote` test while `without_dot_segments` changes it. The script ran once, in the session, and
isn't committed. The existing rule 32 test
(`test_rule_32_an_issuer_whose_path_resolves_to_another_refuses`) still asserts that a resolving
path is refused, and it passes.

## Tests and checks run

- **Tests first.** I added the new cases before the code. At base, 21 of them failed for the
  expected reason (no refusal raised); the new module's test file failed to import.
- **`make check`** with `SDS_TEST_DATABASE` set to my own database `sds_test_hq_w_393` (created
  with `createdb`): exit 0, `all checks: passed` (lint, format, types, tests, areas, words, and
  secrets). The recorded failures list holds its one entry, rule 2's test, as before.
- **Collected tests:** 3,705 at `8ab4944`, and 3,769 after (+64).
- **CI:** [run 47127740871](https://github.com/AlobarQuest/sds/actions/runs/47127740871)
  succeeded on `040d84f`, the code commit. The commit that adds this report changes no code; its
  CI run is on the PR.
- **`code-standards risk`:** `high-risk`. It matched auth and secrets on `login_tokens.py` and
  secrets on `address_characters.py` and the identity tests.
- **`/code-review`** (medium): it found no bug that this change adds. It reported four
  low-severity items:
  - The checker shares only the character test and `?`/`#`, not the kind's length and
    secret-shape checks. That's the handoff's scope, and the docstrings name only the character
    test as shared.
  - A pre-existing case: the constructor accepts an uppercase `HTTPS://` scheme. See
    [Follow-ups](#follow-ups).
  - Two notes that need no change: the dropped test changes nothing, and
    `test_address_characters.py` isn't a rule test. That file holds ordinary tests, and
    `make check` accepts it.
- **`vendor-review`:** `Review complete: 2 of 2 seats succeeded`. Claude approved with 0
  findings, and Codex approved with 0 findings. agy is off by configuration. No finding was
  dropped, and with no finding there was nothing to reproduce.

## Files changed

- `src/sds/identity_and_secrets/address_characters.py`: new; the shared test.
- `src/sds/identity_and_secrets/login_tokens.py`: `_https_host`, `_plain_path`, and the module
  docstring changed; `CONTROL_CHARACTERS` and the `re` and `without_dot_segments` imports removed.
- `src/sds/instance/kinds.py`: the address character test only. `_ADDRESS_CHARACTERS` and
  `_ENCODED_CONTROL` moved out, and `_LEFT_OUT` is built from `QUERY_OR_FRAGMENT`.
- `tests/identity_and_secrets/test_address_characters.py`: new. It tests the shared function,
  that the kind and the checker both refuse each value outside it for both parts, and that Alobar
  ID's issuer form (made-up host and slug) is accepted by both.
- `tests/identity_and_secrets/test_login_tokens.py`: new refused values for both parts.
- `tests/identity_and_secrets/test_rule_23.py`: new values in
  `test_rule_23_an_address_the_checker_refuses_is_named_without_its_value`. They cover a bare `?`
  and `#` for each part, and an escaped control for each part. Each asserts that the part is named
  and that the hidden marker isn't in the message, args, or attributes.
- `tests/identity_and_secrets/test_rule_32.py`: two new tests,
  `test_rule_32_an_address_holding_an_escaped_control_character_refuses` and
  `test_rule_32_an_address_with_an_empty_query_or_fragment_refuses`.
- `docs/superpowers/reports/p2-s4-address-one-home-report.md`: this report.

`src/sds/checks/recorded_failures.toml` is unchanged. No dependency was added.

## Self-review

- **Nothing the kind refuses became accepted.** The kind's code path is the same expressions in
  the same order of meaning. All 179 tests in `tests/instance/test_rule_32.py` pass unchanged,
  including every escaped-control, `?`, `#`, bracket, space, and non-ASCII case.
- **The checker only narrows.** Every address the new tests refuse was accepted before, or was
  refused already; nothing that was refused now passes. The existing refused list in
  `test_login_tokens.py` passes unchanged.
- **Alobar ID's issuer form passes both parts**, tested with `id.made-up-host.example.test` and
  slug `made-up-slug`.
- **No message holds a value.** Every new message is a fixed text with the part's name.
- **No test uses a real credential or a real login service address.** Every test path is under
  `.example.test`. The only throwaway files (the `make check` and review logs) went under the
  ignored `.venv/`. The vendor review's working directory is the one `review-prepare` chose.

## Concerns

- `src/sds/identity_and_secrets/__init__.py` describes what the area gives out. It doesn't name the
  shared address test, which is an internal helper of two parts already described there. I left it
  unchanged because the handoff's scope excludes it.
- The first `make check` run wrote its log inside the worktree. That log failed the areas and
  words checks for that run only. I moved it under `.venv/` and ran `make check` again from the
  start; it passed.

## Follow-ups

1. **`_https_host` accepts an uppercase or mixed-case scheme** (`HTTPS://host/...`), because
   `urlsplit` lowercases the scheme. The kind requires the literal `https://`, so through the
   settings this can't reach the checker. A direct caller of `LoginTokenChecker` can still pass
   it, and the issuer is then compared as written. This was found by `/code-review` and was
   already there at `8ab4944`. The narrowing fix is to require `address.startswith("https://")`
   in `_https_host`.
2. An empty port (`https://host:/`) is refused only because `HOST` doesn't match `host:` (issuer),
   or because the keys host then differs from the issuer's. That's correct, but it's refused
   for the wrong reason, so its message doesn't name the port. This was already there at base.

## Rules followed

- **Rule 1** (no change without a decision): the change is HQ's handoff, which takes sds #36's
  review follow-ups 1 to 3.
- **Rule 2** (act alone only where covered): the change adds no acting path. Rule 2's recorded
  test is unchanged.
- **Rule 4** (one front door): it doesn't apply; nothing in Intake changes.
- **Rule 5** (the flow runs one way): it doesn't apply; no stage changes.
- **Rule 6** (every stage is accounted for): it doesn't apply; no stage record changes.
- **Rule 7** (only the client approves): unchanged. The checker's checks and answers aren't
  touched, so who a token names is decided as before.
- **Rule 8** (house rules): it doesn't apply.
- **Rule 9** (a breaking change can be rolled back): nothing that worked before breaks. The full
  suite passes, and the kind accepts the same values.
- **Rule 10** (two acceptances): it doesn't apply; Verify and Release aren't touched.
- **Rule 11** (the record names who acted): unchanged; `check` and its actor aren't touched.
- **Rule 12** (an instance holds only its client's secrets): it doesn't apply; no secret is held.
- **Rule 14** (instances differ only in settings and secrets): the change is code every instance
  shares, with no instance-specific path.
- **Rule 15** (one repeatable creation process): it doesn't apply.
- **Rule 16** (SDS checks a step done by hand): it doesn't apply.
- **Rule 18** (no instance holds the full hosting credential): it doesn't apply.
- **Rule 19** (a member's app can't reach its instance): it doesn't apply; no route.
- **Rule 20** (refuse a bad setting at start, and name it): the checker's new refusals name their
  part, and `login_token_checker` already maps a part to its setting. Through the settings, the
  kind refuses these values first, by the setting's name, as before.
- **Rule 21** (work never waits silently): it doesn't apply; no waiting work.
- **Rule 23** (a secret never appears in a log or message): every new refusal is a fixed text.
  `test_rule_23_an_address_the_checker_refuses_is_named_without_its_value` proves this for each
  new refusal and each part. Nothing logs.
- **Rule 24** (an exposed secret is dealt with at once): it doesn't apply.
- **Rule 26** (each part has only the access it needs): the new module has no access to anything;
  it's a pure function.
- **Rule 27** (Release puts live what Verify checked): it doesn't apply.
- **Rule 28** (SDS only adds to the record): it doesn't apply; the record isn't touched.
- **Rule 30** (everything from outside is checked before it's used): the login service's
  addresses are checked more tightly before the checker is built.
- **Rule 31** (an approval is proven): unchanged; the token checks aren't touched.
- **Rule 32** (a setting can only narrow): the checker now refuses more and accepts nothing new,
  and the kind accepts and refuses exactly as before. The two new rule 32 tests prove the
  narrowing.
- **Rule 33** (everything is pinned): no dependency was added; `uv.lock` is unchanged.
- **Rule 34** (Make can't change what Verify checks): it doesn't apply.
- **Rule 35** (the Warden's stop outranks everything): it doesn't apply.
- **Rule 36** (a rolled-back change is held): it doesn't apply.

### Build qualities

1. **Every fact has one home:** the character test and `?`/`#` live in `address_characters.py`
   only. The two copies, `kinds.py`'s and `CONTROL_CHARACTERS`, are gone.
2. **"Couldn't check" isn't "fine":** the constructor's refusals are refusals; the checker's three
   answers aren't touched.
3. **One part does one job:** the new module holds one test and one set, and `outbound.py` keeps
   its one job.
4. **Parts talk through a stated contract:** `holds_only_address_characters(address: str) -> bool`
   is typed and documented, and `test_address_characters.py` checks it.
5. **Tests prove behavior, and they run:** every new test was red before the code, and all run in
   `make check` and CI.
6. **Nothing dead stays:** the subsumed `without_dot_segments` test, the `strip()` test, the
   query and fragment test after `urlsplit`, `CONTROL_CHARACTERS`, and the unused imports are
   removed.
7. **A document says what the code does:** the `login_tokens` module docstring and the
   `_https_host` docstring are updated. The `__init__.py` area docstring is noted under
   [Concerns](#concerns).
8. **A standard that matters is checked by a machine:** the agreement between the kind and the
   checker is a test, not a comment.

## Standards followed

- **Code Brain 3 (BLOCK), structured JSON logs:** no logging was added; the area doesn't log.
- **Code Brain 4 (BLOCK), never swallow an exception:** each new refusal raises
  `CheckerRefusedError` with its part. The one `except ValueError` that remains re-raises as a
  refusal by the part's name, as before.
- **Code Brain 5 (BLOCK), never log secrets:** no setting's value appears in any refusal message,
  and nothing logs. Rule 23's tests prove this for each new refusal.
- **Infra Brain:** no infrastructure was touched.
- **Estate standards:** I ran `/code-review` and `code-standards risk` (`high-risk`) and then
  `vendor-review`, with 2 of 2 seats approving and agy off by configuration. No suppression
  comments were added.
