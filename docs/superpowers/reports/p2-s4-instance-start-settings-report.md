Outcome: done

# Report: the instance's settings, read and checked together at its start (step 4; rule 20)

Worker W-469. Branch `hq/p2-s4-instance-start-settings`, from base `0088f73`. The code commits are
`59ea775` and `70fb26f`, and this report is committed after them.

## What I built

- `src/sds/instance/the_instances_settings.py` holds two things:
  - `THE_INSTANCES_SETTINGS`, which is `(SIZE_LIMIT, *EVERY_LOGIN_SETTING, *BITWARDEN_SETTINGS)`.
    It holds twelve settings, each imported from its home, with no copy of any. Change Manager's
    three own settings aren't in it.
  - `read_the_instances_settings(path)`, which calls `read_settings(path,
    Declarations(THE_INSTANCES_SETTINGS))`. A per-setting refusal is raised as `read_settings` gives
    it. Only when that read passes does the reader run `check_the_logins_differ` and
    `check_the_projects_differ`. Both checks run even when the first refuses, and every problem goes
    into one `SettingsRefusedError`, in a fixed order: the logins' problems, then the projects'. No
    problem holds a value: each check's problems name settings only.
- Nothing existing imports the new file. It imports nothing from `sds.change_manager`, and
  `tests/change_manager/test_light_*` are unchanged and pass.
- I changed docstring lines only, in the following files (build quality 7):
  - `login_settings.py`, `modules/bitwarden/settings.py`, and `modules/bitwarden/__init__.py` now
    name `read_the_instances_settings` as what runs their check.
  - In `instance/__init__.py`, "Takes in" adds the start read's path, and "Gives out" adds the start
    read's settings, checked one at a time and then for the pairs that must differ, or one refusal.
  - `tests/identity_and_secrets/test_uuids.py` line 1 now says "The shape of a UUID that the
    Bitwarden ID setting kind and the modules check", wrapped to two lines to fit 100 characters.
- No process calls the reader yet. What rule 20 can claim here is that the instance's start read
  refuses and names the setting. It isn't yet true that an instance refuses to start.

The tests are in `tests/instance/start/`. I wrote them before the module and saw them fail on the
missing import first.

- `conftest.py` holds the made-up values for all twelve settings, with the Bitwarden IDs made by
  `uuid.uuid4()` at run time. It also holds the `read` and `refused` fixtures, which override the
  same-named fixtures in `tests/instance/conftest.py` for this directory only.
- `test_the_instances_settings.py` has four tests:
  - A good file reads, and `names` equals the twelve settings' names in order.
  - The tuple is exactly the three homes in order, with no name twice.
  - None of Change Manager's three own settings is in the tuple.
  - The completeness test: every `Setting` at module level anywhere under `sds` is in
    `THE_INSTANCES_SETTINGS` or in `CHANGE_MANAGER_SETTINGS`. The test also asserts that the walk
    found every setting in both tuples, so a walk that reaches nothing can't pass.
- `test_rule_20.py` has five tests:
  - A missing setting refuses, and the problem names it.
  - A size limit of 0 refuses, and the problem names it.
  - An uppercase Bitwarden ID refuses, and the problem names it without the value.
  - An undeclared name refuses, and the problem names it.
  - A bad size limit together with equal projects gives only the size limit's problem, so the
    cross-setting checks don't run.
- `test_rule_23.py` has four tests:
  - Equal logins give both problems.
  - Equal projects give the one problem.
  - Both at once give one refusal with all three problems, in order.
  - One equal login pair together with equal projects keeps the order. I added this test after
    `/code-review`.

  Each test asserts that its made-up values are absent from every problem.

## Tests and checks run

- First run, before the module existed: the conftest failed with `ModuleNotFoundError: No module
  named 'sds.instance.the_instances_settings'`.
