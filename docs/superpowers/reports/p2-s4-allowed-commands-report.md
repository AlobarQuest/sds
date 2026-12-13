Outcome: done

# Report: the model station's allowed-commands check (rule 34; D-163 A; piece L6a)

Branch `hq/p2-s4-allowed-commands`, on `origin/main` at `0ebeb8b`. `origin/main` had not moved when I
merged it before the final push.

## What I built

- A new module area, `src/sds/modules/model_station/`. Its `__init__.py` says what it takes in (the
  commands a work allows, and one command a model asked for) and what it gives out (allowed with the
  command as a tuple, refused in fixed words, or couldn't check in fixed words). It also says
  "Called by: not yet; Make for Change".
- `src/sds/modules/model_station/allowed_commands.py`:
  - `NotAnAllowedCommandError(ValueError)` refuses a bad declaration when it is built.
  - `AllowedCommand(lead, paths)` is a frozen dataclass. `lead` is checked by `checked_command`,
    imported from `identity_and_secrets/landlord_launch_run.py`, its one home. That check refuses an
    empty lead, a non-text argument, a NUL, and an over-long argument. A lead given as a list is
    kept as a tuple. `paths` must be a `bool`.
  - `AllowedCommands(entries)` is a frozen tuple of `AllowedCommand`s. It refuses duplicates and
    entries that aren't a tuple of `AllowedCommand`.
  - `check(allowed, asked) -> Checked`. `Checked` holds a checks-foundation `Result` (built by
    `run_check`, from a `Found` or a `CouldntCheckError`) and the command as a `tuple[str, ...]`
    when the result passed, and only then. The three answers:
    - passed: the command matches an entry.
    - failed: `NOT_ALLOWED`, in fixed words.
    - couldn't check: `NOT_A_COMMAND`, in fixed words, for any shape that `checked_command`
      refuses.
  - Matching is exact tuple equality, on arguments that are exactly `str`.
    - With `paths=False`, the command must equal the lead.
    - With `paths=True`, the command must start with the lead, followed by one or more paths.
    - A path is not empty, doesn't start with `-` or `/`, holds no `\`, and has no `..` part when
      split on `/`. A NUL is already refused by `checked_command`.
- Nothing calls these yet. I did not edit `src/sds/modules/__init__.py`, as the handoff said:
  **HQ still needs to add the `model_station` line to that statement.**

## Small choices I made (the model leaves them open)

- The answer type is `Checked(result, command)`. `Result` has no place for a value, so the command
  sits beside it. The `command` field is left out of `repr` (`field(repr=False)`): even an allowed
  command was written by a model.
- The check's name is `"the command is one the work allows"`. `Found` counts 1 "command asked for".
- An empty `AllowedCommands(())` is allowed, and it refuses every command.
- The same lead with `paths=False` and with `paths=True` makes two separate entries, not a
  duplicate, because they allow different commands.
- A path of `.` or `./x` is allowed: it has no `..` part.

## Tests and checks run

- **Tests first.** I wrote the tests before the module. They failed to collect with
  `ModuleNotFoundError: sds.modules.model_station.allowed_commands`. After the module was written,
  `tests/modules/model_station` and `tests/make/test_rule_34.py` gave 79 passed.
- **New tests:** `tests/modules/model_station/`.
  - `test_allowed_commands.py`:
    - an exact command is allowed, and comes back as a tuple;
    - one extra argument is refused;
    - a lead with paths is allowed with one path and with three;
    - a lead with paths is refused with zero paths;
    - each bad path is refused: `-x`, `--config=a`, `/etc/x`, `a/../b`, `..`, `a\b`, and empty;
    - a lead that differs by case, by a trailing character, or by prefix is refused, as is a
      single shell-line argument;
    - empty allowed commands refuse everything;
    - a declaration is refused for an empty lead, a lead of the wrong shape, a non-bool `paths`, a
      duplicate entry, or entries that aren't a tuple;
    - the same lead with and without paths makes two entries.
  - `test_rule_30.py`: these shapes are couldn't check, with `NOT_A_COMMAND`, against both a narrow
    and a wide allowed set:
    - text, bytes, `None`, a mapping, or a set instead of a sequence;
    - a sequence holding a non-text or bytes;
    - an empty sequence, or an empty first argument;
    - an argument holding a NUL;
    - an argument longer than `LONGEST_ARGUMENT`;
    - more than `MOST_ARGUMENTS` arguments;
    - text that UTF-8 can't encode.

    Both limits are imported from `landlord_launch_run`, never copied. The longest command the
    contract allows is compared, not refused.
  - `test_rule_23.py`: a secret-shaped text is built at run time. No refusal, reason, `str` or
    `repr` of the result, or `repr` of the answer holds it, or its first 8 characters, for ten kinds
    of refused and couldn't-check commands. An allowed answer's `repr` doesn't hold it either.
- **`tests/make/test_rule_34.py`, additions only:**
  - `test_rule_34_a_command_the_work_does_not_allow_is_refused`, with 4 cases: another
    subcommand, a config flag after the lead, a flag before the paths, and `sh -c`.
  - `test_rule_34_a_command_the_work_allows_is_allowed`, with 2 cases.

  I added one import line and one sentence to the docstring. No existing assertion changed.
- **`make check`, locally**, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_560`, a
  database I created with `createdb`. It ran on the merged branch, which is the code's final state.
  - lint, format, and types: passed. The first run caught a type error in one test, which passed a
    list where the type is `tuple`. I fixed it with a parametrized case.
  - tests: **15,299 collected** (15,231 at `0ebeb8b`, +68), 14,161 passed. **Every failure and
    error is this host's `fe_sendauth: no password supplied`** (2,270 `OperationalError`s). This
    host's `pg_hba` accepts only the `devon` role over TCP, so the record tests' own role logins
    fail, as earlier workers on this host also reported. The nested clean-tree check fails for the
    same reason.
  - No failure is in `tests/modules/model_station` or `tests/make/test_rule_34.py`.
  - The other lines read: `recorded failures: 0 failed`, `areas: passed (1175 files of code)`,
    `words: passed (1184 files)`, `secrets: passed (1404 files, and 2908 versions of files and 231
    commits)`, `secret files: passed`, `pins: passed`, and `exception text: passed (1174 files of
    Python)`.
  - A second local run after the report commit gave the same lines.
- **CI on PR #202**, [run 49047185970](https://github.com/AlobarQuest/sds/actions/runs/49047185970),
  on the report commit `make check` passed in 10m16s. The log reads:
  - `tests: passed (15299 tests collected, 15299 passed …)`
  - `recorded failures: 0 failed`
  - `areas: passed (1175 files of code)`
  - `words: passed (1184 files)`
  - `secrets: passed (1405 files, and 2909 versions of files and 233 commits)`
  - `all checks: passed`

  This commit changes only this report.
- **`code-standards risk`:** `normal`, so I did not run `vendor-review`.
- **`/code-review` (medium)** gave three nits:
  1. `allows` was hard to read. I rewrote it as one expression.
  2. A path is judged by its text, so a symlink isn't caught. I stated this in the docstring, and
     raise it under concerns, with `@file`.
  3. A `paths=False` entry is redundant beside a `paths=True` entry for the same lead. This is
     wrong: `paths=True` needs at least one path. I made no change.

## Files changed

- `src/sds/modules/model_station/__init__.py` (new)
- `src/sds/modules/model_station/allowed_commands.py` (new)
- `tests/modules/model_station/conftest.py`, `test_allowed_commands.py`, `test_rule_23.py`, and
  `test_rule_30.py` (new)
- `tests/make/test_rule_34.py` (additions only)
- this report

## Self-review

- The command's shape has one home, `checked_command`, used for both the declared lead and the asked
  command. The test limits are imported from it.
- No branch reads an exception's text. `ValueError` from `checked_command` becomes a fixed reason by
  its type. Each `except` has a comment saying why the error isn't swallowed.
- `run_check` adds an error's text only for an unexpected exception. The comparison of `str` tuples
  can't raise one, and a shape error is caught before `run_check` is called. So no reason can carry
  an argument.
- The answer can't be read as true or false: `Result.__bool__` raises, and the tests compare with
  `is`.

## Concerns

1. **Response files and links.** Some tools read a path argument starting with `@` as a file of
   more arguments (ruff, prettier, and javac among them), which could bring in a config flag. A
   path that is a symlink can also lead out of the member's copy. HQ's path rule is stated exactly,
   so I neither widened nor narrowed it. Whether to refuse a leading `@` (and `~`, which is
   harmless with no shell), and where symlinks are held (the launch, or the station resolving each
   path), is HQ's call when the station is scoped.
2. **`src/sds/modules/__init__.py`** doesn't name the new area yet. HQ adds that line in a later
   piece, as the handoff says.
3. The local database tests can't run on this host (`pg_hba`, above). This doesn't come from this
   change.
4. One slip of mine: I wrote one `make check` log to a file in `/tmp`, outside the worktree, and
   deleted it after reading it.

## Rules followed

- **5, 6, 11, 21, 28, 35:** don't apply. No stage, record entry, time limit, or switch is touched.
  The check is pure, so running it a second time does no harm.
- **13, 22, 37:** don't apply yet. No model is called and no credential is held. The answer decides
  only whether a command may be passed to the landlord.
- **25:** doesn't apply. The check acts on nothing, and deletes nothing.
- **23:** held by `tests/modules/model_station/test_rule_23.py`. No reason or `repr` repeats an
  argument, including a secret-shaped one built at run time. The command field is `repr=False`.
- **30:** held by `tests/modules/model_station/test_rule_30.py`. The model's command is checked by
  `checked_command` before it is compared, and every other shape is couldn't check.
- **34:** held by `tests/make/test_rule_34.py::test_rule_34_a_command_the_work_does_not_allow_is_refused`
  and `::test_rule_34_a_command_the_work_allows_is_allowed`. The rule's other half is unchanged and
  still held by that file's earlier tests.

## Build qualities

1. One home: the command shape and limits come from `landlord_launch_run`, imported, never copied.
2. Three answers: a shape that can't be read is couldn't check, never allowed. Tested in
   `test_rule_30.py`.
3. One job: one small module (111 lines) that does only the check.
4. A stated contract: the area's statement and the module docstring state it, and the tests check
   it.
5. The tests prove behavior, and they ran: 79 targeted tests pass, plus the full suite.
6. Nothing dead: "Called by: not yet; Make for Change" is stated, as the handoff asks.
7. The docstrings say what the code does, including the limit that a path is judged by its text
   alone.
8. Machine-checked: the rule tests run in `make check`.

## Standards followed

- **Code Brain 5 (BLOCK), no echoing secrets:** reasons are fixed constants and the command is
  `repr=False`. `test_rule_23.py` holds this.
- **Code Brain 4 (BLOCK), no silent swallow:** both `except ValueError` blocks turn the error into an
  answer by name (`NotAnAllowedCommandError`, or couldn't check), each with a comment.
- **Code Brain 3 (BLOCK), JSON logs:** no log line is added.
- **Code Brain 8 (WARN), no internals in an answer:** no error's text reaches a reason.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** ruff lint and format and pyright pass. The
  tests were written first, and the full gate runs in CI.
- **A concern the standards don't cover:** argument injection through response files (`@file`) and
  symlinks. See concern 1.
