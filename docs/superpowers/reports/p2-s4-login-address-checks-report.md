Outcome: done

# Report: the login token check refuses a bad issuer by its own name

Worker W-392. Branch `hq/p2-s4-login-address-checks`, PR
[AlobarQuest/sds#36](https://github.com/AlobarQuest/sds/pull/36), not merged. Base `a6c9eea`;
`origin/main` hadn't moved at the final push, so there was nothing to merge.

## What I built

`LoginTokenChecker.__init__` and `_https_host` in `src/sds/identity_and_secrets/login_tokens.py`
close sds #35's review follow-ups 1, 2, and 3:

1. **The issuer is judged whole first.** The constructor reads the issuer's host and checks it
   against `HOST` before it reads the keys address or compares the two hosts. A bad host both
   settings share is refused as `Part.ISSUER` ("the issuer is on a lowercase DNS name"), so the
   builder names `login_service`. The keys address keeps its own checks: the same host as the
   issuer, no port, and a plain path. Its own `HOST` test is gone: the keys host must equal the
   issuer's host, which has already passed `HOST`, so that test could never fail.
2. **The issuer's path refuses a dot segment.** A new helper, `_plain_path`, holds the three tests
   the keys address's path used (`PATH`, `without_dot_segments`, and `DOT_SEGMENTS` after
   `unquote`). The issuer's path and the keys address's path both call it, so the test has one
   home. An empty issuer path is still accepted, at the call site. Alobar ID's form,
   `https://<host>/application/o/<slug>/`, is still accepted: the existing
   `test_an_issuer_with_no_path_or_a_plain_one_is_accepted` uses a made-up host and slug, and it
   passes.
3. **A control character is refused before the address is read.** `_https_host` refuses any code
   point below U+0020, or U+007F (`CONTROL_CHARACTERS`), by the part's name, before `urlsplit`.
   The message holds no value.

`_https_host` refuses a port for both addresses, not only the keys address. This doesn't refuse
anything that was accepted before. An issuer with a port could never build a checker, because the
keys address had to match the issuer's host and port, and a port on the keys address was already
refused. The change removes a special case and gives the refusal the issuer's name.

The module docstring and `_https_host`'s docstring now say what the constructor refuses, and in
what order.

## Tests and checks

Tests came first for the three gaps. Before the code change, 27 of the new cases failed, each for
the gap it targets. The `\x7f` cases already passed, because `PATH` refuses that character; they
stay as cover. `test_rule_32.py` didn't come first: I wrote it after the code, then ran it against
the reverted source, where all 4 of its first cases failed.

A second commit (`2775285`) adds cases the advisor's review asked for. A leading control character
that `str.strip()` keeps (U+0001 or U+0002) was accepted at `a6c9eea`, because `urlsplit` drops it,
and no case had pinned it. An issuer with a port had a part test but no test that its message
holds no value. I ran all 40 new cases in `tests/identity_and_secrets` against the reverted source:
37 failed there, and the 3 `\x7f` cases passed, as described earlier. All 40 pass on the new
checker.

- **`make check`** with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_392` on `3561ecc`:
  `all checks: passed`, 3,699 tests collected, 3,698 passed. On `2775285`: `all checks: passed`,
  3,705 tests collected, 3,704 passed. In both runs, the one recorded failure is rule 2's
  listed test, `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`,
  as before.
- **Collected count:** 3,665 at `a6c9eea`, and 3,705 after. The 40 new tests are 18 in
  `test_login_tokens.py` (41 to 59), 7 in `test_rule_20.py` (15 to 22), 9 in `test_rule_23.py`
  (33 to 42), and 6 in the new `test_rule_32.py`. I counted the base files by collecting them at
  `a6c9eea`.
- **`code-standards risk`:** `high-risk`. It matched `auth` and `secrets` on `login_tokens.py`
  and the tests.
- **`/code-review`** (medium): four findings. None needed a change; see the following self-review
  and follow-ups.
- **`vendor-review`:** 2 of 2 seats succeeded. Claude and Codex both approve, and no finding was
  kept. agy is off by configuration. The proof gate dropped Claude's one finding (a bare `?` or
  `#`) because it cites line 313, which this change doesn't touch. That finding is follow-up 1.
- **CI:** the `make check` workflow on PR #36. See the following CI section.
- **`vendor-review` and `/code-review` ran on `3561ecc`.** The later commits add tests and this
  report only; `login_tokens.py` is unchanged since.

