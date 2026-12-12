Outcome: done

# Report: a setting's value in the proposal version (D-160 A; piece P1)

Branch `hq/p2-s4-setting-value-in-proposal`, PR #189. It was built on `e987bf5`, and `origin/main` at
`eee50f3` (#190, the other worker's R2 piece) was merged in before the final push. The merge was
clean, with no conflicts in any file. `origin/main` then moved to `bb7142b` (#191, piece P2), and I merged that too, also cleanly.

## What I built

1. **`src/sds/propose/setting_value.py`** (new), shaped like `dependency.py`: a frozen
   `SettingValue(name, value)`. Each field goes through `check_text` (non-blank text that UTF-8 can
   encode). `content()` gives `{"name", "value"}` in that order. Refusals name the part ("a setting's
   name" or "a setting's value") and never the text.
2. **The part, in `proposal_version.py`.** `"settings"` is now last in `PARTS`. The new field is
   `settings: tuple[SettingValue, ...] = ()`. It is always in the content as a JSON list (empty when
   there's none), in the order given. `_check_settings` refuses three things: a value that isn't a
   tuple of `SettingValue`; a name given twice; and a name that `WhatItMayTouch.covers(ItemKind.SETTING,
   name)` doesn't cover. A setting on `may_touch` with no value is accepted. The module docstring and
   the class docstring say what the part holds and that no module writes it yet.
3. **A model never writes it.** `"settings"` is added to `NEVER_FROM_A_MODEL` in `draft.py`. The
   comment says why: who may write a setting's value for a client's request isn't settled. The module
   docstring is updated. `from_a_fact.py` is unchanged: the default `()` needs no explicit argument.
4. **The record reads it.** `record/bodies.py` has a new `_setting` reader next to `_dependency`. It
   reads exactly an object of two texts, `name` and `value`, through `Fields` (`text`, `text`, `end`).
   Any refusal becomes `FieldError("its settings: …")`, which names the part and repeats nothing.
   `_proposed` reads the part with `fields.each("settings", _setting)`, so a missing key or a
   non-list is refused too. The version's own refusals (a name twice, a name not on the list) reach
   the record as `can't be read: ValueError`. That is the record's existing rule for messages from
   outside its area (`rows._why`), and it's how a bad `kind` already reads.
5. **The page shows it.** `change_manager/page_text.py` has the new label `"settings": "Settings it
   sets"`. The page renders the part the way it renders `dependency`: `pages._value` writes a
   non-text value as escaped, indented JSON in a `<pre>`. So each name and value shows under the label,
   and the renderer didn't need to change.
6. **Verify.** `check_statement(approved: ProposalVersion, candidate)`: its caller
   (`verify/stage.py:126`) now passes `version`. The statement fails in two cases:
   - an item off what the version may touch (as today), counted in `statement items that aren't on
     what it may touch: N`;
   - a setting on the list whose name isn't in `version.settings`, counted in `statement settings on
     the list whose value isn't in the proposal version: N`.

   An item off the list is counted once, as off the list. That way an off-list setting isn't counted
   twice, and today's counts and texts don't change. A database item is compared only against the
   list, as today. The problem text gives counts and names no item. The module docstring is updated.
   The check's name `CHECK` is unchanged.

Out of scope and not touched: `release/`, `make/candidate.py`, migrations, the other worker's files,
the landlord's ask, a model's draft carrying settings, facts that start setting work, and database
values.

## Tests and checks run

### The rule tests fail against the base on behavior

I wrote and committed the tests before the code. To get past the import error, I added a stub with no
behavior: a `SettingValue` dataclass with no checks and `content() == {}`, plus a `settings` field on
`ProposalVersion` that was neither checked nor in the content. Against the base plus that stub, the
new tests gave 74 failed and 9 errored (`SDS_TEST_DATABASE` was unset for that run):

- **Rule 30 (`tests/propose/settings/test_rule_30.py`)**: 24 `Failed: DID NOT RAISE ValueError`,
  covering bad name and value, a non-tuple, a name twice, and a name not on the list (including one on
  the list as a file path or a database). The no-settings test failed with `KeyError: 'settings'`.
- **Rule 31 (`tests/propose/test_rule_31.py`)**: `AssertionError: assert Fingerprint(…) !=
  Fingerprint(…)` (the same fingerprint) for a different value, a different order, and one setting
  fewer. The content and encoding tests failed with a `KeyError` and `assert False`.
- **Rule 30 (`tests/record/settings/test_rule_30.py`)**: all 18 cases `DID NOT RAISE
  UnreadableEntryError`.
- **Rule 23 (`tests/record/settings/test_rule_23.py`)**: all 7 in-memory shapes failed. The base
  doesn't keep the value, so `add` raises `CantBeKeptError: … it wouldn't come back equal` instead of
  `SecretInEntryError`.
- **Verify (`tests/verify/test_statement.py`)**: the base refuses a `ProposalVersion` with
  `ValueError: what is approved isn't what it may touch`. The new value tests failed that way, and so
  did the existing ones moved onto the new signature.
- **Change Manager**: the label test failed.
- **Rule 22 (`tests/propose/draft/test_rule_22.py`)**: these pass against the plain base, because the
  base draft reader already refuses any part that isn't a draft part. So I also checked the real
  counterfactual. With `"settings"` added to `PARTS` and the content but not to
  `NEVER_FROM_A_MODEL`, 9 failed:
  - `assert 'settings' not in frozenset({…'settings'…})`;
  - `assert Refused is Drafted`. A draft's parts then include `settings`, so a draft without it is
    refused.

### After the change

- **Full suite without `SDS_TEST_DATABASE`**: every non-database test passes. The one failure in an
  earlier run was `test_the_clean_tree_is_passed`, because the tree wasn't clean at the time.
- **Full suite with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_548`**: 11704
  passed, 76 failed, 1108 errors. **Every error and failure comes from the host:**
  - every error is `fe_sendauth: no password supplied` from the record fixtures that log in as their
    own roles;
  - the failures are `tests/checks/test_make_check.py` (62) and `tests/instance/web/test_health.py`
    (4). Both run nested checks that inherit `SDS_TEST_DATABASE` and hit the same login refusal;
  - `tests/record/test_engine.py`, `test_migrations.py`, and `test_rule_29.py` fail on the same
    connection.

  CI is the proof for these. The tests in this change that log in as roles, and so ran only in memory
  here, are:
  - `tests/record/settings/test_proposed_settings.py::test_a_version_with_settings_comes_back_equal[on PostgreSQL]`
  - `tests/record/settings/test_proposed_settings.py::test_the_settings_body_on_postgresql_gives_the_same_fingerprint`
  - `tests/record/settings/test_rule_23.py::…[on PostgreSQL-0…6]`
- **Database-backed fixture tests** (`tests/record/`, `tests/orchestrator/`), run with
  `SDS_TEST_DATABASE` set: no fixture setup errors and no shadowed fixture names (no `either` is
  defined in a parent conftest). The only errors were `fe_sendauth`.
- **Collected count**: 12811 at the base and 12888 now, so +77. 84 IDs are new and 7 are gone. All 7
  are renames, not removals:
  - `tests/decide/test_rule_30.py` and `tests/record/test_answered.py`: parameter IDs that embed a
    sample's fingerprint, which moved with the new part;
  - `test_a_dependency_is_encoded_last_…`, renamed `…_encoded_before_the_settings_…`;
  - four `test_arguments_of_the_wrong_type_are_refused[…]` IDs, renumbered by the one case I added.
- **`ruff check` and `ruff format`**: clean.
- **`make check` locally**: lint, format, types, areas, words, secrets, secret files, pins, exception
  text, and recorded failures all pass. `tests` fails only on the database fixtures:
  `SDS_TEST_DATABASE` is unset there, and with it set this host gives `fe_sendauth`. The nested
  clean-tree test inherits the same failure and reports `tests: couldn't check`.
- **CI (`make check`, the proof for the database tests)**: the first run failed 2 of 12888 tests:
  - my `test_the_settings_body_on_postgresql_gives_the_same_fingerprint` selected only `body`, and
    `database.rows` orders by the first column, which PostgreSQL can't do for `json`;
  - `test_make_check`'s clean-tree test, which failed because of the first.

  I fixed the test to select `name, body`, as the existing record tests do. CI on `7b1b43d` then
  gave **`all checks: passed`** (12964 collected, 12964 passed). After merging `origin/main`, the
  local run without the database gave 11829 passed and 1 failed (the clean-tree test, for the
  database reason above). All other errors were database setup. CI on the merged head is the last
  check; see PR #189.
- **`code-standards risk --repo .`**: `normal`, so no vendor review was needed.
- **`/code-review` (medium) on the branch**: two findings.
  1. My scratch log had been committed in a WIP commit. I removed it, and the branch is squashed to
     one commit, so it's gone from history.
  2. A `Proposed` row stored before this change has no `settings` key, so it can't be read any more.
     That's what the handoff asks for (a missing key is refused, no migration), so I left it as
     specified. See concerns.

## Existing tests changed, by name

- `tests/propose/test_fingerprint.py`, where fixed encodings, `PARTS`, and a fixed fingerprint are
  asserted:
  - `test_the_encoding_is_the_one_stated` and `test_a_kind_is_encoded_as_its_name`: the encoding now
    ends `,"settings":[]}`;
  - `CHANGED` gains `settings`, so `test_every_part_is_changed_here` and
    `test_each_part_changes_the_fingerprint[settings]` cover it;
  - `test_a_dependency_is_encoded_last…` became `…_before_the_settings…`, asserting
    `PARTS[-2:] == ("dependency", "settings")`;
  - `test_a_fixed_version_s_fingerprint_never_moves`: the fixed version now also holds a setting's
    value, re-pinned to `175cbba9…a468`. I checked the new pin by hashing a hand-written encoding.
    The same method reproduces the old pin `a819b804…76c8` when the settings are left out.
- `tests/verify/test_statement.py`: item 6's new signature forced this. The approved value is now a
  `ProposalVersion`, built by `version_of(may_touch)`, which gives every setting on the list a value,
  so each existing test keeps its meaning and its expected texts. The covers-every-kind test reads
  `approved.may_touch.covers`. The wrong-type test now passes `APPROVED.may_touch` (a
  `WhatItMayTouch` is now the wrong type) and gains a content-dict case. Four new tests cover the
  setting values.
- `tests/orchestrator/verify/conftest.py`: **outside the touch list (see concerns).** Its `version()`
  helper now gives a value for each setting its `may_touch` names. Without that, seven Verify-stage
  tests fail, because they approve `PAGE_SIZE` and state it with no value. Item 6 makes that a
  failure, and it should be one.

## Files changed

`src/sds/propose/setting_value.py` (new), `src/sds/propose/proposal_version.py`,
`src/sds/propose/draft.py`, `src/sds/record/bodies.py`, `src/sds/change_manager/page_text.py`,
`src/sds/verify/statement.py`, `src/sds/verify/stage.py` (the one call).

Tests:
- new: `tests/propose/settings/{conftest,test_rule_30}.py`, `tests/propose/test_rule_31.py`,
  `tests/record/settings/{conftest,test_rule_23,test_rule_30,test_proposed_settings}.py`;
- extended: `tests/propose/draft/test_rule_22.py`, `tests/change_manager/test_pages.py`;
- changed as listed above: `tests/propose/test_fingerprint.py`, `tests/verify/test_statement.py`,
  `tests/orchestrator/verify/conftest.py`.

## Self-review

- One home for "is it on the list": `covers` is used in both `_check_settings` and Verify. One reader
  for a stored entry's fields: `Fields`.
- No refusal or result text holds a name or a value. Every test of a refusal looks for a marker
  (`WORDS`) in the message.
- No exception is caught and dropped. `_setting` re-raises as `FieldError` with the part's name,
  `from None`, the same as `_dependency`.
- No suppression comments were added, and no text-branching on exceptions.
- I considered counting an off-list setting under both problems in Verify. I rejected it: it
  double-counts one item and changes today's texts.

## Concerns

1. **Touch list.** `tests/orchestrator/verify/conftest.py` changed beyond fixed fingerprints or
   content keys: its `version()` builder gives the approved setting a value. Item 6 requires this,
   since those tests state an approved setting that had no value. It's an 8-line change to test data,
   and no assertion changed. HQ may prefer a different shape.
2. **Rows stored before this change.** The record now refuses a `Proposed` body without `settings`,
   as the handoff specifies, and every version's fingerprint changes. Any instance whose record
   already holds `Proposed` rows would find them unreadable after this lands, and the page's
   `content[part]` would also need the key. The `dependency` part arrived the same way, so I assume
   no live record holds such rows. If one does, it needs a decision: a migration, or reading a
   missing key as `[]`.
3. **The check's name.** `CHECK` still reads "the candidate's statement names only what it may touch",
   though it now also checks setting values. I kept it because a check's name is recorded. Renaming it
   is HQ's call.
4. **Standards gaps.** None. The handoff's standards covered every concern this change touches.

## Rules followed

- **1 (no change without a decision)**: a setting's value is now part of what the client approves at
  Decide, so a setting can't be changed under an approval that never saw its value.
- **2 (SDS acts alone only where something covers the act)**: not changed; nothing here acts.
- **5 (the flow runs one way)**: not changed; Verify reads the approved version and returns nothing to
  Decide.
- **6 (every stage is accounted for)**: not changed; the statement check still gives a result or
  `NoStatement.EMPTY`.
- **7 (only the client approves the client's work)**: the value is in what the client approves; no
  model writes it (rule 22, tests in `tests/propose/draft/test_rule_22.py`).
- **8 (house rules)**: doesn't apply; no house rule is added or read.
- **9 (a breaking change never rolled out)**: doesn't apply; no rollout or rollback is touched.
- **10 (two acceptances)**: not changed; this only adds a failing case to SDS's check at Verify.
- **11 (the record names who acted)**: not changed; `Proposed` entries keep their `by`.
- **16 (SDS checks a step done by hand)**: doesn't apply; nothing is done by hand here.
- **21 (work never waits silently)**: not changed; a refused body is an unreadable entry, which is
  already raised as today.
- **22 (nothing a model returns decides)**: `settings` is in `NEVER_FROM_A_MODEL`. A draft that holds
  it is refused, and a drafted version has none (`tests/propose/draft/test_rule_22.py`).
- **23 (a secret never in the record)**: the record's screen reads every string in the row, so a value
  with a secret's shape is refused (`tests/record/settings/test_rule_23.py`). No refusal repeats a
  name or a value.
- **24 (an exposed secret is dealt with)**: doesn't apply; secrets aren't set this way.
- **27 (Release puts live what Verify checked)**: the value is in the fingerprinted content, so a
  value change is a different version. Release is untouched.
- **28 (SDS only adds to the record)**: not changed; the part is read and written only as part of a
  new entry.
- **30 (everything from outside is checked)**: `SettingValue`, `_check_settings`, and the record's
  `_setting` reader check every value (`tests/propose/settings/test_rule_30.py`,
  `tests/record/settings/test_rule_30.py`).
- **31 (an approval is tied to a fingerprint)**: the fingerprint covers each name, each value, and
  their order (`tests/propose/test_rule_31.py`).
- **34 (Make can't change what Verify checks)**: Verify compares Make's statement with the approved
  version, which Make can't write.
- **35 (the Warden's stop)**: doesn't apply; no lane or switch is touched.

## Build qualities

1. **One home for each fact**: `covers` is the one membership test, `check_text` the one text check,
   `PART_LABELS` the one label map, and `Fields` the one strict reader.
2. **"Couldn't check" isn't "fine"**: Verify's check still answers through `run_check`. A setting with
   no value is *failed*, never passed.
3. **One part, one job**: `SettingValue` holds a value; `_check_settings` checks the part; `_setting`
   reads it back.
4. **Stated contract, checked**: the part's shape is stated in the module docstring and checked by
   rule 30's tests at both ends (Propose and the record).
5. **Tests prove behavior and run**: each test fails against the base (or against the base with the
   part but without the guard) on an assertion, as shown above.
6. **Nothing dead**: no unused code was left; the stubs used for the counterfactual are gone.
7. **Documents say what the code does**: the docstrings of `proposal_version`, `draft`,
   `setting_value`, and `statement` are updated, and they say that no module writes settings yet.
8. **A standard that matters is checked by a machine**: the secret screen and rule tests run in
   `make check` and CI.

## Standards followed

- **Code Brain 5 (never echo secrets)**: no refusal, result, or error text carries a setting's name or
  value, and the tests assert that with markers. A value with a secret's shape is refused by the
  record's screen, which names only the shape.
- **Code Brain 4 (never swallow an exception)**: every refusal raises with a fixed reason. `_setting`
  re-raises as `FieldError`, and nothing is caught and dropped.
- **Code Brain 3 (structured logs)**: no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: ruff is clean, `make check` is the
  gate, and the tests come first and prove behavior.
