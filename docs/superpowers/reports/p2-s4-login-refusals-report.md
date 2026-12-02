Outcome: done

# Report: the login token check's refusals name their part by type

Worker W-391. Branch `hq/p2-s4-login-refusals`, PR [AlobarQuest/sds#35](https://github.com/AlobarQuest/sds/pull/35)
(open, not merged). Base `origin/main` at `788d855`; merging origin/main before the push was a no-op.

## What I built

1. **A typed refusal.** `login_tokens.py` gains `Part` (an enum: issuer, keys address, audience,
   login) and `CheckerRefusedError(ValueError)`, which holds `part: Part | None`. Every refusal of
   `LoginTokenChecker.__init__` raises it. The four parts' refusals hold their `Part`; the outbound
   guard's holds `None`. Each message is byte-for-byte the text it was at `788d855` (built from
   `part.value`, which is the same word), and none holds a value. `_https_host` now takes a `Part`.
2. **The builder keys on the part.** `login_settings.py` replaces `_PARTS` (the message-prefix table)
   with `SETTING_OF: dict[Part, Setting]`. `login_token_checker` catches `CheckerRefusedError` only;
   `error.part is None` re-raises it as it is, and any other part becomes a `SettingsRefusedError`
   naming `SETTING_OF[part].name`, with the same problem text as before.
