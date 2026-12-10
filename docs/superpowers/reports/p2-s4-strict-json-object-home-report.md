Outcome: done

# Report: one home for the strict JSON object read

Worker W-501. Handoff `p2-s4-strict-json-object-home`, branch `hq/p2-s4-strict-json-object-home`,
built on `6bfc798` and merged with `origin/main` at `6d82f4f`.

## What I built

- **The home.** `src/sds/checks/json_object.py` holds one function,
  `object_from(given: str | bytes) -> dict[str, object] | None`. It returns the body's one JSON
  object when every object at every depth names each key once and the body holds no `NaN`,
  `Infinity`, or `-Infinity`. Otherwise, it returns `None`. It catches only `ValueError` and
  `RecursionError`, with a comment saying why that isn't a swallow, and it checks
  `type(...) is dict`. The two guards, `_once_each` and `_refuse_constant`, are private to that
  file. Neither guard puts the body in its error text, and no caller reads that text. The file
  imports only `json` and `typing`.
- **Change Manager's own reader is deleted.** That's `src/sds/change_manager/json_object.py`.
  Nothing re-exports it.
- **The five sites call the home.**
  - `change_manager/caller.py` and `sign_in.py` import from `sds.checks.json_object`.
  - `identity_and_secrets/landlord_replies.py` no longer holds `object_from`, `_once_each`, or
    `_refuse_constant`. `is_the_refusal` uses the shared reader. `landlord.py` and
    `landlord_deploy.py` import `object_from` from the home.
  - `modules/running_commit/replies.py` no longer holds `_object_from` or its guards. It gives the
    same couldn't-check reason for `None`.
  - `propose/draft.py` no longer holds `_no_constant` or `_each_key_once`. For `None`, it raises
    `_RefusedError(Refusal.NOT_A_DRAFT)` as before. Its size checks are unchanged.
  - `modules/github/_call_json.py`'s `json_object` keeps its `type(text) is not str` check and
    reason. It raises `CouldntCheck(f"{what} isn't one JSON object with each key named once")`
    when the reader gives `None`. Its six callers are unchanged.
- **The checks area says it.** `src/sds/checks/__init__.py`'s `Gives out:` gains one sentence:
  "The one JSON object a body from outside SDS holds, or none (rule 30)."

### Changes HQ approved beyond the handoff

