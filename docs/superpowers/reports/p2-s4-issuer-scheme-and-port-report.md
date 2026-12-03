Outcome: done

# Report: the login token check reads the scheme as written, and names an empty port

Worker W-396. Branch `hq/p2-s4-issuer-scheme-and-port`, PR AlobarQuest/sds#40 (not merged). Base `origin/main` at `b1222f2`.
Before the final push I merged `origin/main` twice: at `0f97632` (sds #38, Intake), then at `c7a0258` (sds #39, the
checks). Neither touches these files.

## What I built

1. **The scheme, as written.** `address_characters.py` now holds `HTTPS_SCHEME = "https://"` and
   `starts_with_https_scheme(address)`, which tests that literal, lowercase prefix. `_https_host` in `login_tokens.py` calls it
   on the raw address, after the characters test and before the address is read. It refuses with
   `the <part> is an address that starts with a lowercase https://`, naming `Part.ISSUER` or `Part.KEYS_ADDRESS`, and the
   text holds no value. `urlsplit` lowercases a scheme, so after this test `parts.scheme` is always `https`. That made
   `parts.scheme != "https"` unreachable, so I removed it and kept the `not parts.hostname` half (`https:///x` still reaches it).
2. **One home for the scheme test.** `HttpsAddress.allows` in `kinds.py` now calls `starts_with_https_scheme`, and its
   `removeprefix` uses `HTTPS_SCHEME`. The private `_SCHEME` constant is gone. The kind's answers don't change: it uses the
   same `startswith` on the same literal. `address_characters.py` imports nothing from SDS, so sharing it creates no cycle.
3. **An empty port, named.** `urlsplit("https://host:/a").port` is `None`, so the port refusal never fired for `host:`.
   `_https_host` now also refuses a netloc that ends in `:`, on the same line and with the same message as the existing port
   refusal: `the <part> is an https:// address, with no user or port`. I chose the trailing-`:` test over "any `:` in the
   netloc" so a bracketed host isn't refused by the port message for the wrong reason.
4. **Docstrings.** I updated `_https_host`'s docstring, the module docstring of `address_characters.py` (it now covers the
   scheme too), and one sentence of `login_tokens.py`'s module docstring. That sentence listed what an address may not hold,
   so it now names the lowercase scheme and the empty port (build quality 7). I also rewrapped the following lines of that
   docstring to the line limit. Their wording didn't change.

## Tests and checks

- Tests first. The new rule 32 tests and the `HTTPS://`/`Https://` rule 23 rows failed before the change (10 failures:
  checkers built, or the empty port refused by the host messages). The empty-port rule 23 rows passed before, because the
  address was already refused, by its part, for another reason. They now guard that the port refusal also holds no value.
- `make check` with `SDS_TEST_DATABASE` naming `sds_test_hq_w_396` (local PostgreSQL, made with `createdb`):
  `all checks: passed`. lint, format, types, areas, words, and secrets passed. `tests: passed (3792 tests collected, 3791
  passed)`. The recorded failure is rule 2's listed test, as before.
- Collected count: 3,769 at `b1222f2`, 3,792 with this change (+23), and 3,815 after merging `0f97632`. On the merge
  commit `b1f291d`, `make check` again gave `all checks: passed`, with 3,815 collected and 3,814 passed. On the merge with
  `c7a0258` (`be65923`), it gave `all checks: passed`, with 3,833 collected and 3,832 passed.
- `code-standards risk`: `high-risk` (auth and secrets paths in `identity_and_secrets`).
- `/code-review` (medium): two nits, both left as is. (1) The empty-port test is a separate string test beside `parts.port`.
  I ran `host:`, `u@host:`, and `[::1]:` through `_https_host`, and each is refused by the port message. (2) The scheme refusal's wording differs
  from the "is an https:// address, with …" pattern. I kept it because it names the rule being refused: a lowercase scheme.
- `vendor-review`: Claude approved with 0 findings, and Codex approved with 0 findings. agy: off by configuration. Nothing was
  dropped, so there was nothing to reproduce.
