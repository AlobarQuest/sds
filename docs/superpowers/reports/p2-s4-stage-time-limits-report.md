Outcome: done

# Report: each stage's time limit as the instance's settings (p2-s4-stage-time-limits)

Worker W-575. Branch `hq/p2-s4-stage-time-limits`, based on `origin/main` at `40dcb32` (still the tip when I
fetched before the final run).

## What I built

- **`src/sds/orchestrator/limit_settings.py` (new).**
  - `SEVEN_DAYS` (604,800) is the ceiling, declared once.
  - `TIME_LIMIT_SETTING_OF` is a read-only mapping from each `Stage` to its `WholeNumber`. It's
    built by a comprehension over `Stage`, so the list of stages has one home.
  - Each setting is named `<stage value, lowercase, spaces to underscores>_time_limit`, from
    `intake_time_limit` to `watch_and_report_time_limit`. Each has `lowest=1`,
    `highest=SEVEN_DAYS`, `zero_allowed=False`, and no default. Its `meaning` names its stage and
    says that work waiting there longer is raised as an alert.
  - `TIME_LIMIT_SETTINGS` is that mapping's values, in stage order.
- **`check_time_limit(stage, value) -> timedelta`.** It refuses a value the stage's setting doesn't
  allow with a `ValueError`. The message names the setting and its range, never the value. A caught
  `WrongTypeError` becomes that refusal. It returns a `timedelta`, which is what `TimeLimits` takes.
- **`check_the_wait_is_below_watch_and_reports_limit(settings)`.** This is the cross check at
  start. It calls `check_wait(WAIT's value, Watch and report's limit)`, so the comparison isn't
  copied. A `ValueError` from it becomes a `SettingsRefusedError` with
  `"watch_and_report_wait: it isn't below watch_and_report_time_limit"`, which names both settings
  and no value.
- **`src/sds/instance/the_instances_settings.py`.** The seven settings are added to
  `THE_INSTANCES_SETTINGS`, after the launch settings. The cross check is added to the end of
  `_CROSS_SETTING_CHECKS`. The docstring's list now has the stage limits and four cross checks, in
  order.
- **`src/sds/orchestrator/limits.py`.** Only the docstring changed: one sentence saying the values
  are the instance's settings, declared in `sds.orchestrator.limit_settings`.

Nothing builds a `TimeLimits` or an `Orchestrator` from these settings yet. Per the handoff, that's
the wiring piece.

## Tests and checks run

Commits, in this order:

1. `974c73a`: the tests.
2. `87188a6`: a fix to the tests. The good file's Watch and report limit had to be above a day.
3. `218cf08`: the code.

- **`tests/instance/start/time_limits/test_rule_20.py`.**
  - The names, and what each `meaning` holds.
  - A missing value refuses and is named, for each of the seven.
  - These values refuse and are named for each of the seven: `0`, `-1`, `1.5`, `"600"`, the
    ceiling plus one, and a marker (7,291,473). Neither the marker nor the ceiling plus one appears
    in a refusal.
  - Each end of the range reads.
  - A wait equal to Watch and report's limit refuses, and so do two waits above it. The refusal
    names both settings and holds neither value.
  - A wait one second below the limit reads.
  - The wait's refusal comes after the install's.
  - A bad Watch and report limit stops the cross check.
- **`tests/instance/start/time_limits/test_rule_32.py`.**
  - The ceiling is seven days.
  - Each range is 1 to `SEVEN_DAYS`, with zero not allowed.
  - `check_time_limit` returns the value in seconds.
  - It refuses `0`, `-1`, `1.0`, `"600"`, `True`, `None`, the ceiling plus one, and the marker, by
    name and without the value.
  - A value that can't be read (`[60]`, `true`, `"sixty"`, `{}`) refuses, for each stage.
- **`tests/instance/start/time_limits/test_rule_21.py`.** One test: every `Stage` has exactly one
  time-limit setting, in stage order. The names differ, each setting is in `THE_INSTANCES_SETTINGS`
  exactly once, and the good file gives each a value.
- **`tests/instance/start/conftest.py`.** The good file gains the seven, at 3,600 each. Watch and
  report's is 172,800, which is above both the file's wait (600) and the highest wait allowed
  (`A_DAY`). The existing `wait/test_rule_20.py` reads a wait of a day, so a limit of a day would
  have failed it.
