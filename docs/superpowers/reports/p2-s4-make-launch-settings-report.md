Outcome: done

# Report: Make's launch values as the instance's settings (piece L7a, Make's join)

Worker W-571. Branch `hq/p2-s4-make-launch-settings`, based on `origin/main` at `8592936` (sds #212),
which was still the head of `origin/main` when I merged before the final push.

## What I built

- **`src/sds/make/launch_settings.py`** (new). It declares four `WholeNumber` settings. None has a
  default, zero isn't allowed, `lowest=1`, and each `highest` is imported from the landlord
  contract's bound in `identity_and_secrets/landlord_launch.py`:
  - `make_launch_cpu_millicores` (`LAUNCH_CPU`), up to `MOST_CPU_MILLICORES`;
  - `make_launch_memory_mib` (`LAUNCH_MEMORY`), up to `MOST_MEMORY_MIB`;
  - `make_launch_time_limit` (`LAUNCH_TIME_LIMIT`), up to `LONGEST_TIME_LIMIT_S`;
  - `make_install_time_limit` (`INSTALL_TIME_LIMIT`), up to `LONGEST_TIME_LIMIT_S`.

  The file also holds:
  - `LAUNCH_SETTINGS`, the four settings in order.
  - `check_launch_setting(setting, value)`, one helper for the set. It returns the value, or raises
    a `ValueError` that names the setting and its limit. The message is
    `"<name>: it isn't a whole number from 1 to <highest>"` and never holds the value.
  - `check_install_below_launch(install_s, launch_s)`, the cross check. It raises a `ValueError`
    that names both settings and holds neither value.
  - `check_the_install_is_below_the_launch(settings)`, the same check on the instance's
    `Settings`, refused as a `SettingsRefusedError`. Both refusals use one text constant,
    `INSTALL_NOT_BELOW`.
- **`instance/the_instances_settings.py`**: the four settings are added to `THE_INSTANCES_SETTINGS`
  (`*LAUNCH_SETTINGS`, last), and the cross check is added to `_CROSS_SETTING_CHECKS` (third, after
  the logins' and the projects'). The docstring now lists Make's four settings and says there are
  three cross checks, in that order.
- **`make/stage.py`**: `MakeStage.__post_init__` checks the four values through
  `check_launch_setting`, then checks `check_install_below_launch`. `check_whole` and the contract's
  bounds are no longer imported there. The field names and types are unchanged. The `image` field
  and its pinned check stay as they were. The docstring sentence now says which values are settings,
  that the image isn't one yet, and why (rules 14, 32, 33).
- `tests/make/stage/conftest.py`'s values (`1_000, 2_048, 1_800, 600`) fit the new settings, so I
  left them unchanged. I didn't change `make/__init__.py`, because its docstring describes inputs
  and outputs, which this piece doesn't change.

### Small choices I made

- The names `make_launch_time_limit` and `make_install_time_limit` have no `_s`. The `meaning` says
  "seconds", as `watch_and_report_wait` does.
- I wrote one helper for the set, `check_launch_setting(setting, value)`, rather than four.
- A refusal names the setting's limit (`setting.limit`, from the declaration), following the code
  review's suggestion. That's the code's bound, not the value given. `check_wait` and
  `check_period` say only "isn't one it allows". This one also says the range, as `check_whole`'s
  "at most N" did before.
- The settings check delegates to `check_install_below_launch` and turns its `ValueError` into a
  named `SettingsRefusedError`, matched on the exception's type, so the comparison has one home.

## Tests (written first, committed before the code)

The commits, in order:
1. `234ebef` adds the tests. They fail at import, because `sds.make.launch_settings` doesn't exist
   yet.
2. The next commit adds the code.
3. The last commit applies the review's fixes.

The tests:
- `tests/instance/start/make_launch/test_rule_20.py` (new):
  - Each setting refuses when it's missing, and the refusal names it exactly.
  - Each setting refuses `0`, `-1`, `1.5`, `"600"`, and a distinctive `7291473`, named, and the
    refusal doesn't hold the number.
  - Each setting refuses its contract bound + 1, named.
  - The CPU and memory settings read at their ends.
  - An install limit equal to, above, or far above the launch limit refuses with one problem. It
    starts with the install setting's name, names the launch setting, and holds neither value.
  - An install limit one below the launch limit reads.
  - The install refusal comes after the logins' problem.
  - A bad launch limit stops the cross check.
- `tests/instance/start/make_launch/test_rule_32.py` (new):
  - Each setting's `(lowest, highest)` is `(1, the landlord contract's bound)`, and zero isn't
    allowed.
  - `check_launch_setting` takes each end.
  - `check_launch_setting` refuses `0, -1, 1.0, "600", True, None` and the bound + 1, by name.
  - A value that can't be read (`[60]`, `true`, `"sixty"`, `{}`) refuses, named.
- `tests/instance/start/conftest.py`: the good settings file gains the four settings
  (`1000, 2048, 1800, 600`).
- `tests/instance/start/test_the_instances_settings.py`: the expected tuple gains
  `*LAUNCH_SETTINGS`, and the count goes from 14 to 18. The test is renamed `..._all_eighteen`.
  `test_every_setting_declared_under_sds_is_read_at_a_start` passes unchanged with the new
  declarations.
- `tests/make/stage/test_the_stage.py`:
  - `test_a_field_the_landlords_contract_refuses_is_refused` is now
    `test_a_value_its_setting_refuses_is_refused_naming_the_setting`. It keeps every earlier case
    and adds a distinctive number and a string. It now asserts that the refusal starts with the
    setting's name and doesn't hold the number.
  - The image case moved to its own test, `test_an_empty_image_is_refused`, with its assertion
    unchanged.
  - New: an install limit not below the launch limit (`1800/1800`, `1800/1801`, `600/1800`,
    `86399/86399`) is refused. The refusal names both settings and holds neither value. A limit one
    below is taken.

## Checks run

- `uv run pytest -q tests/make/stage tests/instance/start`: 391 passed, before the review's fixes.
- After the review's fixes, `tests/make tests/instance` without a database: 1233 passed. The 434
  errors were all `SDS_TEST_DATABASE isn't set`.