- CI: [run 47136842777](https://github.com/AlobarQuest/sds/actions/runs/47136842777) succeeded on `5b29cc6`, the change.
  [Run 47140724011](https://github.com/AlobarQuest/sds/actions/runs/47140724011) succeeded on
  `b1f291d`, the merge with `0f97632`. The merge with `c7a0258` (`be65923`) and this report's commit change no code of
  this branch; their CI run is on the PR. The commit that adds this report changes no code; its CI run is on the PR.

## Reported choices

- **The home.** The scheme test is a function, `starts_with_https_scheme`, with the literal as `HTTPS_SCHEME`, both in
  `address_characters.py`. The kind needs the literal too, for `removeprefix`, so the constant is shared as well. Sharing
  doesn't change the kind's answers, so I shared it, as the handoff allows.
- **The order.** The scheme test runs after the characters test and before the query-or-fragment test, so an address read
  wrongly for either reason is refused before it's read.
- **The scheme refusal's wording.** `the <part> is an address that starts with a lowercase https://`. It names the one thing
  refused. The other refusals say "is an https:// address, with …", which would be confusing for an address whose fault is
  that it isn't a lowercase `https://` one.
- **The empty-port test.** It checks for a netloc that ends in `:`, not "any `:` in the netloc", so a bracketed host gets its
  own refusal, not the port's. I ran `https://[::1]:/a/`, `https://u@login.example.test:/a/`, and
  `https://login.example.test:/a/` through `_https_host`. Each gave `the issuer is an https:// address, with no user or port`.
- **The two `/code-review` nits.** Declined, as given in the preceding section.
- **The module docstring.** Changed in one sentence; see Concerns.

## Files changed

- `src/sds/identity_and_secrets/address_characters.py`: `HTTPS_SCHEME`, `starts_with_https_scheme`, and the docstring.
- `src/sds/identity_and_secrets/login_tokens.py`: `_https_host` and its docstring, the import, and the module docstring
  sentence.
- `src/sds/instance/kinds.py`: the address test uses the shared scheme test. No other change.
- `tests/identity_and_secrets/test_rule_23.py`: four rows added to
  `test_rule_23_an_address_the_checker_refuses_is_named_without_its_value`.
- `tests/identity_and_secrets/test_rule_32.py`: `test_rule_32_an_address_whose_scheme_isnt_written_in_lowercase_refuses` and
  `test_rule_32_an_address_with_an_empty_port_refuses_by_the_port`.
- `tests/identity_and_secrets/test_address_characters.py`: parity tests showing the kind and the checker both refuse a
  mixed-case scheme, an empty port, and a port, and a test of `starts_with_https_scheme`. The Alobar ID test is unchanged and
  passes.

## Self-review

- Each change only narrows. The checker refuses `HTTPS://`, `Https://`, and `host:`, and accepts nothing new. The kind's
  answers are the same.
- Alobar ID's form (`https://<host>/application/o/<slug>/`) is accepted by the kind and the checker. Its existing test passes
  unchanged.
- The token's four checks, `check`, `_permit`, its answers, and `__init__.py` are untouched. No file outside the scope changed,
  `recorded_failures.toml` is unchanged, and no dependency was added.
- An address that is refused by both the scheme test and the query test (for example, `HTTPS://h/?`) gets the scheme
  message. The two tests run in that order, and either refusal names the part.

## Concerns

- **Docstring scope.** The handoff gives me `_https_host` "and its docstring". I also changed one sentence of
  `login_tokens.py`'s module docstring, because it listed what an address may not hold and would otherwise misdescribe the
  code (build quality 7). The rewrap of the following lines is whitespace only.
- **`/tmp`.** The handoff says to use no `/tmp`. `vendor-review`'s `review-prepare` step picks its own output directory, and
  it chose `/tmp/vendor-review-7_ket83x`. I wrote the Claude seat's `claude.json` there, as the skill requires. Nothing
  was written to `/tmp` from the repository, and no log file was written in the worktree. The handoff and the tool disagree
  here, and `review-prepare --out` requires a directory outside the repository, so `.venv/` isn't an option. A later handoff
  can name the review directory it allows.

## Follow-ups

- None from this work. #29's follow-ups 1 to 3 are still open and untouched.

## Rules followed

- **20** (checks its settings when it starts, refuses a bad one, and names it): a mixed-case scheme or an empty port in
  either login setting is refused when the checker is built, by the part's name.
- **23** (a secret never shows): neither new refusal holds the address. The rule 23 test checks the text, the `args`, and the
  `vars` of each new refusal.
- **32** (a setting can only narrow; one that can't be read refuses): both changes only narrow, and the kind's answers are
  unchanged. Rule 32 tests cover both.
- **30** (outside input is checked before use): the issuer and keys address are judged as written before they're read.
- **14** (instances differ only in settings): no instance-specific code.
- **26** (each part has only the access its job needs): unchanged. The keys address still has to be on the issuer's host.
- **1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 16, 18, 19, 21, 24, 27, 28, 31, 33, 34, 35, 36**: don't apply. The change
  is to how one constructor reads two addresses. It doesn't touch the flow, its stages, the record, approvals, actors,
  secrets in the store, the landlord, a member's app, time limits, releases, pinning, or the Warden's stop.

Build qualities:

1. **Every fact has one home:** the `https://` scheme test is in `address_characters.py`. The kind and the checker both use it.
2. **Couldn't check isn't fine:** a refusal raises with its part. Nothing is caught and dropped.
3. **One part, one job:** `starts_with_https_scheme` does one test. `_https_host` stays a single reader.
4. **Stated contract:** the refusal's `part` and fixed text are the contract, and the rule 23 and 32 tests check them.
5. **Tests prove behavior, and they run:** written first, failed first, and collected and passed in `make check`.
6. **Nothing dead stays:** I removed the unreachable `parts.scheme != "https"` clause and the private `_SCHEME` constant.
7. **Documents say what the code does:** the docstrings I listed in What I built are updated.
8. **Checked by a machine:** the new tests run in `make check`.

## Standards followed

- **Code Brain 3 (structured JSON logs):** doesn't apply. No logging was added, and the area doesn't log.
- **Code Brain 4 (never silently swallow an exception):** the new refusals raise `CheckerRefusedError` with the part. The
  existing `ValueError` from reading the address is still turned into a named refusal, not dropped.
- **Code Brain 5 (never log secrets):** no refusal text holds an address's value, and the rule 23 test checks this.
- Infra Brain: no infrastructure was touched. App Brain: sds isn't a deployed app.
