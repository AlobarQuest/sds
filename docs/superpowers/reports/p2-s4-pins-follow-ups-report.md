Outcome: done

# Report: the pins check's follow-ups (step 4)

Worker W-472. Branch `hq/p2-s4-pins-follow-ups`, base `272cd02`. `origin/main` was still `272cd02`
at the final merge, so the merge changed nothing.

## What I built

HQ's choices 1 to 4 from sds #108's follow-ups, as written.

1. **The project's own lock entry.** `check_pins` skips an entry under the project's normalized
   name only when its `source` equals one of `PROJECT_SOURCES`, a named constant holding
   `{ editable = "." }` and `{ virtual = "." }`. Any other entry under that name is examined: a
   registry copy is counted and checked for hashes, and any other source fails as not from a
   registry. The comparison is exact dictionary equality, so a source with an extra key isn't
   skipped.
2. **Requirements that live elsewhere.** `_requirements` gives couldn't check when
   `[project].dependencies` is missing (`pyproject.toml: [project].dependencies is missing`), or
   when `[project].dynamic` names `dependencies` or `optional-dependencies`
   (`pyproject.toml: [project].dynamic names <key>, so they aren't in pyproject.toml`).
   `[project].dynamic` is read through `_expect(..., list)`, so a string or a number there is
   couldn't check by key instead of a substring match or a `TypeError`. A missing
   `[project.optional-dependencies]` or `[dependency-groups]` table still holds no requirements.
3. **Every requirement list.** `[project].dependencies`, every list under
   `[project.optional-dependencies]`, and every list under `[dependency-groups]` are checked for
   `==`. Each finding names its list's key, for example `[dependency-groups].lint` or
   `[project.optional-dependencies].fast`. An entry that isn't a string stays couldn't check.
   `REQUIREMENT_LISTS` had no other reader, so I removed it. `REQUIREMENT_KEYS` is the one list of
   `[project]` keys that `dynamic` can name. The module docstring now names the lists it reads,
   the skip by source, and the new couldn't check cases.
4. **README.** The `make check` row lists `pins`. A new paragraph under "What `make check`
   answers", after the secret files paragraph, says what the pins check fails on, when it gives
   couldn't check, and that `src/sds/checks/pins_check.py` says what it reads.
5. **Existing tests.** Two `BAD_PROJECTS` texts (the `include-group` one and the
   `dependency-groups = 3` one) gained `dependencies = []`, so each still reaches the key it names.
   To keep lint passing, I split the first of those two strings into two adjacent literals. The
   resulting string is the same. No assertion changed. `tests/instance/test_rule_33.py` is
   unchanged; its docstring stays accurate.

## Tests and checks run

- **Tests first:** I wrote 17 new test cases before the code. 15 failed against `272cd02`'s
  check, each for the expected reason (it passed or examined the wrong count). The 2 that passed
  already (`virtual` source skipped, a project with no groups or extras) pin behavior that the
  change must keep.
- `.venv/bin/pytest tests/checks/test_pins_check.py tests/instance/test_rule_33.py`: 80 passed.
- `check_pins` on this tree: `pins: passed (53 locked dependencies and direct requirements)`,
  the same count as on `272cd02`.
