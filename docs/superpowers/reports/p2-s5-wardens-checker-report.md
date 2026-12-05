Outcome: done

# Report: the Warden's login settings and checker, and one home for the cancel's and close's steps (p2-s5-wardens-checker)

Worker W-449. Branch `hq/p2-s5-wardens-checker`, from `origin/main` at `e25b33a` (main hasn't moved
since; merging `origin/main` was a no-op). PR against `main`, not merged.

## What I built

HQ's seven choices, as written:

1. **Two settings, in their own tuple.** `login_settings.py` adds `WARDENS_VIEW` (`wardens_view`)
   and `WARDENS_LOGIN` (`wardens_login`), both `BoundedName` with `longest=LONGEST_NAME`, with the
   meanings HQ gave. `WARDENS_LOGIN_SETTINGS = (LOGIN_SERVICE, PUBLISHED_KEYS, WARDENS_VIEW,
   WARDENS_LOGIN)` and `WARDENS_SETTING_OF` (issuer and keys address to the shared two, audience to
   `WARDENS_VIEW`, login to `WARDENS_LOGIN`). `LOGIN_SETTINGS`, `SETTING_OF`, and the `LOGIN`
   setting's meaning are unchanged.
2. **One login service.** The module docstring says it: in Phase 2 the login service is Alobar ID,
   the Warden signs in to the system-wide view through it too, so the Warden's checker shares the
   login service and its published keys.
3. **The checker names the person it checks for.** `LoginTokenChecker` takes a required keyword
   `person: ActorKind`. Anything that isn't an `ActorKind` in `PEOPLE` is refused when it's built,
   with `CheckerRefusedError` and no part, in a fixed text that never repeats the value. It's
   judged after the four parts, so "the issuer is judged first" stays true. `_PERSON` is gone; the
   answer names `self._person`. All 19 call sites pass `person=ActorKind.PERSON_AT_THE_CLIENT`
   (1 in `login_settings.py`, through the shared helper; 18 in tests: `conftest.py` 1,
   `test_rule_23.py` 2, `test_rule_32.py` 6, `test_login_tokens.py` 5, `test_rule_7.py` 1,
   `test_address_characters.py` 3). No assertion changed; three test files gained the
   `ActorKind` import, and Ruff's formatter rewrapped the longer calls.
4. **A builder for the Warden's checker.** `wardens_login_token_checker(settings, outbound)` beside
   `login_token_checker`. Both call one helper, `_checker(settings, outbound, setting_of, person)`,
   which reads each part's value from `setting_of` and maps a refusal's part to its setting through
   the same map, so a bad Warden's audience names `wardens_view`. The helper calls the module-level
   `LoginTokenChecker`, so the existing monkeypatch test still drives it.
5. **Refusal texts true from both checkers.** `Refusal.NOT_FOR_THIS_CHANGE_MANAGER` is
   `NOT_FOR_THIS_AUDIENCE`, "it wasn't made for the one audience this check accepts";
   `NOT_THE_LOGIN` keeps its name, with "it doesn't name the one login this check accepts". The
   words check accepted "audience". Pre-authorized test edits, each a rename only:
   - `tests/identity_and_secrets/test_login_tokens.py:168-169` (two uses of the name).
   - `tests/identity_and_secrets/test_rule_31.py:101, 107, 133`.
   - `tests/identity_and_secrets/test_login_settings.py:53`.
   - The grep found no other hit in `tests` for either old text.