- `pytest tests/instance/start` with `SDS_TEST_DATABASE` unset: 13 passed in about 1.5 seconds. The
  module walk needs no database.
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_469 make check` on `59ea775`:
  `all checks: passed`, with `tests: passed (8682 tests collected, 8682 passed …)`. That's the base's
  8,670 plus my 12. Lint, format, types, areas, words, secrets, and secret files all passed, and
  recorded failures were 0. `70fb26f` adds one test, so the final count is expected to be 8,683.
- The final `make check` runs on the commit that adds this report, after it's committed. Its
  collected-test count and `all checks` line are in the PR description.
- `code-standards risk`: `high-risk`, by path only. The matches were `auth` and `secrets` on
  `login_settings.py`, and `secrets` on `test_uuids.py`. Both files changed in docstring lines only.
- `/code-review` (medium) gave three nits. I fixed one: the order of problems in a mixed refusal
  wasn't pinned, so I added a test. I left the other two, for the following reasons:
  - **The two readers refuse each other's settings if they share one file.** That's by design.
    Where the instance's configuration file sits is unsettled, as choice 3 says, and Change
    Manager reads its own file with its own reader. I list it under concerns.
  - **A `LookupError` from a check escapes, not as a refusal.** It can only come from a mistake in
    the code: a check that reads a setting the tuple doesn't declare. Code Brain 4 says a caught
    error becomes an answer or a refusal, so letting a code mistake raise is correct. Today the
    tuple holds every setting both checks read, by construction.
- `vendor-review`, with its review directory in `/tmp/vr-w469-NM9L/review`, a new directory: two of
  two seats succeeded. Claude approved with 0 findings, and Codex approved with 0 findings. The agy
  seat is off by configuration, which isn't a failure. Nothing was dropped. The review approved.
- I merged `origin/main` after a fetch. `main` hadn't moved from `0088f73`, so the merge was a
  no-op.

## Files changed

- New: `src/sds/instance/the_instances_settings.py`.
- New: `tests/instance/start/conftest.py`, `tests/instance/start/test_the_instances_settings.py`,
  `tests/instance/start/test_rule_20.py`, and `tests/instance/start/test_rule_23.py`.
- Docstring lines only: `src/sds/identity_and_secrets/login_settings.py`,
  `src/sds/instance/__init__.py`, `src/sds/modules/bitwarden/__init__.py`,
  `src/sds/modules/bitwarden/settings.py`, and `tests/identity_and_secrets/test_uuids.py`.
- New: this report.

## Self-review and small choices

- **The name.** I used `the_instances_settings.py` and `THE_INSTANCES_SETTINGS`, as the handoff
  suggests, and the words check passed them.
- **The completeness test walks every module, not a list of homes.** It imports every module under
  `sds` and runs in about a second, with no database. The words check refused the standard library
  function that walks every module, because of a listed word in its name. The test therefore has a
  four-line walker of its own, built on `pkgutil.iter_modules`.
- **The walk skips `src/sds/record/schema/`.** That directory has no `__init__.py`: it holds
  Alembic's `env.py` and the migrations `versions/0001_baseline.py` and
  `versions/0002_member_entries.py`. Neither holds a `Setting`, and importing `env.py` outside
  Alembic would run it. A setting declared there wouldn't be found. I'm naming the gap so that it
  isn't read as "fine" (build quality 2).
- **The cross-setting checks sit in a private tuple, `_CROSS_SETTING_CHECKS`.** The fixed order of
  problems is the order of that tuple.
- **The new conftest's fixtures override `tests/instance/conftest.py`'s fixtures of the same names.**
  The override is scoped to `tests/instance/start/`, and no existing test changes.
- **Every existing test passes unchanged.** I edited no test assertion.

## Concerns

- **Two readers, one file.** `read_the_instances_settings` and `read_change_managers_settings` each
  refuse a name they don't declare. If the instance and Change Manager are ever given one
  configuration file, each refuses the other's settings. HQ needs to settle this with "how the
  partitions are made", together with the file's path.
- **No rule disagreed with the repository's `CLAUDE.md` or its code.** No concern fell outside the
  handoff's standards.
- **No timing-only failure occurred, and I reran nothing.**

## Rules followed

- **1, 2, 7, 8, 31 (Decide):** These rules don't apply. The reader makes no decision and records no
  approval.
- **4 (Intake), 5, 6, 21 (every stage):** These rules don't apply. The reader isn't a stage and
  moves no work. It has no time limit to keep, because it's a single synchronous read that a retry
  repeats without harm.
- **30:** A configuration file arrives from outside SDS. Every value in it is checked through
  `read_settings` before anything reads it, and the pairs are checked after that.
- **9, 10, 16, 27, 34, 36, 37:** These rules don't apply. The change touches no Verify, Release,
  Make, or rollback path.
- **11, 28:** These rules don't apply. The change writes no record entry.
- **12:** The Bitwarden settings name only the client's own organization and projects, and
  `check_the_projects_differ` now has a caller that keeps SDS's project and the client's other
  project apart.
- **18, 19, 26:** These rules don't apply. The change adds no hosting credential, reaches no app,
  and grants no access.
- **23:** No refusal holds a value. Every test in `test_rule_23.py` and the uppercase-ID test in
  `test_rule_20.py` assert that the made-up values are absent. Every secret-shaped or ID value is
  made at run time.
- **24:** This rule doesn't apply. The change handles no exposed secret.
- **14:** The reader adds settings that every instance has, from shared declarations, and no code
  specific to an instance.
- **15:** This rule doesn't apply yet. No process creates an instance, and choice 5 says so.
- **20:** The instance's start read refuses on a missing, bad, or undeclared setting, and on a pair
  that must differ and doesn't, naming each setting. Its test is
  `tests/instance/start/test_rule_20.py`. No process calls the reader yet.
- **32:** Every setting keeps its own kind's limit, so a value can only narrow. A setting that can't
  be read refuses: `read_settings` refuses it, and the cross-setting checks never see it.
- **33:** This rule doesn't apply. The change adds no dependency, and `uv.lock` is untouched.
- **35:** This rule doesn't apply. The reader acts on nothing that the Warden's stop governs.

## Build qualities

1. **One home for each fact.** The tuple imports each setting from its home. The checks are
   imported, not copied. The fixed order lives in one private tuple.
2. **"Couldn't check" isn't "fine".** A per-setting refusal stops the pair checks, so they never
   judge a value they couldn't read. The completeness test fails when its walk doesn't reach every
   known setting, and the one directory it can't walk is named in this report.
3. **One part does one job.** The module is 40 lines and does one job: it reads the instance's
   settings.
4. **Parts talk through a stated contract, and something checks it.** The contract is
   `Settings` or `SettingsRefusedError`, with problems that name settings. The tests check it.
5. **Tests prove behavior, and they run.** Thirteen tests run in CI's `make check`.
6. **Nothing dead stays.** The two checks that had no caller now have one. The reader itself has no
   caller yet, and choice 5 states that on purpose.
7. **A document says what the code does.** Four docstrings that said "the instance's start runs it"
   now name the reader that does. The other docstring is `test_uuids.py`'s line 1.
8. **A standard that matters is checked by a machine.** Rule 20's and rule 23's tests are written in
   the new structure, and `make check` runs them.

## Standards followed

- **Code Brain 4 (BLOCK):** Nothing is swallowed. The reader catches only `SettingsRefusedError`
  from the two checks and raises every problem again in one refusal. Any other error, such as a
  `LookupError` from a code mistake, is raised as it is.
- **Code Brain 5 (BLOCK):** No refusal repeats a value, and the tests assert it with made-up values.
  The change adds no log line.
- **Code Brain 3 (BLOCK):** This standard doesn't apply. The change adds no log line.
- **Code Brain 8 (WARN, `error-logging`):** The refusals name settings and say what's wrong, and
  hold no internals or values.
- **BWS standards:** A Bitwarden ID is a setting, and the access token isn't one: the reader declares
  none. No token is in any file, and the IDs in the tests are made-up UUIDs built at run time.
- **`linting-formatting`, `ci-gate`, and `testing-strategy`:** `make check` passes lint, format,
  types, and tests. I added no suppression comment. The tests use real files in `tmp_path`, with no
  mocks.
