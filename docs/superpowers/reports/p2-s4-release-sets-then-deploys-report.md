Outcome: done

# Report: Release sets a statement's named settings, then deploys (piece P3; D-160 A)

Worker W-553. Branch `hq/p2-s4-release-sets-then-deploys`. Base `8a3797a`, which includes #189
(P1), #191 (P2), and #194 (R2 piece 3). `origin/main` (`a791041`, #195) was merged in before the
push.

## What I built

1. **Release accepts a statement of settings** (`release/stage.py`). `A_STATEMENT` is gone. These
   are each refused by name, before the write is asked, with no call:
   - a statement holding any item that isn't a setting (`A_DATABASE`);
   - a candidate with no commit (`NO_COMMIT`: "the candidate has no commit, and work that changes
     only a setting isn't released until the Warden decides it", D-160 addition 3);
   - a statement setting whose name the landlord can't set (`NOT_A_NAME`);
   - a setting for a member whose app doesn't deploy (`NO_APP`).

   `NO_APP` is checked at the first run, before the health read and the write. It's checked again
   as a guard in `_after_the_merge`, so a footprint that changed between steps never yields a done
   line with the sets skipped.
2. **The values come from the approved proposal version.** `_settings` reads it with
   `place.proposed_here(entries, Stage.PROPOSE, PROPOSED_IN)`, the helper Verify uses, and
   `PROPOSED_IN` is imported from `verify/stage.py`, so it has one home. Each statement setting
   takes that version's value of the same name, in the statement's order. A missing value raises
   `BrokenGuaranteeError(NO_VALUE)`; no stored version raises `BrokenGuaranteeError(NO_VERSION)`.
   `BrokenGuaranteeError` now takes a case (`OFF_ITS_BASE` is the default, and its text is
   unchanged).
3. **After the merge: head, sets, head, deploy** (`release/deploy.py`, and the new
   `release/sets.py` beside it).
   - `deploy.after_the_merge` reads the head, then calls `sets.the_sets`. That gives one `asked`
     a setting:
     - The call's name is `"the set of <name> on the member's app"`, through `after_retries`.
     - It goes to `SECRET_STORE` with `may_act_on=(member,)` and `set_call.ask(part.app, name,
       value)`.
     - Its reply is read with `set_call.read_reply`; `acted_on` is the member only for `SET`.
   - A refused set gives `STUCK` with `SET_REFUSED_LINE`, on the reply's call name.
   - A couldn't check reply whose reason isn't `COULDNT_SET` raises `CouldntCheckError`. After
     three tries, it raises `CouldntCheckError(SET_TRIES_USED)`.
   - After the last set, the head is read again under `HEAD_AGAIN` ("the default branch's head,
     read again after the sets"). A moved head there gives stuck too.
   - A candidate with no settings asks no set and no second head read: its path is unchanged.
4. **"A setting changed but not deployed", derived** (new `release/settings_not_deployed.py`).
   - It finds Release's set calls in the round from the record: module calls to `SECRET_STORE`
     whose ask parses as a set's. A setting counts as set when a reply by the module answers `SET`.
   - It gives `()` when the round has a done line or no set call. It gives None (couldn't check)
     when `merged_but_not_deployed_at` gives None, or when a setting has no reply by the module that
     answers set or refused (no reply yet, a person's reply, the module's own couldn't check, an
     unreadable reply). It never gives "not set" for those.
   - Its readers:
     - The close's account (`stage_account._release`) adds "Release had set <names> and hadn't
       deployed", or "Release couldn't check which settings it had set".
     - The read route gives `setting_changed_but_not_deployed` (`wire.py`, `record_reply.py`),
       true, false, or null. It names no setting and carries no value.
     - Change Manager's reader takes that field in `PLACE_FORM` and `Place`.
   - `not_deployed._done` is now the public `done_in_round`, so the two readers share it.
5. **Docstrings:** `release/__init__.py`, `stage.py`, `deploy.py`, `sets.py`, `not_deployed.py`,
   `settings_not_deployed.py`, the `entries.Stuck` docstring (a refused set; a head moved before or
   after the sets), the `closing.py` docstring, `stage_account.py`, `record_reply.py`, and
   `wire.py`. `watch_and_report/__init__.py` doesn't say Release refuses every statement, so it's
   unchanged.
6. **The name rule's one home:** `propose/setting_value.py` imports
   `landlord_set.is_a_variable_name` and refuses any other name in fixed words: "a setting's name
   isn't one the landlord can set". The area check allows the import; `proposal_version.py` already
   imports from `identity_and_secrets`. Release's own `NOT_A_NAME` check is proven to fire, through
   a statement item the record holds (`test_refused_before_the_merge.py`).

## Tests and checks

- **Collected count.** At the start base (`8a3797a`), `make check` collected 14034. On this branch
  before the merge of #195, it collected 14118 (+84). After item 6's four new propose tests and the
  merge, it collects 14788; `origin/main` alone (`a791041`) collects 14700. So this change adds
  **88 tests**: the new rule and behavior tests listed below, plus four `test_rule_30` name cases at
  Propose. No test is skipped.
- **Final `make check`** (with `SDS_TEST_DATABASE` set to my worktree's database): lint, format,
  types, recorded failures (0), areas, words, secrets, secret files, pins, and exception text each
  pass. `tests` fails: 14788 collected, 13653 passed, and the failures are the host's.
  - **`test_the_clean_tree_is_passed` fails at the base too.** It runs `make check` again, whole,
    in a copy of the repository. In that copy, the record tests that log in as their own roles fail
    with `fe_sendauth: no password supplied`, because this host's `pg_hba` trusts only `devon` over
    TCP. So the copy's `tests` answer is failed. **It fails only on this host, not in CI:** the last
    three `Check` runs on `main` passed (for example run 49020154525 for #195), with CI's
    PostgreSQL service.
  - Once, this test also showed a real lint failure of mine: an E501 in `setting_value.py`'s
    docstring. I fixed it in `7d5866a`.
- **Database-backed fixture tests run locally** (`tests/record/`, `tests/orchestrator/`,
  `tests/release/`, with `SDS_TEST_DATABASE`). Every failure and error is the host's
  `fe_sendauth`: `tests/record/test_migrations.py`, `test_engine.py`, `test_rule_29.py`, the
  `*on PostgreSQL*` cases in `tests/orchestrator/held_updates/`, `cancel/`, and `cancel_held/`, and
  `tests/instance/web/test_health.py` (whose not-ready reads can't log in, so they answer couldn't
  check). CI is the proof for those. Everything else passes.
- **Against the base.** I ran the 47 new rule tests on the base's source. Only the new names were
  added on top (the new modules, the wire constant, and the new stage constants), with the base's
  `stage.py`, `deploy.py`, account, reply, and reader behavior. **All 47 failed**, each on the
  base's behavior: Release raised `NotReleasableError` ("the candidate has a statement, and its
  acts aren't built", the old `A_STATEMENT`) before any set. They didn't fail at an `assert`
  line: the base refuses the statement before a test reaches one. That refusal is exactly the
  behavior this piece replaces.
- `pyright --pythonpath .venv/bin/python`: 0 errors. Ruff: clean.

**New tests, by folder:**

- `tests/release/after_the_merge/sets/`:
  - `conftest.py`: `Approved`, the hand-built record with the approved version, and `Setting`, the
    conveyor with a secret store station that answers sets.
  - `test_the_stage.py` (7).
  - `test_rule_16.py`, `test_rule_18.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`,
    `test_rule_27.py`, `test_rule_30.py`, `test_rule_35.py`.
  - `test_refused_before_the_merge.py`.
- `tests/release/retried/test_rule_21.py`: the Warden's retry of a refused set asks the health
  read, the write, the head, each set, the head again, then the deploy, each under the retry's
  name; it restarts the tries; it sets the same values again.
- `tests/release/stuck/test_a_refused_set.py`.
- `tests/release/not_deployed/settings/`: `conftest.py`, `test_settings_set_but_not_deployed.py`,
  and `test_rule_30.py`.
- `tests/orchestrator/closed_entry_text/settings_set/`: `conftest.py`, `test_rule_6.py`, and
  `test_rule_23.py`.
- `tests/instance/web/client_paths/reading/setting_changed/`: `test_the_place.py` and
  `test_rule_23.py`.
- `tests/change_manager/test_setting_changed_but_not_deployed.py`.
- `tests/propose/settings/test_rule_30.py`: a new case, `a_name_the_landlord_cant_set_is_refused_in_
  fixed_words`.

**Existing tests changed, each named:**

- `tests/release/test_the_stage.py`: it pinned `A_STATEMENT`'s refusal of a setting statement. It
  now tests the database refusal (`A_DATABASE`).
- These pin the place's exact wire form, so each got the new key `setting_changed_but_not_deployed:
  False` and nothing else:
  - `tests/change_manager/acceptance/conftest.py`
  - `tests/change_manager/test_pages.py`
  - `tests/change_manager/test_reading.py` (also the `Place(...)` keyword)
  - `tests/change_manager/test_rule_30.py`
  - `tests/instance/web/client_paths/reading/test_the_read_route.py`
  - `tests/instance/web/client_paths/reading/merged_not_deployed/conftest.py` (`CLOSED_AT_RELEASE`)
- Item 6's marker changes, under HQ's scope amendment (2026-12-12): hyphens to underscores in
  setting-name markers, with no assertion changed. Listed under Scope below.

## Scope

Changed in `src/`, each inside the handoff's list:

- `src/sds/release/` (`stage.py`, `deploy.py`, `__init__.py`, `not_deployed.py`, and the new
  `sets.py` and `settings_not_deployed.py`)
- `orchestrator/stage_account.py`
- `orchestrator/entries.py` (the `Stuck` docstring only)
- `orchestrator/closing.py` (the docstring only)
- `instance/web/record_reply.py`
- `instance/web/wire.py`
- `change_manager/reading.py`
- `propose/setting_value.py`

No migration, entry kind, `stage_contract.py`, or `conveyor.py` change. Nothing in
`identity_and_secrets/` or `tests/identity_and_secrets/`.

**HQ's scope amendment for item 6** (two answers, 2026-12-12). Setting-name markers only, hyphens
to underscores, with no assertion changed:

- Outside the handoff's folders:
  - `tests/verify/test_statement.py`: `ON_LIST` and `OFF_LIST`.
  - `tests/record/settings/conftest.py`: `WORDS`, and `NAME = f"PAGE_SIZE_{WORDS}"`.
  - `tests/record/settings/test_rule_30.py`: the one input `f"ANOTHER_{WORDS}"`.
- Inside them:
  - `tests/propose/settings/conftest.py`:
    - `WORDS`, `FIRST`, and `SECOND`.
    - `A_FILE` is now `MENU_{WORDS}` and `A_DATABASE` is now `app_{WORDS}`, so the may-touch cases
      still reach the may-touch refusal.
  - `tests/propose/settings/test_rule_30.py`: `ANOTHER_{WORDS}`, plus the new name test.
  - `tests/orchestrator/verify/test_rule_23.py`: `MARK` is now `zzverifymarker{hex}`.
    - Underscores would break it: `MARK` is also a SemVer prerelease in that file, which allows no
      underscore. So the marker now has neither hyphens nor underscores.
    - Keeping the marker whole keeps the tests' `MARK not in …` checks as strong as before, which
      an underscore-only copy for the setting names would have weakened.

No other file failed because of item 6.

## Files changed

- **`src/`:**
  - `src/sds/release/`: `stage.py`, `deploy.py`, `sets.py` (new), `settings_not_deployed.py` (new),
    `not_deployed.py`, `__init__.py`
  - `src/sds/orchestrator/`: `stage_account.py`, `entries.py`, `closing.py`
  - `src/sds/instance/web/`: `record_reply.py`, `wire.py`
  - `src/sds/change_manager/reading.py`
  - `src/sds/propose/setting_value.py`
- **Tests:** as listed above.

## Self-review

- `/code-review` (medium) on `origin/main...HEAD` gave 4 findings:
  1. *Item 6 makes stored versions with other names unreadable* (marked important). No such rows
     can exist: no module or model writes a proposal version's settings yet (P1's docstring: "none
     does yet"). Item 6 is required by the handoff. No change.
  2. *Couldn't check when the merge read couldn't check, even with a set answered.* That's what
     the handoff specifies (item 4). No change.
  3. *A mixed round (one set, one unknown) gives couldn't check for all.* That's intended: build
     quality 2, and a reader that can't tell says couldn't check. The tests pin it
     (`not_deployed/settings/test_rule_30.py`). No change.
  4. *A strict new wire key, and the merge read twice per place.* Change Manager and the instance
     ship from this one repository in lock-step, as `merged_but_not_deployed` did when it was added.
     The second read is a pure read of the record already in memory. No change.
- `code-standards risk`: **normal**, so `vendor-review` wasn't required and wasn't run.
- **Size:** `stage.py` grew from 308 to 366 lines. The statement's reading stays there because its
  errors (`NotReleasableError`, `BrokenGuaranteeError`) live there and `deploy.py` imports nothing
  from `stage.py`. The sets went to their own file to keep `deploy.py` at about 205 lines.

## Concerns

- **No Change Manager page says "merged but not deployed" today.** `reading.py` is its only reader
  (`grep` finds no page or text use). So the new field is taken by the reader, and there was no
  page place to add it to. A later piece that shows either field on the page should show both.
- **Tests written after code, in part.** I wrote parts of `stage.py`'s and `deploy.py`'s change
  before their tests, then wrote the tests before committing. The tests are committed first
  (`34951e7`, then the code in `ce0864f`), and each was shown failing against the base's behavior,
  as above. But the order of writing in my session wasn't strictly test-first.
- **D-160's "a secret is never set this way" rests on the record's screen.** Release adds no
  screen of its own: the set's ask goes into the `Called` entry, and the record's screen stops a
  secret's shape there. That's proven end to end in `sets/test_rule_23.py` with a record that lets
  the version in. In the real record, the `Proposed` entry is screened first, so such a value never
  reaches Release at all.
- **Last-write-wins** (sds #191's follow-up 1): the second head read before the deploy keeps D-140
  after the sets. A retried older set can still overwrite a newer value if a newer work set it in
  between. The head reads narrow that window but can't close it, since the landlord keeps the last
  set.

## Rules followed

- **5** (the flow runs one way): Release still runs only on the door's acceptance. Every refusal
  raises at Release, and nothing returns to Decide.
- **6** (every stage is accounted for): the close's account at Release names the settings set and
  not deployed, or says couldn't check (`closed_entry_text/settings_set/test_rule_6.py`).
- **9** (a breaking change never rolled out): not changed here. The deploy still needs the app to
  report the candidate's commit before the done line. The hold for a changed setting is the next
  piece, so `health_after.py` and `revert.py` are untouched.
- **10** (two acceptances): `_check_accepted` runs before any statement read, unchanged.
- **11** (the record names who acted): the set's call is by the instance, and its reply is by the
  module, checked as `by_the_module` (`sets/test_rule_16.py`).
- **18** (no instance holds the hosting credential): every set goes to `SECRET_STORE`, the landlord
  caller's module. No other station sees a value (`sets/test_rule_18.py`).
- **20** (settings checked at start): not touched. These are a member app's settings, not the
  instance's own.
- **21** (never waits silently; a retry is safe):
  - A couldn't check set is asked again, up to three tries, then raises.
  - The work then waits at Release, and past the limit it's waiting for the Warden.
  - Running a step again adds no second call.
  - The Warden's retry asks the head, the sets, the head again, then the deploy, with fresh tries
    (`sets/test_rule_21.py`, `retried/test_rule_21.py`).
- **23** (a secret never in the record):
  - A value appears only in its set's ask. No line, stuck entry, error, account, or wire field holds
    a value or the landlord's words.
  - The record's screen stops a secret-shaped value, end to end (`sets/test_rule_23.py`,
    `settings_set/test_rule_23.py`, `setting_changed/test_rule_23.py`).
- **25** (a module acts only on what the work names):
  - Each set names the footprint's app and one setting, may act on the member alone, and deletes
    nothing. Any other `acted_on` raises.
  - A moved head on either read asks no set or deploy after it (`sets/test_rule_25.py`).
- **27** (Release puts live exactly what Verify checked):
  - Release sets exactly the approved version's values for the statement's settings, in order, and
    nothing else.
  - A missing value or a missing version raises before any set (`sets/test_rule_27.py`).
- **28** (only adds to the record): the derivations read the record and store nothing.
- **30** (outside replies checked): the set's reply is read strictly. An unreadable one, or one
  about another app or setting, is couldn't check and never set. The not-deployed reader gives
  None, never "not set" (`sets/test_rule_30.py`, `not_deployed/settings/test_rule_30.py`).
- **32** (a setting can only narrow): not applicable. These aren't SDS's own settings.
- **35** (the Warden's stop outranks everything): under the stop, no set is asked and nothing is
  added (`sets/test_rule_35.py`).
- **36** (a rolled-back change is held): unchanged here; that's the next piece.

## Build qualities

1. **One home:**
   - The values are read through `proposed_here` and Verify's `PROPOSED_IN`.
   - The name rule is `landlord_set.is_a_variable_name`, used by both Propose and Release.
   - `done_in_round` is shared.
   - The wire key is in `wire.py`.
2. **Couldn't check is never fine:** the not-deployed reader gives None for any set it can't place.
   The account and the wire say couldn't check.
3. **One part, one job:** the sets are in `sets.py`, the derivation is in
   `settings_not_deployed.py`, and `deploy.py` orders the calls.
4. **Stated contracts:** `Returned`, `stage_contract`, and `set_call` are used unchanged. The
   conveyor's contract check accepts the refused set's stuck.
5. **Tests prove behavior and run:** 88 new tests, none skipped. The rule tests fail against the
   base's behavior.
6. **Nothing dead:** `A_STATEMENT` was removed, not kept as an alias.
7. **Documents say what the code does:** the docstrings listed in item 5 were updated.
8. **Checked by a machine:** `make check` covers it. No new standard needed a check.

## Standards followed

- **Code Brain 5 (BLOCK), never echo secrets or request bodies:** no line, error, account, or wire
  field carries a value or the landlord's text. The tests prove it with a distinct value marker.
- **Code Brain 4 (BLOCK), never swallow an exception:**
  - Every refusal raises by name.
  - The one `except ValueError` in `settings_not_deployed._a_set` places a non-set ask, the
    deploy's, as "not a set", with a comment that says so.
  - Release's set reply never swallows: an unreadable reply raises `CouldntCheckError`.
- **Code Brain 3 (BLOCK), structured logs:** no log line was added.
- **Linting and formatting, CI gate, testing strategy:**
  - Ruff, format, and pyright are clean.
  - `make check` gives the host's answer only.
  - The tests mirror the area folders, and the rule tests are named `test_rule_<n>`.
- **No exception-text branching:** errors are matched by type only. The `answer.reason !=
  set_call.COULDNT_SET` comparison reads a call module's reply reason, not an exception's text, as
  `_read_deploy` already does.