6. **One home: `orchestrator/one_act.py`.** It holds `Arrival` (work, token, at), `Act` (the act's
   name, its arrival type, its entry type, the `may` function, the `Place` field that holds its
   entry, and the refusal for an entry the record won't take), `take`, `_checked`, `_place`,
   `_after_adding`, and `KEY_COLUMNS`. `cancel_my_work` and `close_the_work` keep their public
   functions and arrivals (`CancelArrival` and `CloseArrival`, each a frozen dataclass subclass of
   `Arrival` with the same three fields), and each is a one-line call to `take` with its `Act`.
   `_may_cancel` and `_may_close` stay in their paths. The not-yet-in-the-flow sentence is "the work
   hasn't entered the flow, so where it stands can't be read" for both. Grep: no test compares
   "its door can't be read yet" (`test_cancel_my_work.py:109` is another test's docstring, and
   `:104` checks only "hasn't entered the flow"), so no test edit was needed.
   `decide/add_an_answer.py:183` is untouched.
7. **#85 follow-ups 2, 3, 5.** (2) `test_the_same_close_from_the_same_warden_again_adds_nothing` is
   removed; `close/test_rule_28.py::test_rule_28_the_same_close_again_adds_nothing` covers it. (3)
   `cancelling._ended` is `_refusal_once_ended`, and its local variable in `refusal_to_cancel` is
   `refusal`. (5) `cancel/test_rule_11.py` builds the answer with `TokenAnswer(Checked.WHO_IT_IS,
   actor=flow.warden)`, with no `object.__setattr__` and no comment; the assertions are unchanged.

The docstrings say what the code does (quality 7): `login_tokens.py` (one person per checker, the
one audience), `login_settings.py` (the Warden's settings, one login service), and the identity and
secrets area's `__init__.py` (its Takes in and Gives out text for the checker and the settings).

### Small choices I made

- `take` holds the whole path body, not only the three helpers HQ named: the two public functions'
  bodies were the same lines. Each path's answers are unchanged; every cancel and close test passes
  unedited apart from the follow-ups.
- The person kind that `who_asked` expects is an explicit `Act` field, `by`, as choice 6 says. An
  `Act` refuses, when it's built, a `by` that isn't its entry's one `by_whom` kind, and an
  `ended_as` that isn't a field of `Place` (`tests/orchestrator/test_one_act.py`). A suggestion for
  HQ: `by` could be read from the entry's `by_whom`, so the fact has one home; I didn't, because the
  handoff names it as a parameter.
- The act's name ("cancel" or "close") is a field, because `_after_adding`'s answers name it.
- `Arrival` is a frozen dataclass base, so pyright can read the three fields after the exact-type
  check without a suppression comment.
- The Warden's tests sit in `tests/identity_and_secrets/wardens_login/`, because that area already
  has `test_rule_7.py`, `test_rule_20.py`, `test_rule_23.py`, and `test_rule_32.py`.

## Tests and checks run

Written before the code they guard, and first run once it existed:

- `wardens_login/test_wardens_login_settings.py`: the two settings, their kinds, names, and limit;
  `LOGIN_SETTINGS` still the four; `WARDENS_SETTING_OF`; the Warden's checker names
  `Actor(ActorKind.WARDEN, <wardens_login>)`; the client's checker still names a person at the
  client; each Warden's value comes from its setting; a refusal names `WARDENS_SETTING_OF`'s setting
  whatever its wording; missing settings aren't used; a refusal with no part is raised as it is.
- `wardens_login/test_rule_7.py`: D-128 B over A (client's audience with the Warden's login is
  `NOT_FOR_THIS_AUDIENCE`); a client's token refused by the Warden's checker; a Warden's token
  refused by the client's checker; the Warden's audience with the client's login is
  `NOT_THE_LOGIN`; only the Warden's one login is accepted.
- `wardens_login/test_rule_20.py`: a missing or malformed `wardens_view` or `wardens_login` refuses
  naming it when read; a value only the checker refuses names the Warden's setting.
- `wardens_login/test_rule_32.py`: a value that isn't a name as text refuses, naming the setting.
- `wardens_login/test_rule_23.py`: the Warden's builder never repeats a setting's value or a token;
  it mirrors `test_rule_23.py`'s builder cases (keys address on another host, with `..` or `%2e%2e`;
  an issuer with a backslash, `..`, or `%2e%2e`; a bad host both addresses share).
- `tests/orchestrator/test_one_act.py`: an `Act` with a `by` other than its entry's kind, or an
  `ended_as` that isn't a `Place` field, is refused when it's built.
- `wardens_login/test_the_person_checked_for.py`: a person kind outside `PEOPLE` (and a string,
  None, a list) is refused when built, with no part and without repeating it; `person` is
  required; a checker names the kind it was built for.

`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_449 make check`: `all checks: passed`, with
7,172 tests collected and passed (base 7,106: 67 added, 1 removed). Lint, format, types, recorded
failures (0 failed), areas, words, secrets, and secret files all passed.

PR #87's CI (`make check`, run 47559173532, at `ff93f06`): `all checks: passed`, 7,172 tests
collected and passed, in 8m18s. This commit changes only this report.

## Reviews

- `code-standards risk`: `high-risk` (auth and secrets paths).
- `/code-review` (high): four findings. Fixed: `CancelArrival` and `CloseArrival` weren't frozen
  for new attribute names as plain subclasses; each is now `@dataclass(frozen=True)`. Not changed:
  equal Warden and client settings (left out by the handoff; see concerns); the cancel's
  not-yet-in-the-flow text (pre-authorized by choice 6); the removed close test (covered by
  `close/test_rule_28.py`).
- `vendor-review` (review directory `/tmp/vr-w449-Zstz/review`): complete, 2 of 2 seats ran;
  agy off by configuration. Codex: approve, no findings. Claude seat: two findings, both kept.
  - [medium] Equal Warden and client settings: **reproduced**. With `wardens_view` set to the
    client's audience and `wardens_login` to the client's login, the Warden's checker names a
    client's token `Actor(WARDEN, ...)` (repro in `<dir>/repro/test_equal_settings.py`, run with the
    repo's pytest through a copy beside the Warden's conftest, removed after). Not fixed: the
    handoff leaves this check out. See concerns.
  - [low] `one_act` reads the ended entry with `getattr` by a field name: cited, latent; both acts
    use real field names and their stored-path tests cover them.
  Codex approved. My Claude seat's verdict was `needs-attention`, for the reproduced
  equal-settings finding, which the handoff leaves to HQ. After the review, `Act` gained its
  explicit `by` field and its two build-time checks, which close the low finding.