My first `make check` run failed on tests because the database `sds_test_hq_w_392` didn't exist.
I created it with `createdb` and reran the check. The failed run was also started while I was
editing files, so I didn't use its count.

### CI

- `3561ecc`, the code commit: succeeded,
  [run 46814133978](https://github.com/AlobarQuest/sds/actions/runs/46814133978), with
  `all checks: passed` and 3,699 tests collected, 3,698 passed.
- `2775285`, the last commit with code or tests: succeeded,
  [run 46816883933](https://github.com/AlobarQuest/sds/actions/runs/46816883933), with
  `all checks: passed` and 3,705 tests collected, 3,704 passed.

The last commit changes only this report, which the words check leaves out. I confirmed its CI run
before exiting; HQ can read it on the PR.

## Files changed

- `src/sds/identity_and_secrets/login_tokens.py`: the constructor, `_https_host`, the new
  `_plain_path` and `CONTROL_CHARACTERS`, and the docstrings.
- `tests/identity_and_secrets/test_login_tokens.py`: new refused cases for each gap, and a test
  that a bad host both addresses share is refused as the issuer's.
- `tests/identity_and_secrets/test_rule_20.py`: an issuer with a dot segment, and a bad shared
  host, are named `login_service`. An uppercase issuer host and a control character in either
  address are named by their setting.
- `tests/identity_and_secrets/test_rule_23.py`: those refusals, and an issuer with a port, don't
  hold the refused value,
  checked in the message, its arguments, the error's attributes, and its cause.
- `tests/identity_and_secrets/test_rule_32.py` (new): an address the checker would read as
  another one, because reading it drops a character (inside it or leading) or its path resolves to
  another path, refuses.
- `docs/superpowers/reports/p2-s4-login-address-checks-report.md`: this report.

`login_settings.py`, `outbound.py`, and `recorded_failures.toml` are unchanged.

## Self-review

- **Order.** Every issuer check runs before any keys-address check, so a refusal that could name
  either part names the issuer. Within an address, the control-character test runs before
  `urlsplit`, so nothing is read with a character dropped.
- **The `/code-review` finding about the issuer's port** said this change narrows what an issuer
  can be. It doesn't: as the preceding section explains, an issuer with a port was already
  refused, only under the keys address's name.
- **Leading or trailing whitespace** (a `/code-review` nit) is still refused by the existing
  `strip()` test, with the general "is an https:// address" message. It's refused either way, so
  I left it.
- **`_plain_path` keeps all three tests** the handoff named. As far as I can tell,
  `without_dot_segments(path) == path` never fails when the `unquote` test passes: any `.` or
  `..` segment that the first resolves is also a segment the second sees. I kept it because the
  handoff names the three tests and the keys address had them; see follow-up 3.

## Concerns

- **A log outside the worktree.** My first `make check` wrote its log to `/tmp/w392-base.log`,
  outside the worktree, which the handoff disallows. It held test output only, no credential, and
  I deleted it. Later logs went to `.venv/` in the worktree, which git ignores.

- **The control-character test has two homes.** `kinds.py`'s `HttpsAddress` refuses control
  characters with its own, broader, private pattern (`_ADDRESS_CHARACTERS` and
  `_ENCODED_CONTROL`), and this change adds `CONTROL_CHARACTERS` to `login_tokens.py`. The handoff
  defines a control character narrowly and puts `kinds.py` out of scope, so I couldn't share one
  pattern. That conflicts with build quality 1; see follow-up 2.
- **No standard covers address parsing.** The handoff's Code Brain rules (3, 4, 5) cover logging,
  exceptions, and secrets. None says how to read an address safely, so the constructor's checks
  follow the handoff and the outbound guard's existing tests.

## Follow-ups

1. **A bare `?` or `#` is accepted when the checker is built directly** (pre-existing; found by
   `/code-review` and the Claude seat). `https://login.example.test/jwks/?` passes, because
   `urlsplit` gives an empty query and an empty fragment, which the test reads as none.
   `HttpsAddress` refuses `?` and `#`, so a configured instance can't reach it. The effect of an
   issuer like this is that every token is refused, not that more are accepted. A fix is to refuse
   `?` and `#` in the raw address before `urlsplit`, as the control-character test does.
2. **One home for "a control character."** Share one definition between `kinds.py` and
   `login_tokens.py`, or decide that each keeps its own because they differ (the kind also refuses
   an escaped control character, and non-ASCII). It needs a change to `kinds.py`.
3. **`_plain_path` may hold a redundant test.** If HQ agrees that the `without_dot_segments` test
   can't fail once the `unquote` test passes, drop it (build quality 6). The guard's
   `_judged_path` resolves rather than refuses, and doesn't share the helper.
4. **C1 controls and U+2028 or U+2029** (a `/code-review` nit) aren't named as control
   characters. They're still refused, by `PATH` or `HOST`, under another message. The handoff's
   definition leaves them out.
5. #29's follow-ups 1 to 3 are unchanged, as the handoff says.

## Reported choices

- I put `_plain_path` in `login_tokens.py`, not `outbound.py`. Only the checker uses it, and the
  guard resolves dot segments instead of refusing them.
- I refused a port for both addresses in `_https_host`, which removed the keys-address special
  case. The issuer's refusal message for a bad host is "the issuer is on a lowercase DNS name",
  since the port now has its own refusal.
- I added `test_rule_32.py` in this area, because the handoff names rule 32 for every refusal and
  the area had no rule 32 test.

## Rules followed

- **Rule 20** (an instance checks its settings when it starts, and names a bad one): each new
  refusal names its part, and the builder maps it to its setting. `test_rule_20.py` shows an issuer
  with a dot segment and a bad host both addresses share are named `login_service`. It also shows
  an uppercase issuer host and a control character in either address are named by their setting.
- **Rule 23** (a secret never appears in a log or the record): every new refusal message is fixed
  text. `test_rule_23.py` shows no refused value appears in the message, its arguments, the
  error's attributes, or its cause. Nothing logs.
- **Rule 32** (a setting can only narrow, and one that can't be read refuses): each change only
  refuses more, and an address the checker would read as another one refuses
  (`test_rule_32.py`). No accepted form widens; Alobar ID's issuer form stays accepted.
- **Rule 30** (what arrives from outside is checked before it's used): the addresses are checked,
  control characters first, before they're read or used to fetch keys.
- **Rule 12** (an instance holds only its own client's secrets), **rule 26** (each part has only
  the access its job needs), and **rule 19** (a member's app can't reach its instance): the
  checker still fetches only from the issuer's host, at one path, with no credential. This change
  only narrows which addresses it accepts.
- **Rules 1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 14, 15, 16, 18, 21, 24, 27, 28, 31, 33, 34, 35, and
  36**: don't apply. This change adds no stage, record entry, approval, directive, release, or
  rotation, and no instance-specific code. Rule 11 and rule 31's actor and approval handling in
  `check` is unchanged.
- **Build quality 1** (one home): the path test is one helper, `_plain_path`, for both parts. The
  control-character definition has a second home in `kinds.py`; see Concerns.
- **Build quality 2** (three answers): the checker's answers are unchanged. A constructor refusal
  raises; it's never read as fine.
- **Build quality 3** (one part, one job): `_https_host` reads an address, `_plain_path` judges a
  path, and the constructor orders them.
- **Build quality 4** (a stated contract that something checks): the constructor's contract is
  `CheckerRefusedError` with `part`. The tests check `part` on every new refusal.
- **Build quality 5** (tests prove behavior and run): each new case failed before the code and
  passes after; `make check` runs them.
- **Build quality 6** (nothing dead): the keys address's `HOST` test, which couldn't fail, and
  `_https_host`'s keys-only port case are gone. One test in `_plain_path` may be redundant; see
  follow-up 3.
- **Build quality 7** (a document says what the code does): the module docstring and
  `_https_host`'s docstring describe the new checks and their order.
- **Build quality 8** (a standard that matters is checked by a machine): the refusals are checked
  by the tests in `make check`, which blocks.

## Standards followed

- **Code Brain 3** (structured JSON logs to stdout): no logging was added, so it doesn't apply.
- **Code Brain 4** (never swallow an exception silently): each refusal raises
  `CheckerRefusedError` with its part. The one `except ValueError` in `_https_host` is unchanged
  and raises a refusal.
- **Code Brain 5** (never log secrets): no setting's value appears in a refusal message, and the
  rule 23 tests check that. Nothing logs.
- **Code standards** (`~/Developer/code-standards/STANDARDS.md`): Ruff lint, format, and types
  pass. No suppression comment was added, and no dependency.
