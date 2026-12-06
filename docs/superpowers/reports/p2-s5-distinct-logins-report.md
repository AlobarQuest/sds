Outcome: done

# Report: the Warden's login settings and the client's can't be equal (p2-s5-distinct-logins)

Worker W-465. Branch `hq/p2-s5-distinct-logins`, from `b7991c0`. PR against `main`, not merged.

## What I built

HQ's four choices, as written:

1. **One six-setting tuple.** `login_settings.py` exports `EVERY_LOGIN_SETTING = (*LOGIN_SETTINGS,
   WARDENS_VIEW, WARDENS_LOGIN)`: the six settings the two checkers read, each once, so
   `Declarations(EVERY_LOGIN_SETTING)` accepts them. `LOGIN_SETTINGS`, `WARDENS_LOGIN_SETTINGS`,
   `SETTING_OF`, `WARDENS_SETTING_OF`, and both builders are unchanged.
2. **One check function.** `check_the_logins_differ(settings: Settings) -> None`, beside the
   builders. It compares `wardens_view` with `change_manager` and `wardens_login` with `login` by
   exact string equality (`==`), and raises one `SettingsRefusedError` with one problem for each
   equal pair: `"wardens_view: it's the same as change_manager"` and
   `"wardens_login: it's the same as login"`. Either pair equal refuses; both give both problems.
   The pairs are one private table, `_MUST_DIFFER`.
3. **A missing setting isn't quiet.** On a `Settings` that doesn't declare all six, the function
   raises `LookupError` naming the missing settings (names only), before comparing anything.
4. **No caller.** Nothing in `src` calls the check. The module docstring says the check exists and
   that the instance's start runs it, on settings that declare `EVERY_LOGIN_SETTING`, before
   building either checker. The start path and its rule 20 start test belong to the store's wiring
   piece; rule 20 isn't held at a start by this change.

`identity_and_secrets/__init__.py`: two sentences added to the login settings paragraph of the
docstring's "Gives out" part. The package has no exports, so none changed.

## Small choices I made