- `/code-review` (high), rerun on `origin/main...HEAD` after those changes: five nits. Three repeat
  the first run's (equal settings, the removed close test, the cancel's reason text). New: the two
  tuples can't be declared together as they are (see concerns), and `one_act._checked`'s
  `isinstance(arrived, Arrival)` is there only for pyright; an `Act` with another `arrival` class
  would refuse every arrival as not a request. Both acts use their own `Arrival` subclass, so I left
  it.

## Files changed

- `src/sds/identity_and_secrets/login_settings.py`, `login_tokens.py`, `__init__.py` (docstring).
- `src/sds/orchestrator/one_act.py` (new), `cancel_my_work.py`, `close_the_work.py`,
  `cancelling.py` (the rename only).
- Call-site and pre-authorized test edits: `tests/identity_and_secrets/conftest.py`,
  `test_address_characters.py`, `test_login_settings.py`, `test_login_tokens.py`,
  `test_rule_23.py`, `test_rule_31.py`, `test_rule_32.py`, `test_rule_7.py`;
  `tests/orchestrator/cancel/test_rule_11.py`; `tests/orchestrator/close/test_close_the_work.py`.
- New: `tests/identity_and_secrets/wardens_login/` with a `conftest.py` (the Warden's made-up
  values, a reader fixture, the Warden's checker, and a Warden's token; no existing fixture gave
  them) and six test files; `tests/orchestrator/test_one_act.py`.
- `src/sds/orchestrator/__init__.py` isn't changed: its text about the two paths is still true.

## Self-review

