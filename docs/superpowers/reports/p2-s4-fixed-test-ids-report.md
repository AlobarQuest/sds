Outcome: done

# Report: fixed test IDs in the Bitwarden store's tests

PR: https://github.com/AlobarQuest/sds/pull/60 (open, not merged). Branch `hq/p2-s4-fixed-test-ids`, head `8c82423`
(the change is `26e1d7b`, then a merge of `origin/main` at `8b4f2f0`).

## What I built

`tests/modules/bitwarden/test_store.py` now defines one fixed made-up UUID, written once:
`MADE_UP_ID = "4e7a1c9b-2f3d-4a5e-8b6c-0d1e2f3a4b5c"`. The module-level `parametrize` list uses it in three places:

- `organization_id` and `project_id` uppercase cases: `MADE_UP_ID.upper()`. This value is a canonical UUID with hex letters,
  so `.upper()` changes it, and the case still passes an uppercase UUID that's otherwise well formed.
- The `ids` case with the bad name `Database-Password`: `MADE_UP_ID`, a well-formed lowercase ID under a bad name.

Values that tests build while they run (the `lambda made: uuid.uuid4()` cases at lines 219 and 223, and `uuid.UUID(made.project_id)`)
stay as they were, so the `uuid` import stays. No assertion changed.

## Tests and checks

- **Before, at `d869a78`:** collecting `test_store.py` twice gave different IDs for the two uppercase cases, for example
  `[organization_id-11198E7E-EFE0-43D5-9C7A-3A1C07B4C0C9-organization's ID]` against
  `[organization_id-F4EE17AD-841D-473C-9AC2-7441FCCCCED5-organization's ID]`, and the same for `project_id`.
- **After:** `uv run pytest --collect-only -q tests/modules/bitwarden/test_store.py` run twice; `diff` of the two outputs is empty
  (with the `collected in <time>` line removed, since only the timing differs).
- A check that `str(uuid.UUID(MADE_UP_ID)) == MADE_UP_ID` and `MADE_UP_ID.upper() != MADE_UP_ID` printed `True True`.
- `test_store.py`: 44 passed, the same 44 as before.
- **`make check` locally on `26e1d7b`** (the change on `d869a78`), with `SDS_TEST_DATABASE` naming my own database
  `sds_test_hq_w_421`, which I created: `all checks: passed`; `tests: passed (5117 tests collected, 5117 passed)`, the same 5117
  collected at `d869a78` without the change; `recorded failures: 0 failed`; `words: passed`.
- **`make check` locally on `8c82423`** (after merging `origin/main`): `all checks: passed`, `tests: passed (5124 tests collected,
  5124 passed)`. The 7 extra tests come from main's sds #59; `test_store.py` still collects 44.
- **CI on PR #60** (run 47335265720, head `8c82423`): `make check` passed, `all checks: passed`, `tests: passed (5124 tests collected,
  5124 passed)`, `recorded failures: 0 failed`, `words: passed (361 files)`.
- `code-standards risk`: `normal`, so no vendor review was needed.
- `/code-review` (low) on `origin/main...HEAD`: no findings; it reviews no test-only changes at that level.

## Item 3: the grep

I grepped `tests/` for `uuid.uuid4()`, `secrets.token_*`, and `random`, and I also collected the whole of `tests/` twice at `d869a78`
and diffed. The whole-tree diff showed only `test_store.py`'s two IDs. The following collection-time values exist but don't enter a
test ID, because pytest names a `dict` parameter by argument name and index, so I left them:

- `tests/modules/bitwarden/test_temporary.py` lines 211, 265, 311, and 433: `uuid.uuid4()` inside `dict` parameters.
- `tests/modules/bitwarden/test_writer.py` lines 122 to 124 and 223: `uuid.uuid4()` inside `dict` parameters.

All other hits are built while a test runs (inside a test, a fixture, a `lambda`, or a subprocess's source text).

## Files changed

- `tests/modules/bitwarden/test_store.py`
- `docs/superpowers/reports/p2-s4-fixed-test-ids-report.md` (this report)

## Self-review

- The fixed value is the only home for the made-up ID in the file; the three cases derive from it.
- The value has no token shape; the secrets check passed over files and history.
- No pyright suppression, no change outside `tests/modules/`, no file of W-420's touched.

## Concerns

- The `dict` parameters in `test_temporary.py` and `test_writer.py` still differ between runs in value, though not in ID. They don't
  break rerunning by ID or pytest-xdist, so I left them as the handoff's item 3 limits fixes to values that enter a test ID.
- My local test database `sds_test_hq_w_421` stays; HQ can drop it.

## Rules followed

This change touches only test inputs and changes no behavior any rule guards. I changed no assertion and wrote no rule test.

- **5** (flow runs one way), **6** (every stage accounted for), **21** (no silent waiting), **9**, **10**, **16**, **27**, **34**,
  **36**, **11**, **28**, **37**, **12**, **18**, **19**, **26**, **14**, **15**, **33**, **35**: don't apply; no flow, record,
  instance, or module behavior changed.
- **25** (a module acts only on what its work names): the store's tests that prove it still run unchanged and pass.
- **30** (outside input checked): the refusal cases for a bad organization ID, project ID, and secret name still prove the store
  checks its inputs; each keeps what it proves.
- **23** (a secret never appears on a command line, log, or record): the fixed value is a made-up ID, not a secret, and no test
  reaches Bitwarden.

Build quality 5 (tests prove behavior, and they run) is the reason for the change: each case now has a stable ID that can be rerun.
Build quality 1: the made-up ID has one home in the file.

## Standards followed

- **Code Brain 3, 4, 5:** no logging added, no exception handling changed, nothing secret logged.
- **Infra Brain 591, 592, 593:** no Bitwarden access token anywhere; the fixed value is a plain UUID, and the secrets check passed over
  files and 90 commits.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and pyright passed; `make check` passed locally and
  in CI; the tests are deterministic in their IDs.
