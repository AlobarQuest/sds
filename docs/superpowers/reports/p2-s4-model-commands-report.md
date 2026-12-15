Outcome: done

# p2-s4-model-commands: the npm toolchain module declares the commands a model may run, and the footprint picks them (D-166, first piece)

Branch `hq/p2-s4-model-commands`, based on `origin/main` at `266eccc` (unchanged when I merged before the final push).

## What I built

1. **npm's declared commands**, in a new file `src/sds/modules/toolchain/npm_commands.py` (a file of its own, not `npm.py`:
   `npm.py` is the dependency update's spec form and install, and this is a separate job). `DECLARED` is a read-only mapping
   (`MappingProxyType` over a literal, so the module holds no mutable dict) from a pick's name to its `AllowedCommand`, all exact
   (`paths=False`): `"test"` → `("npm", "test")`, `"build"` → `("npm", "run", "build")`, `"lint"` → `("npm", "run", "lint")`.
2. **`allowed_commands(picks: object) -> AllowedCommands`**, pure, the picks' commands in the picks' order; `()` gives
   `AllowedCommands(())`. It raises `NotDeclaredCommandsError(ValueError)`, in fixed words that repeat no pick, for: picks that
   aren't a tuple, or hold anything but `str`; a pick the module doesn't declare (the empty string included); a pick given twice.
3. **`MakePart.commands: tuple[str, ...] = ()`**, keyword-only (`KW_ONLY` sentinel), so every existing construction is
   unchanged. `__post_init__` calls `allowed_commands(self.commands)` and, on `NotDeclaredCommandsError`, raises
   `ValueError("a footprint's commands aren't distinct names the npm module declares")` from it, in the style of the
   repository's refusal. No names are copied into the footprint. No import cycle: `footprint` → `npm_commands` →
   `model_station.allowed_commands` → `checks`, `identity_and_secrets`; none of them imports `members_and_directives`
   (checked by importing each of `npm_commands`, `allowed_commands`, `landlord_launch_run`, `make.stage`, and
   `orchestrator.conveyor` alone in a fresh interpreter).
4. **Area statements**: `modules/toolchain/__init__.py` and `modules/__init__.py` name the picks in "Takes in" and the allowed
   commands or the refusal in "Gives out"; `members_and_directives/__init__.py` had no line on the Make part, so it now names the
   Make part and its reader in both, as it does the Release part. `npm_commands`' docstring and the toolchain statement say
   "Called by: the footprint's Make part, which checks its picks here; and not yet, Make for Change's model loop."

Small choices I made: the file split above; the error's name, `NotDeclaredCommandsError`; one fixed footprint message for all
three kinds of bad picks (the inner error, chained, says which); no accessor on `MakePart` that returns the `AllowedCommands`
(nothing calls one yet, build quality 6; the model loop can call `allowed_commands(part.commands)`).

## Tests (committed before the code, `abe8f47` and `01f4846`; code in `005d957`)

- `tests/modules/toolchain/test_npm_commands.py`: the exact declaration; each pick gives its exact command; picks keep their
  order; `()` gives an empty `AllowedCommands`; an undeclared pick (a marked text, `""`, `"Test"`, `"test "`, `"npm test"`,
  `"install"`) is refused without repeating it; a duplicate, non-tuples, and non-strings are refused; the error is a
  `ValueError`; with `check`, `npm test` and `npm run build` pass, and `npm test --watch`, `npm install x`, `sh -c "npm test"`,
  and an unpicked `npm run lint` fail.
- `tests/modules/toolchain/test_rule_34.py`: the function takes `picks` and nothing else; the declaration can't be added to at
  run time (`TypeError`); the module holds no mutable dict that could change it; a declared `AllowedCommand` can't be changed;
  commands a model might name (`("sh", "-c", ...)`, `"npm install x"`, `"npm test --watch"`, ...) aren't picks; every pick
  together allows only the declared commands, and `npm install x`, `sh -c ...`, `npm test --watch` fail `check`.