- Every refusal is a fixed text; the builder adds only a setting's name.
- The Warden's settings add no state and no log line; nothing else reads them yet.
- `one_act._after_adding` reads the ended entry with `getattr(place, act.ended_as)`; an `Act` whose
  `ended_as` isn't a `Place` field is refused when it's built, so the read can't miss.

## Concerns

- **Equal settings.** Nothing refuses a `wardens_view` equal to `change_manager` together with a
  `wardens_login` equal to `login`. With both equal, a client's token passes the Warden's checker
  and is named the Warden. The handoff leaves this out because the model doesn't say, so I built no
  check. Both `/code-review` and my vendor-review seat flagged it. It's HQ's to decide, probably
  with the store's wiring piece, which reads both sets of settings at start.
- **Declaring both sets.** `LOGIN_SETTINGS` and `WARDENS_LOGIN_SETTINGS` share `login_service` and
  `login_service_published_keys`, so `Declarations(LOGIN_SETTINGS + WARDENS_LOGIN_SETTINGS)` refuses
  them as declared twice. The wiring piece needs the union without repeats (for example,
  `LOGIN_SETTINGS + (WARDENS_VIEW, WARDENS_LOGIN)`); wiring is left out here, so I exported none.
- `KEY_COLUMNS` is still computed twice: in `one_act.py` and in `decide/add_an_answer.py`, which I
  don't own.
- The `identity_and_secrets/__init__.py` docstring edit is a docstring, not an export; the handoff
  said "exports only". #85 (`374452b`) edited `orchestrator/__init__.py`'s docstring in the same
  way, and quality 7 needs it.

## Rules followed

- **1, 2, 8, 31** (Decide): not touched. Nothing approves, sets a directive, or records an approval.
- **7**: the Warden's checker accepts only the Warden's audience and login, and the client's checker
  refuses the Warden's token (`wardens_login/test_rule_7.py`). The close adds no approval, as before.
- **4, 5, 6**: no new path or stage; the cancel and close answers are unchanged.
- **21**: no wait is added; the paths' retries are as before.
- **30**: the token is checked first, then the fields, in the shared `_checked`; the Warden's
  settings are checked when read and when the checker is built.
- **11**: each checker names the kind it was built for; each entry names who the checker names.
- **28**: the paths only add; the close's rule 28 test covers the removed test.
- **12, 19, 24, 26, 33**: not touched; no secret store, app access, exposure path, access grant, or
  dependency is added.
- **23**: no refusal repeats a value or a token (`wardens_login/test_rule_23.py`).
- **14**: the Warden's checker is settings, the same code in every instance.
- **15**: not touched; nothing in instance creation changes.
- **20**: a missing or bad Warden's setting refuses, naming it (`wardens_login/test_rule_20.py`).
- **32**: a Warden's setting that can't be read refuses (`wardens_login/test_rule_32.py`); the
  settings only narrow who is accepted.
- **35**: not touched; the Warden's stop is as before.

## Build qualities

1. One home: the part-to-setting map drives both the reads and the refusal names; the cancel's and
   close's steps live in `one_act.py`; the kind each act expects comes from its entry's `by_whom`.
2. The checker keeps its three answers; nothing new reports couldn't check as fine.
3. `one_act.py` does one job, in 159 lines.
4. `ChecksALogin` and the `Act` fields are the contract; pyright and the tests check them.
5. 67 new tests, all collected and run.
6. `_PERSON`, the duplicated helpers, the repeated close test, and the `object.__setattr__` are
   gone.
7. Docstrings updated to match.
8. No standard added here.

## Standards followed

- **Code Brain 4**: no exception is swallowed; each `except` in the moved code keeps its comment and
  becomes an answer.
- **Code Brain 5**: no refusal repeats a token or a setting's value (rule 23 tests).
- **Code Brain 3**: no log line added.
- **Code Brain 8**: errors are named by type only, as before.
- **Road `auth`**: the login service is Alobar ID, named in `login_settings.py`'s docstring.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: Ruff and pyright pass, no
  suppression comments added, `make check` green.