- **Choice 5 changed three tests (HQ's answer, option 1).** In
  `tests/modules/github/test_files_changed_call.py`, `test_locked_version_call.py`, and
  `test_same_change_call.py`, `test_each_kind_of_refusal_says_why_in_its_own_words` asserted that
  "not JSON" and "a list" give different reasons. In each one, I took `"a list"` out of `kinds` and
  added `assert reason("a list") == reason("not JSON")`, so the merge is pinned. HQ added these
  three files to my owned files on 2026-12-10, about 18:45 UTC.
- **This departs from choice 3 in `caller.py` (HQ's answer, option a).** Choice 2's
  `dict[str, object]` replaces Change Manager's old `dict[str, Any]`. Pyright doesn't narrow a
  subscript such as `given[REFUSAL]` through `type(...) is str`, so `Refusal[given[REFUSAL]]` no
  longer type-checked. In `_not_stored`, the refusal is now bound to a local, `refusal`. The change
  tests the same conditions in the same order, and every path that doesn't return falls through to
  the same next line, so no answer changes. Nothing else in `caller.py` changed besides its import
  line. I didn't use `Any` or `cast`.

### Small choices I made

- I rewrote `landlord_replies.py`'s module docstring so it no longer lists "the reading of a
  reply's JSON" among what the file holds (build quality 7). I left the rest of that sentence
  as it was.
- The guards' error text is fixed and holds no part of the body:
  "a JSON object names a key twice" and "a constant JSON doesn't have". No caller reads it.
- The home test parses each site with `ast` and looks for an `object_pairs_hook` or
  `parse_constant` keyword in any call. It covers the eight files choice 3 names, not only the
  five sites, because the landlord's guards could come back in any of its three files.

## Tests and checks

I wrote the tests first and ran them to see them fail (`ModuleNotFoundError` for
`sds.checks.json_object`) before writing the reader.

- `tests/checks/test_json_object.py` is moved from `tests/change_manager/`. It keeps every case
  and adds the following ones:
  - A `str` body reads the same as its `bytes`.
  - Any object that names a key twice gives `None`, including an object inside a list.
  - `Infinity`, `-Infinity`, and `[Infinity]` give `None`.
  - A top value that isn't an object gives `None`: a list, a list of objects, or a number.
  - A body that nests objects 100,000 deep gives `None`.
- `tests/checks/test_json_object_home.py` checks three things:
  - None of the eight files keeps either guard.
  - The home holds both guards.
  - Change Manager's own file is gone.
- In `tests/change_manager/test_light_settings_and_application.py`, only the entry's name changed,
  in the loaded list and in the import. Change Manager still loads light.
- `make check`, run locally on `6e91802` (after merging `origin/main` and committing this report),
  with `SDS_TEST_DATABASE` naming `sds_test_hq_w_501`: `all checks: passed`,
  `tests: passed (10317 tests collected, 10317 passed)`, and `recorded failures: 0 failed`.
  An earlier run failed one test, `test_a_copy_leaves_out_only_the_proofs`, only because I
  wrote this report while that run was going and the file wasn't yet committed. The run on the
  committed tree passed.
- Pyright, run as the check runs it (`--pythonpath .venv/bin/python`): 0 errors.

## Reviews

- **`code-standards risk`: `high-risk`.** It matched the secrets rule on `landlord.py`,
  `landlord_deploy.py`, and `landlord_replies.py`. Those are import-line changes, plus the removal
  of the landlord's copy of the reader.
- **`vendor-review`: approved.** I prepared it in `/tmp/w501-vendor-review.Q9km8V/review`.
  Claude approved with 0 findings, and Codex approved with 0 findings. agy is off by
  configuration. No finding was kept or dropped.
- **`/code-review` (medium): six findings, all `pre_existing` or `nit`. I changed nothing for
  them:**
  - `modules/alert_hub/replies.py` and `modules/github/replies.py` keep their own constant
    guard and don't refuse a repeated key (`pre_existing`). Both are choice 6's sites, which the
    handoff leaves out on purpose. See the next piece.
  - The home test checks a fixed list rather than every file (`nit`). The handoff asks for a test
    over the named files. A test over every file would fail on choice 6's sites today. It fits
    the next piece, once those sites move.
  - The `Gives out:` sentence could read as a fourth answer (`nit`). The handoff gives the
    sentence, and choice 4 says to change nothing else there.
  - GitHub's two reasons are merged into one (`nit`). That's choice 5, and HQ chose it.
  - The `str`-versus-`bytes` test has no case that fails only as `str` (`nit`). The handoff
    asks for the case as written, and a `str` that `bytes` can't hold is caught earlier, by the
    caller's own checks. Draft, for example, encodes the reply before it reads it.

## Files changed

- Added: `src/sds/checks/json_object.py` and `tests/checks/test_json_object_home.py`.
- Moved: `tests/change_manager/test_json_object.py` to `tests/checks/test_json_object.py`.
- Deleted: `src/sds/change_manager/json_object.py`.
- Changed:
  - `src/sds/checks/__init__.py`
  - `src/sds/change_manager/caller.py`
  - `src/sds/change_manager/sign_in.py`
  - `src/sds/identity_and_secrets/landlord.py`
  - `src/sds/identity_and_secrets/landlord_deploy.py`
  - `src/sds/identity_and_secrets/landlord_replies.py`
  - `src/sds/modules/running_commit/replies.py`
  - `src/sds/propose/draft.py`
  - `src/sds/modules/github/_call_json.py`
  - `tests/change_manager/test_light_settings_and_application.py`
  - `tests/modules/github/test_files_changed_call.py`
  - `tests/modules/github/test_locked_version_call.py`
  - `tests/modules/github/test_same_change_call.py`
- Reports: this report. HQ wrote `p2-s4-strict-json-object-home-question-answered.md`.

Nothing in `src/sds/orchestrator/` or `src/sds/release/` changed, and none of the files the
handoff fences off changed.

## Self-review

- **Each old reader gives the same answer as the shared one.** Every old copy caught
  `(ValueError, RecursionError)`, refused repeated keys and constants through the same two hooks,
  and kept only a `dict` top value. The landlord used `isinstance(parsed, dict)`, and the others
  used `type(...) is dict`. Those agree, because `object_pairs_hook` always builds a plain `dict`.
  A bad UTF-8 body raises `UnicodeDecodeError`, which is a `ValueError`, as before.
- **Draft refuses the same replies.** It passes a `str` it has already encoded, so its refusals
  are the same.
- **Change Manager stays light.** The light-load test passes. The home imports nothing from SDS,
  and `sds.checks.__init__` imports nothing.
- **No import cycle appeared.**

## Concerns

- **The next piece is choice 6's sites.** None of them changed, and moving each one changes
  behavior:
  - `instance/web/arriving.py` has the duplicate-key guard only.
  - `modules/alert_hub/replies.py` and `modules/github/replies.py` have the constant guard only.
  - `identity_and_secrets/login_tokens.py`, `modules/bitwarden/replies.py`,
    `modules/github/writer.py`, and `change_manager/reading.py` parse with no guard.

  Once they move, the home test can cover every file under `src/sds`, not a fixed list.
- **Shared runtime code now lives in the checks area.** Production code in Change Manager,
  identity and secrets, Propose, and the modules imports from `sds.checks`. HQ chose that home
  (choice 1). I'm noting it because the checks area was, until now, mostly about checks that run
  on the repository.
- **A test database.** The handoff names no test database for this repository. I used
  `sds_test_hq_w_501`, following earlier sds reports, and dropped it when I finished.

## Rules followed

- **30 (everything from outside SDS is checked before it's used):** This is the rule the reader
  serves. Every body from outside, whether a model's draft, a vendor's reply, or an app's reply,
  reads through one strict reader, and every site answers `None` with its own couldn't-check or
  refusal.
- **21 (work never waits silently; a retry is safe):** The reader is a pure function with no
  state, so a retry is safe. It adds no wait.
- **23 (a secret never appears in a log or the record):** No error text from the parse is kept,
  so no part of a body, and no secret in one, reaches a reason.
- **25 (a module acts only on what its piece of work names):** No module's calls changed; only
  how a reply is read.
- **2 (SDS acts alone only where something covers the act):** Doesn't apply. The change adds no
  act, and no decision path changed.
- **22 (nothing a model returns decides, merges, deploys, or verifies):** Draft still only reads
  the model's reply into a draft or a refusal.
- **26 (each part has only the access its job needs):** The home imports only the standard
  library.
- **14 (instances differ only in settings and secrets):** No instance-specific code.
- **33 (everything an instance runs is pinned):** No dependency is added, and `uv.lock` is
  unchanged.
- **The following rules don't apply:** 1, 5, 6, 7, 8, 9, 10, 11, 13, 15, 16, 18, 19, 24, 27, 28,
  31, 34, 35, 36, and 37. This is a refactor of a read helper. It touches no decision, record
  entry, approval, stage flow, release, rollback, budget, credential, instance creation, or stop
  switch, and it changes none of what those parts answer.

## Build qualities

1. **Every fact has one home:** The strict read now has one home, and a test keeps the copies
   from coming back in the named files. This piece is about this quality.
2. **"Couldn't check" is never reported as "fine":** `None` is never an object, and each site
   still answers it with its own couldn't-check or refusal.
3. **One part does one job:** The home is a 32-line file with one function.
4. **Parts talk through a stated contract:** The function's type and docstring state it, and
   `tests/checks/test_json_object.py` checks it.
5. **Tests prove behavior, and they run:** The new cases run in `make check`, and the CI run
   counts them.
6. **Nothing dead stays:** The four copies and Change Manager's file are deleted, along with the
   three `json` imports they left unused.
7. **A document says what the code does:** The `landlord_replies.py` docstring no longer claims
   to hold the read, and the checks area says what it gives out.
8. **A standard that matters is checked by a machine:** The home test checks the one-home rule
   for these files.

## Standards followed

- **Code Brain 5 (BLOCK), never log or echo secrets or full request bodies:** The reader keeps
  no part of the body. The guards' errors are fixed text, and every caller ignores them.
- **Code Brain 4 (BLOCK), never silently swallow an exception:** The reader catches
  `ValueError` and `RecursionError` only. It turns them into `None` by name, with a comment saying
  why, and each caller turns `None` into its own answer.
- **Code Brain 3 (BLOCK), structured JSON logs to stdout:** The change adds no log line.
- **Code Brain 8 (WARN), no internals in an answer:** No answer holds an error's text.
  GitHub's one reason names only what was read.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format pass,
  Pyright passes, and the tests came first and run in `make check`, locally and in CI.
- **This repository's exception text check:** It passes. No code reads an exception's text.

## Proof

From CI run `48623540171` on PR #141, at `6e91802` (the `make check` job, conclusion `success`).
These lines are quoted from the job log:

```
lint: passed (783 Python files)
format: passed (783 Python files)
types: passed (783 Python files)
tests: passed (10317 tests collected, 10317 passed: ...)
recorded failures: 0 failed
areas: passed (784 files of code)
words: passed (792 files)
secrets: passed (951 files, and 1828 versions of files and 175 commits)
secret files: passed (3 patterns of secret files)
pins: passed (53 locked dependencies and direct requirements)
exception text: passed (783 files of Python)
all checks: passed
```

The run collected 10,317 tests, up from 10,235 at `260dcac`. The increase includes later merges
and this piece's new cases. The commit that adds this section changes only this report.
