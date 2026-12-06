Outcome: done

# Report: the pins check, rule 33's first test

Worker W-470, branch `hq/p2-s4-pins-check`, base `1add4b5`. Handoff:
`sds-hq/state/handoffs/p2-s4-pins-check.md`.

## What I built

- `src/sds/checks/pins_check.py`: `check_pins(root) -> Found`. It reads `pyproject.toml` and `uv.lock`
  with `tomllib` and runs no tool. The `THINGS` text is "locked dependencies and direct requirements".
  - Failed: a requirement in `[project].dependencies` or `[dependency-groups].dev` that isn't one
    `==` version; a locked dependency, other than the project, whose `source` isn't only a
    `registry`, that has no sdist and no wheel, or that has an sdist or a wheel without a
    `sha256:` hash of 64 lowercase hex characters; a direct requirement whose `==` version the lock
    doesn't hold for that name, or whose name the lock doesn't hold. Names are compared as PEP 503
    normalizes them.
  - Couldn't check: either file missing, unreadable, not UTF-8, or not valid TOML; a lock `version`
    that's absent or isn't the integer 1; a table or value of another shape, named by its key
    (for example `uv.lock: package[3].wheels isn't the shape the check reads`).
  - A finding names the file and the dependency's name and version, or the requirement's name or
    place. It never holds a hash or a requirement's raw text, so a URL requirement's `#sha256=`
    fragment or a credential in a URL can't be printed. An error is named by its type only.
- `("pins", check_pins)` is the last entry of `CHECKS` in `own_checks.py`.
- One `[[exception]]` in `word_exceptions.toml` for `ENTRIES_KEY: Final = "package"` in
  `pins_check.py`, worded like the `reader.py` entries. The lock's `revision` key isn't read.
- `tests/instance/test_rule_33.py`: this tree passes `check_pins`, judged through `run_check` with
  `answer is Answer.PASSED`, so a zero count can't pass. Written first and seen failing (import
  error) before the check existed.
- `tests/checks/test_pins_check.py`: 62 tests on trees under `tmp_path`, for every finding and every
  couldn't-check case. Every lock is built with the check's `ENTRIES_KEY`, and the URLs are made up,
  so the file holds no listed word.
- `tests/checks/test_make_check.py`: `"pins"` added to the end of `NAMES`. No other edit.

### Small choices the model leaves open

- A marker after `;` is allowed on a pinned requirement, as extras are; the pin is still one `==`
  version, and the lock comparison still applies.
- `===` (arbitrary equality) fails as unpinned.
- Versions are compared as exact strings. A pin written `==1.0` for a lock holding `1.0.0` fails.
  That answer is never passed, and the fix is to write the pin as uv locked it.
- A missing `[dependency-groups]` table or `dev` list, and a missing `[project].dependencies`, are
  read as empty. If the tree has nothing else, the count is zero and the answer is couldn't check.
- A non-string item in a requirement list, such as a PEP 735 `{ include-group = ... }`, is
  couldn't check, named by its key.
- A name the lock holds at two versions passes if the pin is one of them.
- The project is left out of the lock by its normalized `[project].name`, whatever its source.
  Any other editable, path, git, or URL source fails as not from a registry.
- A hash that's missing or isn't a string is a finding ("without a sha256 hash"), not a shape
  error.
- The count is every non-project lock entry plus every direct requirement.

## Tests and checks run

- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_470 make check` on the branch, before the
  report (commit `70d1a3c`): `all checks: passed`; `tests: passed (8743 tests collected, 8743
  passed …)`; `pins: passed (53 locked dependencies and direct requirements)`. 53 is 40 locked
  dependencies plus 13 direct requirements.
- The final `make check`, run on the clean tree at the branch's head, with this report committed and
  `origin/main` merged (a no-op; `main` was still `1add4b5`): see the PR's description, which gives
  the head's local and CI results. The expected count is 8,746: the base 8,683, plus 62 in
  `test_pins_check.py` and 1 in `test_rule_33.py`.
- An earlier head, `b080c5e` (before the two tests added for the last two mutations), passed
  `make check` locally and in the PR's CI (run `47681985164`): `all checks: passed`; `tests: passed
  (8744 tests collected, 8744 passed …)`; `pins: passed (53 locked dependencies and direct
  requirements)`.
- No timing-only failure of `test_a_long_line_is_read_in_a_few_seconds` occurred.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium, `main...HEAD`): four nits. I fixed one ("1 wheels" now reads "a wheel",
  with a test for each count). The other three are under concerns.

### Mutations

Each one was applied to `pins_check.py` alone, run against `tests/checks/test_pins_check.py`, and
reverted.

| Kind | Mutation | Test that caught it (`tests/checks/test_pins_check.py`) |
|---|---|---|
| Not one `==` version | `==` widened to `=+` | `test_a_direct_requirement_not_pinned_to_one_version_fails[idna===3.10]` |
| Not one `==` version | `*` allowed in the version | `test_a_direct_requirement_not_pinned_to_one_version_fails[idna==3.*]` |
| Not from a registry | any source holding a `registry` key accepted | `test_a_dependency_not_from_a_registry_fails` (registry plus git) |
| Not from a registry | a registry that isn't a string accepted | `test_a_dependency_not_from_a_registry_fails[{ registry = 3 }]` |
| No artifact | the no-sdist-and-no-wheel finding removed | `test_a_dependency_with_no_sdist_or_wheel_fails` (both cases) |
| No sha256 hash | the sdist finding removed | `test_an_sdist_without_a_sha256_hash_fails` (all five cases) |
| No sha256 hash | an empty `sha256:` accepted | `test_an_sdist_without_a_sha256_hash_fails` (the empty hash) |
| Pin differs from the lock | the version comparison removed | `test_a_pin_the_lock_holds_at_another_version_fails` |
| Pin not in the lock | the not-held finding removed | `test_a_pin_the_lock_doesnt_hold_fails` |
| Couldn't check | lock version 2 read | `test_a_lock_of_another_version_couldnt_check[2]` |
| Couldn't check | a TOML error no longer caught | `test_a_file_that_isnt_valid_toml_couldnt_check` (the `pyproject.toml` case) |
| Couldn't check | a lock entry no longer checked to be a table | `test_a_lock_entry_that_isnt_a_table_couldnt_check` |

Each mutation made exactly the named tests fail, and no others.

## Files changed

- `src/sds/checks/pins_check.py` (new)
- `src/sds/checks/own_checks.py` (import and one `CHECKS` entry)
- `src/sds/checks/word_exceptions.toml` (one `[[exception]]`)
- `tests/checks/test_pins_check.py` (new)
- `tests/instance/test_rule_33.py` (new)
- `tests/checks/test_make_check.py` (the `NAMES` line)
- `docs/superpowers/reports/p2-s4-pins-check-report.md` (this report)

## Self-review

- Every caught error becomes an answer by name; nothing returns passed for a file it couldn't read.
  `run_check` never sees a raw exception from this check, so no error text reaches the output.
- The check is one file of small functions; `ruff`'s complexity limit of 10 passes.
- No dependency was added. The requirement grammar is one strict pattern, not `packaging`.
- The real tree passes with no change to `pyproject.toml` or `uv.lock`; no recorded failure appeared.

## Concerns

- `README.md` lists the checks that `make check` runs and doesn't name `pins`. The handoff forbids
  touching `README.md`, so it's out of date by one check (build quality 7). It needs a follow-up.
- Only `[project].dependencies` and `[dependency-groups].dev` are checked for `==` pins, as the
  handoff says. A loose requirement in `[project.optional-dependencies]` or in another dependency
  group would pass the requirement half of the check. Its locked version and hashes are still
  checked, because the lock holds it.
- Versions are compared as exact strings, not PEP 440 equality (see the small choices). It can give a
  false failure, never a false pass.
- The Standards section doesn't cover parsing an outside file format by hand. I used one strict
  pattern for the requirement grammar, and refuse anything it doesn't match.

## Rules followed

- **5** (the flow runs one way): doesn't apply; the check is outside the flow.
- **6** (every stage is accounted for): doesn't apply; no stage or record is touched.
- **21** (work never waits silently): doesn't apply; no waiting work. The check reads two local files.
- **30** (everything from outside is checked before use): the two files hold names and versions
  that came from a registry through uv. Every value is checked for its type and shape before it's
  used, and an unexpected one is couldn't check.
- **11** (the record names who acted): doesn't apply; nothing is written to the record.
- **28** (SDS only adds to the record): doesn't apply; nothing is written.
- **19** (a member's app can't reach its instance): doesn't apply.
- **23** (a secret goes from the store to its user): a finding never holds a hash or a
  requirement's raw text, so a credential in a requirement's URL can't reach the output.
- **26** (each part has only the access its job needs): the check reads two files in the tree and
  runs no tool or network call.
- **14** (instances differ only in settings and secrets): the check holds the code's pins for every
  instance alike; no instance-specific path.
- **15** (one repeatable creation process): doesn't apply.
- **33** (everything an instance runs is pinned): this change's subject. `test_rule_33.py` holds the
  Python dependencies pinned by version and hash; its docstring names what it doesn't hold yet.
- **35** (the Warden's stop outranks everything): doesn't apply.

## Build qualities

1. One home: the lock's key, the file names, and the requirement lists are each one constant in
   `pins_check.py`; the tests import them.
2. Couldn't check is never fine: every file, encoding, version, and shape problem is couldn't check,
   and a zero count is couldn't check through `run_check`.
3. One part, one job: `pins_check.py` only reads and judges the pins.
4. Stated contract: it returns `Found` to `run_check`, as every check does.
5. Tests prove behavior: 63 tests, and each mutation in the preceding table is caught.
6. Nothing dead stays: no unused code.
7. A document says what the code does: the module and rule-test docstrings match the code.
   `README.md` doesn't yet name the check (see concerns).
8. A standard checked by a machine: rule 33's Python half is now part of `make check`.

## Standards followed

- **Code Brain 4** (never swallow an exception): `FileNotFoundError`, other `OSError`,
  `UnicodeDecodeError`, and `TOMLDecodeError` each become couldn't check, naming the file.
- **Code Brain 5** (never echo secrets): findings name a dependency or a requirement's name, never a
  hash or a requirement's text; tests assert a URL and a hash stay out of the reason.
- **Code Brain 3** (structured logs): no log line was added.
- **Code Brain 8** (no internals in an answer): an error is named by its type, never its text.
- **`linting-formatting`, `ci-gate`, `testing-strategy`**: `ruff` lint and format, pyright, and the
  full suite pass under `make check`; the tests run in CI with the rest.