- **`make check`** on `88058ce`, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_472`
  (local PostgreSQL; the test suite needs one, as earlier workers' reports show):
  - `lint: passed (647 Python files)`, `format: passed`, `types: passed`
  - `tests: passed (8764 tests collected, 8764 passed …)`, which is the base 8,747 plus 17 new
  - `recorded failures: 0 failed`
  - `areas: passed`, `words: passed (656 files)`, `secrets: passed`, `secret files: passed`
  - `pins: passed (53 locked dependencies and direct requirements)`
  - `all checks: passed`
- My first `make check` run, before that one, failed on lint (a 110-character line in the edited
  `BAD_PROJECTS` text, which I then split). Its tests answer also failed because I hadn't set
  `SDS_TEST_DATABASE`. Neither was a timing failure, and I didn't rerun anything for timing.
- **Final local `make check`** on `75cbe98`, the commit that added this report: `tests: passed
  (8764 tests collected, 8764 passed …)`, `pins: passed (53 locked dependencies and direct
  requirements)`, `all checks: passed`.
- **CI** on PR #110 (`75cbe98`, run 47693629219): `make check` passed in 7m6s, with
  `tests: passed (8764 tests collected, 8764 passed`, `pins: passed (53 locked dependencies and
  direct requirements)`, and `all checks: passed`. This commit changes only this report, and the
  PR's CI runs on it too.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium, `272cd02..HEAD`): four findings. See the self-review section.

### Mutations, one for each choice

I made each mutation to `pins_check.py` alone, ran `tests/checks/test_pins_check.py`, then
restored the file. Each mutation was caught.

| Choice | Mutation | Caught by |
|---|---|---|
| 1 | Skip the project's entry by its name alone again (drop `and entry.get("source") in PROJECT_SOURCES`) | `test_a_registry_copy_under_the_projects_name_is_examined`, and all 3 cases of `test_another_source_under_the_projects_name_fails` (4 failed) |
| 2 | Read a missing `[project].dependencies` as empty (`table.get("dependencies", [])`, no raise) | `test_missing_direct_requirements_couldnt_check` (1 failed) |
| 3 | Check only `dev` (keep only the `dev` group, no extras) | `test_a_requirement_in_any_group_is_checked`, `test_a_requirement_in_an_extra_is_checked`, `test_pinned_extras_and_groups_are_counted_and_pass`, 2 cases of `test_a_requirement_list_of_another_shape_couldnt_check`, `test_a_group_that_isnt_a_list_couldnt_check` (6 failed) |

## Files changed

- `src/sds/checks/pins_check.py`
- `tests/checks/test_pins_check.py`
- `README.md` (the `make check` row and the new paragraph only)
- `docs/superpowers/reports/p2-s4-pins-follow-ups-report.md` (this report)

## Self-review

`/code-review` raised four findings:

1. **A self-referencing extra or group fails.** For example, `all = ["demo[fast]"]` has no `==`,
   so it fails as `demo in [project.optional-dependencies].all isn't pinned`. This is a false
   failure, never a false pass, and this tree has no such entry. Skipping a requirement by the
   project's name would add a way to pass that the handoff doesn't describe, so I left it out.
   See Concerns.
2. **`[tool.uv].dev-dependencies` isn't read.** uv's older dev list can hold a loose requirement
   while the check passes. That's a possible false pass of the same kind as follow-up 4, but the
   list is outside choice 3's three lists. See Concerns.
3. **A missing `[project].dependencies` is couldn't check, even though PEP 621 allows it.** HQ's
   choice 2 asks for exactly this, so I kept it.
4. **`{ include-group = "x" }` in any group is couldn't check.** Choice 3 and "Left out, on
   purpose" keep this as it is. The change widens it from `dev` to every group.

Other points I checked:

- A `source` that isn't a table (for example, a string) is compared with `in` without raising,
  isn't skipped, and then reaches `_expect(..., dict)`, so it's couldn't check, as before.
- The skip comes before the `version` read, so a project entry without a version still passes
  when its source is `.`, as at `272cd02`.
- The literal key `"dependencies"` appears in `REQUIREMENT_KEYS` and again in `_requirements` for
  the missing-key check. These are TOML key names in one function, and I judged a constant for one
  of them as more indirection than it saves.

## Concerns

- **`[tool.uv].dev-dependencies`** (review finding 2) is a possible false pass outside this
  handoff's lists. A later piece can read it, or answer couldn't check when it's present. This
  tree doesn't use it.
- **Self-referencing extras** (review finding 1) give a false failure. A later piece can decide
  whether to allow `<project>[extra]` without `==`.
- **The test database:** the handoff says no test here needs a database, and none of mine does.
  The full `make check` still needs `SDS_TEST_DATABASE` for `tests/record/`, so I created a local
  database, `sds_test_hq_w_472`, following earlier workers' naming. I left it in place.

## Rules followed

- **5 (the flow runs one way):** Doesn't apply. The change is a check, and nothing in it moves
  work between stages.
- **6 (every stage is accounted for):** Doesn't apply. The check writes no record.
- **11 (the record names who acted):** Doesn't apply. The change adds nothing to the record.
- **14 (instances differ only in settings and secrets):** The check reads the same two files in
  every instance, and it has no setting that varies between instances.
- **15 (one repeatable process creates an instance):** Doesn't apply. The change doesn't touch
  instance creation.
- **19 (a member's app can't reach its instance):** Doesn't apply. The check reads files in the
  repository only.
- **21 (work never waits silently):** The check reads two files and runs no tool, so it holds no
  wait. Running it again does no harm.
- **23 (a secret goes from the store to the thing that uses it):** The check reads no secret. A
  finding never contains a hash or a requirement's text; the existing tests assert that.
- **26 (each part has only the access its job needs):** The check only reads `pyproject.toml` and
  `uv.lock`.
- **28 (SDS only adds to the record):** Doesn't apply. The change doesn't write to the record.
- **30 (what arrives from outside is checked before use):** Both files are read through `_expect`
  shape checks, now including `[project].dynamic`, every extra, and every group. A shape the check
  doesn't read is couldn't check by key.
- **33 (everything an instance runs is pinned):** This is the rule the check holds. Choices 1 to 3
  close three ways the check could pass while a dependency wasn't pinned. Rule 33's test,
  `tests/instance/test_rule_33.py`, still passes on this tree.
- **35 (the Warden's stop outranks everything):** Doesn't apply. The check takes no action.

## Build qualities

1. **Every fact has one home:** The project's two allowed sources live in `PROJECT_SOURCES`, and
   the `[project]` keys that `dynamic` may name live in `REQUIREMENT_KEYS`. One exception: the key
   name `"dependencies"` is also written in `_requirements` for the missing-key check (see the
   self-review).
2. **Couldn't check is never reported as fine:** Requirements defined outside the file, or a
   missing `[project].dependencies`, are now couldn't check instead of an empty list. A registry
   copy under the project's name is examined instead of skipped. Lists other than `dev` are read.
3. **One part does one job:** `_requirements` still only gathers the requirement lists, in about
   twenty lines.
4. **Parts talk through a stated contract:** The check still returns a `Found` to `run_check`.
5. **Tests prove behavior, and they run:** 17 new test cases, collected and run in `make check`.
   Each of the three mutations is caught.
6. **Nothing dead stays:** I removed `REQUIREMENT_LISTS` once nothing read it.
7. **A document says what the code does:** The module docstring and the README now name every
   list the check reads and every couldn't check case. The README's `make check` row lists `pins`.
8. **A standard that matters is checked by a machine:** Rule 33's check now covers more of what it
   claims.

## Standards followed

- **Code Brain 4 (BLOCK), never silently swallow an exception:** The change catches no new
  exception. Each new case raises `CouldntCheckError` with a message naming the key, and
  `run_check` turns that into couldn't check.
- **Code Brain 5 (BLOCK), never log or echo secrets:** A finding names a package and a list key,
  never a hash or a requirement's text. No log line was added.
- **Code Brain 3 (BLOCK), structured JSON logs:** Doesn't apply. No log line was added.
- **Code Brain 8 (WARN), no internals in an answer:** The new messages name a key and the file.
  They don't include an exception's text.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format and
  pyright pass. The tests are in the `make check` gate. Each choice has a test that fails when the
  behavior is removed. I added no suppression comment.