- `tests/members_and_directives/make_part/commands/test_rule_30.py`: rule 30 for the new field: undeclared, empty, duplicate,
  non-string, and non-tuple picks are refused with the footprint's message, which repeats no value.
- `tests/members_and_directives/test_make_part_commands.py`: default `()`; picks kept in order; keyword-only; frozen; equality
  includes the picks.
- Every existing `MakePart` test passes unchanged; no existing assertion changed.

Two later test-only commits changed how `test_rule_34.py` writes to the read-only mapping. `01f4846` sent it through
`typing.cast`, so pyright accepts it without a suppression comment. The next commit dropped `from operator import setitem`,
because "operator" is a listed word and the words check refused it. That was caught by the first full `make check`, whose
only test failure, `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, was the same words finding inside a copy
of the tree.

## Checks run

- Targeted, before the full run: `pytest tests/modules/toolchain tests/members_and_directives tests/modules/model_station`:
  581 passed. Ruff check and format: clean. Pyright on the changed files: 0 errors.
- `code-standards risk --repo .`: `normal`, so no vendor-review.
- `/code-review` (medium, `origin/main...HEAD`): no correctness bugs. Two nits, both left as is: (1) `members_and_directives`
  now imports from `sds.modules` (the handoff asks for this import and says to stop only on a cycle; there is none); (2)
  `MakePart` builds an `AllowedCommands` only to validate it (the handoff asks to validate by calling item 2's function).
- **`make check`**: see "Final check" below. My first local run, on `ee90ba9`, failed the words check ("operator", from
  `from operator import setitem` in `test_rule_34.py`); `1046375` fixes it.

## Final check

- **Final: CI, on `572d34e`** (after merging `origin/main` at `917c3b3`, sds #220; run 49619978682): `all checks: passed`;
  `tests: passed (16941 tests collected, 16941 passed)`; recorded failures: 0 failed. The commit after `572d34e` changes only
  this report.
- **CI, on `1046375`** (PR #221, run 49611637203): `all checks: passed`; `tests: passed (16939 tests collected, 16939
  passed)`; recorded failures: 0 failed. That's 16,939 collected, up from 16,884 at `266eccc` (+55). The commit after
  `1046375` changes only this report.
- **Locally, on `1046375`**, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_578`, which I created: lint, format, types, areas,
  words, secrets, and pins passed; `tests: failed (16939 tests collected)`. The only failing test was
  `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. It runs `make check` on a copy of the tree, and in that
  copy `tests/instance/web/test_health.py::test_not_ready_when_no_migration_is_applied` read "couldn't check" instead of
  "not ready". I ran it twice and got the same result both times. I believe it's this machine's PostgreSQL, not this change:
  run alone, `tests/instance/web/test_health.py` fails the same way (4 failed, 1 error; the roles the tests create get
  `fe_sendauth: no password supplied`) on an untouched `origin/main` checkout, as it does on this branch. This piece doesn't
  touch the record, the instance, or the health route. CI, on a clean server, passed everything.

## Files changed

- `src/sds/modules/toolchain/npm_commands.py` (new)
- `src/sds/modules/toolchain/__init__.py` (statement)
- `src/sds/modules/__init__.py` (statement)
- `src/sds/members_and_directives/footprint.py`
- `src/sds/members_and_directives/__init__.py` (statement)
- `tests/modules/toolchain/test_npm_commands.py`, `tests/modules/toolchain/test_rule_34.py` (new)
- `tests/members_and_directives/test_make_part_commands.py`, `tests/members_and_directives/make_part/commands/test_rule_30.py`
  (new)
- This report.

## Self-review

- The list is declared once (`DECLARED`); the footprint validates through `allowed_commands`, not a copy of the names.
- Nothing is caught and dropped: the footprint re-raises, chained.
- No refusal's text includes a pick; tests check this for marked values.
- No suppression comment added. No setting, outcome, entry kind, or actor kind added. No file outside the owned list touched.
- `make/stage.py` and `orchestrator/conveyor.py` are unchanged and still build `MakePart` with two fields.

## Concerns

- `members_and_directives` (a foundation) now imports from `modules` (`toolchain` and, through it, `model_station`). The handoff
  calls for it and there's no cycle, but it's the first import in that direction. If the toolchain ever needs to read the
  footprint, a cycle follows and this check would have to move behind the footprint's reader instead.
- The footprint's picks are validated against npm only, as the handoff says (npm is the only toolchain). When a second
  toolchain arrives, the footprint will need to say which module its picks come from.
- Locally, the clean-tree test fails on this machine's PostgreSQL. It fails the same way on `origin/main` (see "Final
  check"), so a local `all checks: passed` can't be shown here until the server's role authentication matches CI's. CI passed.
- Earlier, I started one full `own_checks` run by mistake, before the test database existed; its answer is superseded by the
  final run above. I also wrote one `make check` log to `/tmp`, outside the worktree, and deleted it when I finished.

## Rules followed

- **5** (the flow runs one way): nothing here moves work between stages. Doesn't apply beyond that.
- **6** (every stage is accounted for): no stage record is touched. Doesn't apply.
- **9** (a change that breaks the app never successfully rolled out): no rollout is touched; every existing test passes
  unchanged. Doesn't apply beyond that.
- **10** (two acceptances): Verify's acceptances aren't touched. Doesn't apply.
- **11** (the record names who acted): nothing is recorded. Doesn't apply.
- **13** (a model never holds a secret): the commands are plain argument lists with no credential. Nothing goes to a model here.
- **16** (SDS checks a step done by hand): no step done by hand. Doesn't apply.
- **21** (work never waits silently): pure code, no wait; calling it twice does no harm.
- **22** (nothing a model returns decides): the allowed list is built only from SDS's declaration and the footprint's picks; a
  model's reply isn't an input (`test_rule_34.py`).
- **23** (a secret never on a command line or in a log): the declared commands hold no secret; refusals repeat no input.
- **25** (a module acts only on what its work names): the module gives only the commands the member's picks name, and runs
  nothing.
- **27** (Release puts live the exact candidate): not touched. Doesn't apply.
- **28** (SDS only adds to the record): no record write. Doesn't apply.
- **30** (checked before it's used): the footprint's picks are checked when the Make part is built, and the function checks its
  own input's shape (`make_part/commands/test_rule_30.py`, `test_npm_commands.py`).
- **34** (Make can't change what Verify checks; a model runs only the commands its work allows): the work's commands come only
  from the module's read-only declaration and the member's picks (`tests/modules/toolchain/test_rule_34.py`).
- **35** (the Warden's stop outranks everything): no setting or switch added. Doesn't apply.
- **37** (a model's work has a budget): no model call here. Doesn't apply.

## Build qualities

1. One home: `DECLARED` holds the commands; the footprint checks through `allowed_commands`.
2. Not a check with three answers; a bad declaration or picks raises, never reads as fine.
3. One job each: `npm_commands` declares and builds; `MakePart` checks its picks.
4. The contract is `allowed_commands(picks) -> AllowedCommands` raising `NotDeclaredCommandsError`; tests check both sides.
5. Tests prove behavior, including against `check`, and they run.
6. Nothing dead: no accessor added that nothing calls.
7. Docstrings and area statements describe the code as it is.
8. Rule 30 and 34 tests are machine checks in `make check`.

## Standards followed

- **Code Brain 4** (never silently swallow an exception): the footprint re-raises `NotDeclaredCommandsError` as its own
  `ValueError`, chained, with a comment; nothing else is caught.
- **Code Brain 5** (never log or echo secrets or input): refusals are fixed text; tests check marked inputs aren't repeated.
- **Code Brain 3** (structured JSON logs): no log line added.
- **`linting-formatting`**: Ruff check and format clean; no suppression comment added.
- **`ci-gate`**: `make check` locally; CI on the PR.
- **`testing-strategy`**: tests written and committed first; behavior tests and rule tests, with no mocks.