- **`tests/instance/start`.** 323 passed once the code was in. Before the code, the run failed as
  expected: 184 failed, 139 passed.
- **`code-standards risk`:** `normal`, so `vendor-review` wasn't needed.
- **`/code-review` (medium):** two nits, and I made no change for either. See the self-review.
- **`make check` in CI on PR #217, at `747700f`:** `all checks: passed`, with these lines:
  - `tests: passed (16828 tests collected, 16828 passed ...)`. That's 16,644 at `40dcb32`, plus
    the new tests.
  - `recorded failures: 0 failed`
  - `areas: passed (1257 files of code)`
  - `words: passed (1266 files)`
  - `secrets: passed (1503 files, and 3141 versions of files and 249 commits)`

  `747700f` is the report commit with `origin/main` merged in, and `origin/main` was still at
  `40dcb32`.
- **`make check` locally, at `747700f`.** I ran it twice, with `SDS_TEST_DATABASE` naming
  `sds_test_hq_w_575`, a database I created. I've dropped it, and no role with its prefix is left.
  - The outer run collected 16,828 tests.
  - lint, format, types, `recorded failures: 0 failed`, areas, words, secrets, secret files,
    pins, and exception text all passed.
  - The tests line failed, on one test only: `test_make_check.py::test_the_clean_tree_is_passed`.
    Its nested run failed `tests/instance/web/test_health.py::test_not_ready_when_no_migration_is_applied`
    with `fe_sendauth: no password supplied`.
  - This host's `pg_hba` accepts only the `devon` role over TCP, as earlier reports note. The same
    file fails the same way at `origin/main`, which I ran in a throwaway worktree I've since
    removed. CI passes it. This change touches no database code.

## Files changed

- `src/sds/orchestrator/limit_settings.py` (new)
- `src/sds/orchestrator/limits.py` (docstring only)
- `src/sds/instance/the_instances_settings.py`
- `tests/instance/start/conftest.py`
- `tests/instance/start/test_the_instances_settings.py`
- `tests/instance/start/time_limits/test_rule_20.py`, `test_rule_21.py`, `test_rule_32.py` (new)
- This report

## Self-review

`/code-review` raised two nits:

- **`check_time_limit` has no caller in `src` yet.** The handoff's item 2 asks for it, as
  `check_launch_setting` was added before its caller. It is the check the wiring piece uses when it
  builds `TimeLimits`, so I kept it.
- **The cross check calls `check_wait`, which checks the wait's range again.** The handoff's item 3
  says to call it or share one helper rather than copy the comparison. Calling it keeps
  `wait.py` unchanged. The cross checks run only after every setting has read, so the range branch
  can't fire here. I kept the call.

My own choices, where the model left them open:

- **The helper takes the `Stage`, not the setting, and returns a `timedelta`.** This fits the
  wiring: one call for each stage builds the mapping that `TimeLimits` takes.
- **The mapping is a `MappingProxyType`,** so it can't be changed after import.
- **The settings go last in `THE_INSTANCES_SETTINGS`, and the cross check goes last in
  `_CROSS_SETTING_CHECKS`.**

## Concerns

- **An existing assertion changed, which is one of the stop points.** In
  `tests/instance/start/test_the_instances_settings.py`:
  - The count goes from 18 to 25, and the test is renamed `..._all_twenty_five`.
  - Both expected tuples gain `*TIME_LIMIT_SETTINGS`.

  This follows directly from item 4, and nothing was loosened. L7a did the same in
  `p2-s4-make-launch-settings-report.md`, so I followed that and am naming it here rather than
  stopping.
- **The walk in `test_every_setting_declared_under_sds_is_read_at_a_start` changed.** It now also
  collects the settings held in a module-level `Mapping`. Its assertions are unchanged. Without
  this, the walk couldn't see settings built from `Stage` into a mapping. The only alternative was
  seven separate module-level constants, which would list the stages a second time (build quality
  1). The walk now finds more, never less.
- **`check_time_limit` and `check_launch_setting` have the same shape.** They are about six lines
  each: a `typed`, an `allows`, and a refusal that names the setting. A shared helper would belong
  in `instance/kinds.py` or a sibling file. I couldn't touch either in this piece. This is a
  candidate for a later cleanup.