- **Names:** `EVERY_LOGIN_SETTING` for the tuple, `check_the_logins_differ` (HQ's example) for the
  function. Both use the glossary's "login" and "setting" and plain words otherwise; the words check
  passed.
- **All six, not four, for the missing check.** The handoff says a `Settings` that doesn't declare
  all six raises. `value_of` raises only for the four the check reads, so the function checks all
  six against `settings.declared` first. Its message is `"<names>: not among the declared
  settings"`, close to `value_of`'s own wording; the code review noted the two wordings differ (nit).
- **The trailing-space test builds `Settings` directly.** A trailing space is refused when a
  configuration file is read (I confirmed: `wardens_view: it's outside what the code allows ...`),
  so that test can't use the file fixture. It shows the check itself trims nothing.
- **The case test cites why exact is right.** The checkers hand `aud` and `sub` to PyJWT
  (`login_tokens._SharedChecks._verified`, with `strict_aud`), which compares them exactly.
- **A rule 7 test beside the exact-text tests.** `distinct_logins/test_rule_7.py` holds the rule's
  test (one login can't be both the client and the Warden: either pair or both equal refuse, naming
  each Warden's setting). `test_distinct_logins.py` pins the exact problem texts for the same three
  cases. The overlap is three cases; I kept both, because the rule test is named by the rule and the
  others pin the wording.
- **New fixture in a new subdirectory.** `tests/identity_and_secrets/distinct_logins/conftest.py`
  reads a configuration file declaring the six: the client's existing made-up lines joined with the
  Warden's. No existing fixture changed.

## Tests and checks

Written before the code; the first run failed on the missing import, then 21 passed.

- `distinct_logins/test_distinct_logins.py` (17): the tuple is the client's four and the Warden's two;
  `Declarations` takes the six, each once; distinct values pass; equal views refuse naming
  `wardens_view` and `change_manager`; equal logins refuse naming `wardens_login` and `login`; both
  equal give both problems in one error; case-only differences pass (three cases); trailing-space
  differences pass (two cases); a `Settings` missing any one of the six raises `LookupError` naming
  it (six cases).
- `distinct_logins/test_rule_7.py` (3): the rule 7 test above.
- `distinct_logins/test_rule_23.py` (1): made-up values built at run time, each asserted absent from
  `str(error)` and from every problem.
- No existing test changed.

`make check` (with `SDS_TEST_DATABASE` naming my own database, `sds_test_hq_w_465`):
`tests: passed (8595 tests collected, 8595 passed ...)`, then `all checks: passed`. Base was 8,574;
the 21 new tests make 8,595. The first local run failed only because `SDS_TEST_DATABASE` wasn't set;
no timing failure appeared. After merging `origin/main` (already up to date), the final local run
gave the same count and `all checks: passed`. PR #103's CI (run 47658379511) gave `tests: passed
(8595 tests collected, 8595 passed ...)` and `all checks: passed`.

## Reviews

- `/code-review` (medium): three findings. (1) The check has no caller in `src` while the docstring
  says the start runs it: deliberate, per HQ's choice 4; the wiring piece owns it. (2) Nit: the
  declared-settings loop overlaps `value_of`'s `LookupError`, with different wording: kept, because
  `value_of` covers only four of the six (see the small choices). (3) Nit: cite that the checkers
  compare exactly: done, in the case test's comment.
- `code-standards risk`: `high-risk` (auth and secrets paths), so `vendor-review` ran.
- `vendor-review` (review directory `/tmp/w465-vr.BBsja0`): complete. Claude and Codex ran; agy was
  off by configuration. Claude approved; Codex said needs-attention. Dropped: 0. Both kept findings
  are the same point, reproduced (`repro/no_caller.sh`: no `.py` file in `src` outside
  `login_settings.py` names `check_the_logins_differ`, exit 1):
  - [high] Codex, `login_settings.py:95-98`: the check isn't run at the instance's start, and no
    start-level test proves equal settings stop the instance.
  - [low] Claude, `login_settings.py:24-26`: the docstring says the start runs it, but no start
    path calls it yet.

  I didn't act on either: HQ's choice 4 says not to wire the check, and the wiring piece owns the
  call and its rule 20 start test. HQ decides whether this counts as approval; I don't call the
  review approved, since Codex's verdict is needs-attention for that reason alone.

## Files changed

- `src/sds/identity_and_secrets/login_settings.py`: the tuple, the check, and the docstring.
- `src/sds/identity_and_secrets/__init__.py`: the docstring's "Gives out" sentences.
- `tests/identity_and_secrets/distinct_logins/conftest.py` (new)
- `tests/identity_and_secrets/distinct_logins/test_distinct_logins.py` (new)
- `tests/identity_and_secrets/distinct_logins/test_rule_7.py` (new)
- `tests/identity_and_secrets/distinct_logins/test_rule_23.py` (new)
- this report.

## Self-review

- The check refuses either pair, not only both, and lists both problems when both are equal.
- No problem or `LookupError` text holds a value; only setting names.
- No case folding or trimming, matching the checkers.
- No file outside the handoff's list changed; no dependency, setting, kind, or migration added.

## Concerns

- Until the wiring piece runs this check at the start, an instance with equal settings isn't
  refused anywhere; the module docstring describes the intended start. HQ chose this.
- The handoff's "Read first" pointed at the model bullets; they agree with the change. No rule and
  standard disagree.

## Rules followed

- **1, 2, 8, 31** (Decide): not touched. Nothing approves, sets a directive, or records an approval.
- **7**: the check refuses settings under which one login would be both the client and the
  Warden, or a token for the client's Change Manager would also be for the Warden's view
  (`distinct_logins/test_rule_7.py`). It's held once the start runs the check.
- **4, 5, 6**: no path or stage is added or changed.
- **21**: no wait is added; the check is a pure function, safe to run again.
- **30**: the check reads settings already checked when read, and adds a check across them.
- **11, 28**: nothing writes to the record.
- **12, 19, 24, 26, 33**: not touched; no secret, app access, exposure path, access grant, or
  dependency is added.
- **23**: no refusal repeats a setting's value (`distinct_logins/test_rule_23.py`).
- **14**: the check is the same code in every instance; only settings differ.
- **15**: not touched.
- **20**: the check names both settings of each bad pair. Rule 20 isn't held at a start yet: no
  start path exists, and the start test belongs to the wiring piece.
- **32**: the check only narrows: it refuses some settings and widens nothing. A missing setting
  raises, never passes.
- **35**: not touched.

## Build qualities

1. One home: the pairs live in `_MUST_DIFFER`; the six in `EVERY_LOGIN_SETTING`, built from
   `LOGIN_SETTINGS` and the Warden's two, not a copy.
2. A missing setting raises; it's never reported as passed.
3. The check is one function of 13 lines.
4. The contract is `check_the_logins_differ(settings) -> None` or `SettingsRefusedError`; the tests
   and pyright check it.
5. 21 new tests, all collected and run.
6. Nothing dead: the check has no `src` caller by HQ's choice, and its tests use it.
7. Both docstrings describe the check and when it runs.
8. No standard added here.

## Standards followed

- **Code Brain 4**: nothing is caught; the check raises by name.
- **Code Brain 5**: no refusal repeats a setting's value (rule 23 test).
- **Code Brain 3**: no log line added.
- **Code Brain 8**: no error text from elsewhere is passed on.
- **Road `auth`**: the login service stays Alobar ID; nothing about it changes.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: Ruff and pyright pass, no
  suppression comments, `make check` green.