3. **The issuer's path.** The constructor refuses an issuer whose path is not empty and doesn't match
   `PATH` (the keys address's existing path form, from `outbound.py`): message "the issuer has no
   path, or a plain one", part `ISSUER`. It sits beside the keys address's path rule. Alobar ID's form
   (`https://<host>/application/o/<slug>/`) matches `PATH`, so no question was needed.
4. **The overclaiming test.** `test_the_checker_takes_each_value_from_its_setting` is parametrized over
   the issuer, audience, and login, and asserts the exact `Refusal` for each. A new test,
   `test_the_checker_fetches_the_keys_from_their_setting`, covers the fourth setting through the URL
   the guard sent.
5. **Cosmetic.** The instance area's `__init__.py` statement is rewrapped; the whitespace-normalized
   text is identical (checked by script).
6. **Area statement.** The identity and secrets statement says the builder gives "a refusal that names
   the setting the checker refuses and never its value". That is still true and doesn't describe the
   mapping, so it is unchanged. The module docstrings of `login_tokens.py` and `login_settings.py`
   describe the typed refusal and the issuer path rule (build quality 7).

## Reported choices

- **A pathless issuer is still accepted.** `PATH` requires a leading `/`, so applying it as it is
  would refuse `https://host`, which `788d855` accepts and HQ didn't ask to refuse. The rule is
  "empty, or `PATH`", pinned by `test_an_issuer_with_no_path_or_a_plain_one_is_accepted`.
- **What `PATH` narrows beyond the backslash.** Besides `\`, an issuer path can no longer hold
  `"`, `<`, `>`, `^`, `` ` ``, `{`, `|`, `}`, or a `%` not followed by two hex digits. None can be in
  an issuer a login service publishes as a URL. Given straight to the constructor, not through the
  settings kind, an issuer path with an interior space, a bracket, a non-ASCII character, or a
  control character `urlsplit` keeps is also refused now.
- **The `ValueError` stop condition didn't apply.** The builder is the constructor's only caller in
  `src` (grep at `788d855`), and `CheckerRefusedError` is still a `ValueError`, so no caller broke.
- **No dot-segment rule on the issuer.** The keys address's dot-segment test was not added to the
  issuer: the handoff asked about the backslash only, and the keys path is fetched through the guard,
  while the issuer is only compared with a token's `iss`. See follow-ups.
- **Name and placement.** `CheckerRefusedError` follows `SettingsRefusedError`'s naming; `Refusal`
  and `Refused` were already taken in the module. `SETTING_OF` is public because a test asserts it
  covers every `Part` and every login setting.

## Tests and checks

- Tests first: the new rule 20 and rule 23 tests failed with `DID NOT RAISE SettingsRefusedError`
  before the code; the other new tests failed at import (`CheckerRefusedError` didn't exist).
- `make check` with `SDS_TEST_DATABASE` naming `sds_test_hq_w_391` (local PostgreSQL, created for this
  run), on `3848462`: `all checks: passed`. lint, format, types, areas, words, and secrets passed;
  `tests: passed (3665 tests collected, 3664 passed)`; the one recorded failure is the existing
  `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`.
  My first runs failed on lint (a line I'd joined), types (an `Optional` access), and words (the
  listed word in two docstrings). One of them also gave `tests: failed (3665 tests collected, 3602
  passed)`: the failures were `tests/checks/test_make_check.py` tests
  (`test_the_clean_tree_is_passed`, `test_lint_is_failed`), which run the checks on the working tree
  and saw my lint error. All were fixed before the passing run.
- Collected count: **3,651 before, 3,665 after** (+14).
- `code-standards risk`: `high-risk` (auth and secrets rules match the identity files), as expected.
- `/code-review` (high): five findings, no code change made. (1) A host both settings share but that
  `HOST` refuses is named as the keys address, not the issuer: pre-existing at `788d855`, follow-up.
  (2) `urlsplit` drops tab, CR, and LF, so a directly constructed issuer holding one passes the path
  rule; the `HttpsAddress` kind refuses those when settings are read, so it can't arrive through the
  builder: follow-up. (3) No issuer dot-segment rule: reported choice. (4) The instance rewrap is out
  of area: it's in the handoff's scope. (5) `SETTING_OF` is public, and sds #34's report still
  describes `_PARTS`: the old report is a record of that change and outside my scope.
- `vendor-review` (output `/tmp/vendor-review-ve3yka18`): **2 of 2 seats succeeded; agy off by
  configuration.** Claude: approve, 1 of 2 findings kept (the bad-host finding was dropped as citing
  lines outside the changed hunks). Codex: approve, no findings. Kept finding, low, `reproduced`
  (claude): `login_tokens.py:179`, the issuer path accepts `/a/../b/`. Reproduction
  `/tmp/vendor-review-ve3yka18/repro/test_issuer_dot_segment.py` failed with
  `DID NOT RAISE CheckerRefusedError`. This is the reported choice; see follow-ups.
- CI: [run 46805477914](https://github.com/AlobarQuest/sds/actions/runs/46805477914) on `3848462`, the
  last code commit: `success`. The commit that first added this report, `43f68f4`:
  [run 46807559181](https://github.com/AlobarQuest/sds/actions/runs/46807559181), `success`. The
  report's last correction is on the PR.

## Files changed

- `src/sds/identity_and_secrets/login_tokens.py`: `Part`, `CheckerRefusedError`, the constructor's
  refusals and issuer path rule, `_https_host`, the module docstring.
- `src/sds/identity_and_secrets/login_settings.py`: `SETTING_OF` replaces `_PARTS`; the builder; the
  module docstring.
- `src/sds/instance/__init__.py`: rewrap only.
- `tests/identity_and_secrets/test_login_tokens.py`, `test_login_settings.py`, `test_rule_20.py`,
  `test_rule_23.py`.

## Self-review

- The two tests that build `Settings` through its private tuple are unchanged; the new rule 20 and
  rule 23 issuer tests read the settings from a configuration file, with the backslash doubled for
  TOML.
- `check`, its four checks, and its answers are untouched. No file outside the scope was changed;
  `recorded_failures.toml` is unchanged. No dependency was added.
- The builder's mapping is proved without message parsing: a stub constructor raises each `Part` with
  made-up wording, and the right setting is named.

## Concerns

- While restarting `make check`, I ran `pkill -f "make check"` twice. That pattern matches every
  `make check` on this machine, so it could have stopped another worker's run.
- Throwaway check output went to `/tmp/w391-check*.txt`, outside the worktree; I removed them after
  reading. The vendor review's directory, `/tmp/vendor-review-ve3yka18`, is the tool's own choice.
- None blocking. The bad-host blame (review finding 1) predates this change, but the builder now
  relies on the part, so a wrong part is a wrong setting name (rule 20).

## Follow-ups

1. Check `HOST` on the issuer's host first and refuse with `Part.ISSUER`, so a bad shared host names
   `login_service` (rule 20).
2. Decide whether the issuer's path also refuses dot segments, as the keys address's does
   (reproduced by vendor review).
3. Refuse a control character in an issuer or keys address given straight to the constructor
   (`urlsplit` strips tab, CR, and LF); the settings kind already refuses them.

## Rules followed

- **20:** a backslash in the issuer's path is refused when the checker is built, and the refusal names
  `login_service` (`test_rule_20_an_issuer_with_a_backslash_in_its_path_is_named`). Every part's
  refusal names its setting by type, so rewording a message can't stop it naming the setting.
- **23:** no refusal holds a value: the messages are fixed, and the error holds only the message and
  the part (`test_rule_23_an_issuer_the_checker_refuses_is_named_without_its_value` checks the text,
  the args, and the error's attributes).
- **32:** the issuer path rule only narrows; a pathless issuer and Alobar ID's form stay accepted.
- **30:** the issuer setting is checked before use, now including its path.
- **7, 11, 31:** the checker's checks and the actor it names are unchanged.
- **12, 26:** the checker still fetches keys only through the outbound guard, with no credential.
- **1, 2, 4, 5, 6, 8, 9, 10, 14, 15, 16, 18, 19, 21, 24, 27, 28, 33, 34, 35, 36:** not touched by
  this change; no flow, record, release, or instance behavior changed.
- **Build quality 1:** the path form has one home (`PATH`); each part's setting has one home
  (`SETTING_OF`).
- **Build quality 2:** no check's answers changed.
- **Build quality 3:** each part stays small; the builder's catch is three lines.
- **Build quality 4:** the constructor and builder talk through `CheckerRefusedError.part`, and tests
  check every `Part` maps to a setting and that wording doesn't matter.
- **Build quality 5:** each new behavior has a test that failed first.
- **Build quality 6:** `_PARTS` and its comment are removed.
- **Build quality 7:** both module docstrings say what the code does.
- **Build quality 8:** no new standard needed a check.

## Standards followed

- **Code Brain 3 (structured JSON logs):** no logging added.
- **Code Brain 4 (never swallow an exception):** a refusal with no part is re-raised as it is; the
  builder catches only `CheckerRefusedError`.
- **Code Brain 5 (never log secrets):** no value appears in a refusal message, its args, or its
  attributes; nothing logs.