- **A check between Make's stage limit and the launch's time limit.** I think it's needed: Make's
  stage limit should be at least the launch's time limit (`make_launch_time_limit`). Otherwise
  work at Make is raised as past its limit while its launch can still be running. It's left out, as
  the handoff says.
- **A sanity check between stages is also absent.** Nothing checks one stage's limit against
  another's. I don't think one is needed.

## Rules followed

- **Rule 1** doesn't apply. No change reaches Decide here.
- **Rule 2** doesn't apply. There's no act by SDS.
- **Rule 4** doesn't apply. Intake is unchanged.
- **Rule 5** doesn't apply. The flow is unchanged.
- **Rule 6** doesn't apply. No stage's account is changed.
- **Rule 7** doesn't apply. No approval or directive is involved.
- **Rule 8** doesn't apply. No house rule is involved.
- **Rule 9** doesn't apply. There's no rollout or rollback.
- **Rule 10** doesn't apply. There's no acceptance.
- **Rule 11** doesn't apply. No record entry is written.
- **Rule 16** doesn't apply. There's no step done by hand.
- **Rule 18** doesn't apply. No landlord or credential is involved.
- **Rule 20** is met. The start refuses a missing, mistyped, zero, or over-ceiling value of each of
  the seven, and names it. It refuses a wait not below Watch and report's limit, naming both
  settings. Tests are in `time_limits/test_rule_20.py`.
- **Rule 21** is met. Every stage has exactly one time-limit setting, built from `Stage`
  (`time_limits/test_rule_21.py`). Work held back by the wait for its whole limit is refused at
  start.
- **Rule 23** is met. No secret is involved, and no refusal repeats a value.
- **Rule 24** doesn't apply.
- **Rule 27** doesn't apply.
- **Rule 28** doesn't apply. Nothing touches the record.
- **Rule 30** is met. The settings come from the configuration file, and each is checked before
  it's used: at read, and again by `check_time_limit`.
- **Rule 31** doesn't apply.
- **Rule 32** is met. Each setting's `highest` is `SEVEN_DAYS`, with `lowest` 1 and zero not
  allowed. A value that can't be read refuses (`time_limits/test_rule_32.py`).
- **Rule 34** doesn't apply.
- **Rule 35** doesn't apply. Nothing here can override a stop.
- **Rule 36** doesn't apply.
- **Rule 37** doesn't apply. `Budget` is out of scope.

## Build qualities

1. **Every fact has one home.** The stages come from `Stage`. The ceiling is `SEVEN_DAYS`. The
   comparison is `check_wait`'s, which is called, not copied. The tuple is derived from the mapping.
   One near-copy remains, the helper's shape, and it's listed under concerns.
2. **"Couldn't check" is never "fine".** A value that can't be read refuses. A `WrongTypeError`
   becomes a refusal.
3. **One part does one job.** The new file is 70 lines: the declarations, one value check, and one
   cross check.
4. **Parts talk through a stated contract.** Settings reach the start through
   `THE_INSTANCES_SETTINGS` and `_CROSS_SETTING_CHECKS`. Tests check both.
5. **Tests prove behavior, and they run.** They were written first, failed before the code, and
   pass after it.
6. **Nothing dead stays.** `check_time_limit` has no caller in `src` yet. The handoff asks for it,
   for the wiring.
7. **Documents say what the code does.** The docstrings of `the_instances_settings.py` and
   `limits.py` are updated.
8. **A standard that matters is checked by a machine.** The rules are held by rule tests and by
   `make check`.

## Standards followed

- **Code Brain 4 (BLOCK), never swallow an exception.** A `WrongTypeError` becomes a named
  `ValueError`. A `ValueError` from `check_wait` becomes a `SettingsRefusedError`, chained with
  `from`.
- **Code Brain 5 (BLOCK), never echo secrets or values.** No refusal holds a value. The tests assert
  that a marker and the ceiling plus one are absent.
- **Code Brain 3 (BLOCK), structured logs.** No log line was added.
- **Roads (`linting-formatting`, `ci-gate`, `testing-strategy`).** Ruff check and format pass. The
  tests match on exception types and on the typed `problems` field. `make check` is the gate.