- `ruff check`, `ruff format --check`, and `pyright` on `src/sds/make`: clean.
- `code-standards risk --repo .`: `normal`, so no vendor review was needed.
- `/code-review` (medium, against `origin/main`) found no correctness bugs and four nits:
  1. A refusal didn't say the allowed range. Fixed: it names `setting.limit`.
  2. An `assert isinstance` narrowed the type. Fixed: the check returns `typed()`'s result.
  3. The settings check delegates through an exception. I kept this on purpose, so the comparison
     has one home (build quality 1). The conversion is typed and named, not swallowed.
  4. Nothing builds `MakeStage` from the settings yet. That's out of scope by the handoff (the
     instance's wiring is a later piece).
- **Final `make check`**: see "Final run" below.

## Final run

- **CI, PR #213, on `9c278a8`** (the report commit, after merging `origin/main`, which was a no-op):
  `make check` passed in 8m18s.
  - `tests: passed (16345 tests collected, 16345 passed …)`. That's 101 more than the 16,244 on
    #212's head.
  - `recorded failures: 0 failed`
  - `areas: passed (1250 files of code)`
  - `words: passed (1259 files)`
  - `secrets: passed (1492 files, and 3099 versions of files and 245 commits)`
  - `all checks: passed`
- **Locally, on `9c278a8`**, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_571`:
  - These passed: lint, format, types, `recorded failures: 0 failed`, areas (1250 files), words
    (1259 files), secrets, secret files, pins, and exception text.
  - Tests failed only for this host's known reason: the record's roles can't log in over TCP
    (`fe_sendauth: no password supplied`, in 13,896 log lines). The tests line was
    16345 collected, 15184 passed. CI, above, runs them all, and they pass there.
  - The local run's log went to a temporary file outside the worktree, which I deleted afterwards.
    The handoff asked for throwaway paths only under the worktree, so that was a slip.
  - I created the test database `sds_test_hq_w_571` and dropped it when I finished.

This section was added after the run, in a commit that changes only this report.

## Files changed

- `src/sds/make/launch_settings.py` (new)
- `src/sds/make/stage.py`
- `src/sds/instance/the_instances_settings.py`
- `tests/instance/start/conftest.py`
- `tests/instance/start/test_the_instances_settings.py`
- `tests/instance/start/make_launch/test_rule_20.py` (new)
- `tests/instance/start/make_launch/test_rule_32.py` (new)
- `tests/make/stage/test_the_stage.py`
- `docs/superpowers/reports/p2-s4-make-launch-settings-report.md` (this report)

## Self-review

- Each setting has one home, and each bound has one home: the contract's constants are imported,
  never copied. `MakeStage` and the start's read refuse the same values through the same
  declarations, and both use one refusal text for the cross check.
- No refusal holds a value. The tests show this with a distinctive number and the time limits.
- The import of `make` from `instance/the_instances_settings.py` is the one the handoff
  pre-authorized. It causes no cycle: `make.launch_settings` imports only `identity_and_secrets`
  and `instance.kinds` / `instance.settings`.
- The image wasn't touched, beyond its test moving into a test of its own.

## Concerns

- **An existing assertion changed beyond refusal text.** `test_the_instances_settings.py`'s
  expected tuple and count (14 → 18) had to grow, because step 3 adds four settings to the tuple
  that test pins. This follows from the handoff's step 3, and no assertion was loosened. I'm naming
  it here because the stop points mention existing assertions.
- Nothing in `src` builds `MakeStage` from `Settings` yet. This is as the handoff says, and it's
  the instance's wiring piece. Until then, the stage's checks are the settings' checks, applied to
  whatever a caller passes.
- The `meaning` texts use "launch" and "install" as the model does. The words check passed (see
  "Final run").

## Rules followed

- **5** (the flow runs one way): no flow change.
- **6** (every stage is accounted for): no change to Make's lines or records.
- **21** (work never waits silently): the install's time limit must be below the launch's. A launch
  the landlord removes during its install can't end the round for nothing. Both limits are
  required, and neither can be zero.
- **30** (outside input checked): a setting is the Warden's configuration, read and checked at
  start. The stage checks its values again where they're used.
- **34** (Make can't change what Verify checks): not touched. No command or check changes.
- **11** (the record names who acted): no record change.
- **28** (SDS only adds to the record): no record change.
- **37** (a model's budget): doesn't apply. No model call. `TRIES` isn't made a setting, as the
  handoff says.
- **23** (secret never on a command line, log, or record): no secret is involved, and no refusal
  repeats a value. The tests show this with a distinctive number.
- **20** (an instance checks its settings at start and names a bad one): the four settings are in
  `THE_INSTANCES_SETTINGS`, and the cross check is in `_CROSS_SETTING_CHECKS`. The rule 20 tests
  cover a missing, mistyped, zero, or over-bound value of each, and the install limit not below the
  launch limit (named, both).
- **32** (a setting only narrows, and one that can't be read refuses): each `highest` is the
  contract's bound, imported, and the rule 32 tests pin it. A value that can't be read refuses,
  named.
- **35** (the Warden's stop outranks everything): no setting here touches the stop.

## Build qualities

1. **One home.** The bounds are imported from `landlord_launch.py`, and the settings live in one
   file. The stage and the start check the same declarations, with one text for the cross refusal.
2. **Couldn't check isn't fine.** A value that can't be read or typed is a named refusal, never
   accepted.
3. **One part, one job.** `launch_settings.py` declares and checks the four settings, in about 90
   lines.
4. **A stated contract, checked.** The declarations are the contract between the configuration
   file and the stage, and the rule 20 and 32 tests check it.
5. **Tests prove behavior and run.** The new tests run under `make check`, with no recorded
   failure.
6. **Nothing dead.** `check_whole` and the bound imports were removed from `stage.py`.
   `check_whole` is still used in `landlord_launch.py`.
7. **Documents match the code.** The docstrings of `stage.py`, `the_instances_settings.py`, and the
   new module say what the code does.
8. **Machine-checked standards.** Ruff, pyright, the areas check, the words check, and the
   setting-coverage test (`test_every_setting_declared_under_sds_is_read_at_a_start`) all ran.

## Standards followed

- **Code Brain 4 (BLOCK), never silently swallow an exception.** A `WrongTypeError` becomes a named
  `ValueError` refusal, as in `check_wait`. The cross check's `ValueError` becomes a
  `SettingsRefusedError`, chained with `from`.
- **Code Brain 5 (BLOCK), never echo secrets or values.** No refusal repeats a setting's value. The
  tests assert this.
- **Code Brain 3 (BLOCK), structured logs.** No log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`.** The change passes Ruff and pyright
  and runs under `make check` in CI. The tests prove behavior at the boundaries (each end, end + 1,
  zero, wrong types), and they were committed before the code.
