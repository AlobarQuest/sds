Outcome: done

# Report: the npm toolchain module, its pure half (piece L5a; D-125, D-164 D)

Worker W-559. Branch `hq/p2-s4-npm-toolchain`, based on `origin/main` at `0ebeb8b` (sds #200).

## What I built

- A new module area, `src/sds/modules/toolchain/`. Its `__init__.py` states what the area takes in, what it gives out,
  and "Called by: not yet; Make for Update".
- `src/sds/modules/toolchain/npm.py`:
  - `SpecForm`: `EXACT`, `CARET`, `TILDE`. Each value is its prefix (`""`, `"^"`, `"~"`).
  - `Refusal`, an enum whose values are fixed words: `NAME_NOT_NPMS_FORM`, `NOT_FOUND`, `IN_MORE_THAN_ONE_SECTION`,
    `ONLY_A_PEER`, `HAS_WORKSPACES`, `NOT_A_KEPT_FORM`.
  - `spec_form(manifest, name) -> SpecForm | Refusal` raises `CouldntCheckError` (the checks foundation's type), with a
    fixed reason, in these cases:
    - the manifest isn't text;
    - it isn't JSON (this includes `NaN`/`Infinity`, and nesting deeper than the parse reads);
    - it writes a key twice in one object;
    - it isn't a JSON object;
    - any of `dependencies`, `devDependencies`, `optionalDependencies` or `peerDependencies` isn't an object of text
      values.

    Otherwise it gives a refusal for:
    - a name `a_dependency_name` refuses;
    - a top-level `workspaces`;
    - a dependency in more than one of the four sections;
    - a dependency in none of them;
    - a dependency only in `peerDependencies`;
    - a spec that isn't `is_a_full_version`, alone or after exactly one `^` or `~`.

    Anything else gives the form.
  - `install_command(dependency, form) -> tuple[str, ...]`:
    `("npm", "install", f"{name}@{new}", "--ignore-scripts", "--package-lock-only", "--no-audit", "--no-fund", <form flags>)`.
    The form flags are exactly the handoff's. The name is checked again by `a_dependency_name`. A form that isn't a
    `SpecForm` raises `ValueError`, which repeats neither the name nor the form.
- One line each in `src/sds/modules/__init__.py`'s Takes in and Gives out.
- One `[[exception]]` entry in `src/sds/checks/word_exceptions.toml`, for npm's flag `--package-lock-only` in the
  `LOCK_ONLY` constant in `npm.py`. Its reason names npm's flag. This is a **scope amendment** from HQ's answers:
  - Question 1 allowed two entries, one for `LOCK_ONLY` and one for a literal in the exact-command test.
  - Question 2 narrowed that to the `src/` entry only. A `tests/` entry broke
    `tests/checks/test_make_check.py::test_zero_tests_collected_is_couldnt_check`: that test deletes `tests/` and
    expects the words check to pass, and the entry then excused nothing.
  - The test now checks `LOCK_ONLY == f"--{LOCK_FILE.removesuffix('.json')}-only"`, with `LOCK_FILE` imported from
    `modules/github/reader.py`, the lock file name's one home. The expected command is built from `LOCK_ONLY`.
- The two questions, in short (their files were removed in fix round 1):
  - **Question 1.** The model's word list holds a word that npm's flag `--package-lock-only` contains, and the words
    check splits flags into parts. npm names the flag, it can't be reworded, and building the text at run time to get
    past the check would be evasion. HQ allowed two `[[exception]]` entries: the `src/` constant and a literal in the
    exact-command test, so that a typo in the constant fails a test.
  - **Question 2.** CI run 49046638962 failed `tests/checks/test_make_check.py::test_zero_tests_collected_is_couldnt_check`
    on the `tests/` entry (with `tests/` deleted it excused nothing). Options: (a) change that existing test; (b) keep
    only the `src/` entry and derive the flag's text from `reader.LOCK_FILE`. HQ chose (b): no existing assertion in
    `tests/checks/` changes, and `word_exceptions.toml` gets one entry.

### Small choices made (the model leaves these open)

- **Refusal type.** A refusal is a `Refusal` enum member, not text, so Make (L5b) can match it with `is`. Both
  `SpecForm` and `Refusal` are enums, as other answers in the repository are.
- **Parameter name.** The handoff's `package_json` parameter is called `manifest`, and the prose says "npm's manifest",
  so no listed word is needed. HQ agreed to this.
- **A peer entry counts as a section.** A dependency in `peerDependencies` and in any other section is refused as "in
  more than one section". This is the conservative reading of "more than one section".
- **A key written twice** in any object of the manifest is couldn't check (rule 30). Python's parse would keep the last
  one silently, and SDS can't tell which one npm would read.
- **A malformed section** among the four is couldn't check even when the dependency is found elsewhere. That includes
  a non-text spec for another dependency in a section.
- **Order of answers.** A malformed manifest is couldn't check before any refusal is given.
- **Exceptions raised outside `except`.** The couldn't-check exception is raised outside the `except` block, so it
  keeps no `__context__`. A `JSONDecodeError`'s `doc` field holds the manifest's text.

## Tests and checks

- The tests were written first. `tests/modules/toolchain/` failed at collection before the module existed. It now has
  132 tests in 3 files, all passing (`uv run --frozen pytest -q tests/modules/toolchain`):
  - `test_npm.py`:
    - each form in each of the three sections;
    - `^` and `~` with pre-release and build parts;
    - a scoped name;
    - `LOCK_ONLY` checked against npm's lock file name from `reader.LOCK_FILE`;
    - every refusal in the handoff, and more: `~~`, `^~`, `=`, `v`, surrounding spaces, `*`, empty, `npm:` alias,
      leading zero;
    - a name npm refuses, for both `spec_form` and `install_command`;
    - `install_command` exactly for each form, and for a scoped name;
    - a non-form refused;
    - the command accepted unchanged by the launch contract's `checked_command` (build quality 4).
  - `test_rule_30.py`: couldn't check for:
    - invalid JSON, including 100,000 nested `[`;
    - JSON that isn't an object;
    - a manifest that isn't text;
    - a section that's a list, text, null, or a number;
    - a non-text spec, in each of the four sections, and in another dependency;
    - a key written twice.
  - `test_rule_23.py`:
    - a URL spec holding a secret-shaped text built at run time never reaches the refusal's value, `str` or `repr`;
    - neither does the name, or any manifest text in each refusal;
    - no couldn't-check reason repeats manifest text, and none carries a cause or context;
    - a refused name isn't repeated by either function;
    - the command holds only the approved name@version and fixed flags.
- `uv run --frozen ruff check` / `ruff format` / `pyright`: clean.
  - An early `make check` found a Pyright error: `spec_form` indexed a section with the unchecked `object` name. It now
    uses the `str` that `a_dependency_name` returns.
  - The test's deliberate non-form value is typed `Any`, as `tests/change_manager/test_sign_in.py` does, rather than
    suppressed with a comment.
- `code-standards risk --repo .`: **normal**, so `vendor-review` wasn't needed.
- `/code-review` (medium, `origin/main...HEAD`): four nits, no bugs.
  - One said the question had no recorded answer. I fixed it by adding HQ's answer to the question-answered file.
  - The other three concern npm's behaviour outside this handoff's fixed command. They are under Concerns.
- **`make check` in CI on the PR** (run 49048000371, head `c659bc9`, `origin/main` at `0ebeb8b` merged): `all checks:
  passed`. The lines from CI's log:
  - `tests: passed (15363 tests collected, 15363 passed: ...)`
  - `recorded failures: 0 failed`
  - `areas: passed (1175 files of code)`
  - `words: passed (1184 files)`
  - `secrets: passed (1407 files, and 2916 versions of files and 234 commits)`
- **The earlier CI run** (49046638962, two word exceptions) collected 15,362 tests and passed 15,361.
  `test_zero_tests_collected_is_couldnt_check` failed on the `tests/` exception, which led to question 2. That test
  passes locally on `c659bc9`.
- **`make check` locally** (`SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_559`, a database I created
  and dropped afterwards): every check but `tests` passed:
  - lint, format and types;
  - `recorded failures: 0 failed`, areas, words, secrets, secret files, pins, and exception text.

  `tests` failed only on PostgreSQL role logins (`fe_sendauth: no password supplied`), as earlier workers found on this
  host. CI proves those tests.
- **After this report is committed**, the final head differs from `c659bc9` only by this report. I confirmed CI passes
  on it before finishing.

## Files changed

- `src/sds/modules/toolchain/__init__.py` (new)
- `src/sds/modules/toolchain/npm.py` (new)
- `src/sds/modules/__init__.py` (docstring only)
- `src/sds/checks/word_exceptions.toml` (one entry, by HQ's scope amendment)
- `tests/modules/toolchain/conftest.py`, `test_npm.py`, `test_rule_23.py`, `test_rule_30.py` (new)
- this report

No existing assertion changed, and no dependency was added. No recorded failure appeared.

## Self-review

- The module is pure: no I/O, no call, no network. I didn't run npm.
- Every fact has one home:
  - the name rule is `a_dependency_name`, by import;
  - the version parse is `is_a_full_version`, by import;
  - the flags are named constants;
  - the form's prefix is the enum's value, used both to strip the spec and for `--save-prefix` in `_FORM_FLAGS`.

  The flag's text is written once, and the test checks it against npm's lock file name from that name's one home.
- The answers are three: a form, a refusal, or couldn't check. A malformed manifest is never given as a refusal or a
  form.
- No new `# noqa`, `# type: ignore`, or text branch. Exceptions are matched only by type.

## Concerns

These are for HQ and L5b. None of them changes this handoff's fixed command. Two come from `/code-review`, and I checked
them against what npm does as far as I know it, without running npm.

1. **The section isn't pinned by a flag.** npm (v7 and later) keeps an existing dependency in the section it's already
   in. But a member's `.npmrc` setting `save-dev`, `save-optional`, or `save-prod` could move it, as `save-exact` and
   `save-prefix` could have changed the form. The form flags were made explicit for exactly that reason. The section
   could be pinned the same way by:
   - having `spec_form` also give the section;
   - adding `--save-prod`, `--save-dev`, or `--save-optional`.

   Verify reads only the lock file's version, so a moved section wouldn't fail Verify. HQ to decide; it's a change to
   the command the handoff fixed.
2. **`overrides` naming the dependency isn't refused.** For a direct dependency, npm requires an override to match its
   spec. An install to a new version then fails (`EOVERRIDE`), or the override keeps the old version. Make's handling of
   a failed install (L5b) would meet this, and Verify's exact-version check catches a stale pin. A refusal here would
   name the cause sooner. This is not in the handoff's list, so I didn't add it.
3. **Strict parse.** A key written twice anywhere, or a leading byte-order mark in the text, is couldn't check, though
   npm might read the file. I kept it strict (rule 30). Whoever hands the text over (L5b, from GitHub's contents read)
   decides about a BOM.
4. **Standards coverage.** The handoff's standards covered everything this change touches. It has no log line, so Code
   Brain 3 doesn't apply.

## Fix round 1

Worker W-562, branch `hq/p2-s4-npm-toolchain-fix-1`, PR #203 (replaces #201, which is closed with "Replaced by #203 (fix
round 1).").

- **What was removed, and why.** HQ's review of `9632c54` found two question files in the PR,
  `docs/superpowers/reports/p2-s4-npm-toolchain-question-answered.md` and
  `docs/superpowers/reports/p2-s4-npm-toolchain-question-2-answered.md`. The handoff's Setup says "Leave no question file
  in the PR", and the files weren't on its owned list. Both are deleted. The report's "What I built" now gives the
  substance of both questions and HQ's answers, and the files are gone from Files changed. No code, test,
  `word_exceptions.toml`, or `recorded_failures.toml` changed.
- **How the branch was moved to #201's head.** The handoff said to `git reset --hard 9632c54`. The permission check
  refused that command, so I merged `9632c54` into my branch, which started at `origin/main` `8d1d093`. The merge was clean and its
  tree is the same one you'd get by resetting and then merging `origin/main`. There was no rebase and no force-push.
- **This round's commits:**
  - `1331b15`: merges #201's head `9632c54` into the branch, on `origin/main` at `8d1d093`.
  - `5e46aef`: deletes the two question files.
  - `feecf57`: the report carries the questions' substance and drops their files from Files changed.
  - The final commit adds this section.
- **CI's `make check`:**
  - On `feecf57` (run 49050339814): `tests: passed (15431 tests collected, 15431 passed`, `recorded failures: 0 failed`,
    `areas: passed (1181 files of code)`, `words: passed (1190 files)`,
    `secrets: passed (1412 files, and 2926 versions of files and 239 commits)`, `all checks: passed`.
  - The count is 15,363 on `9632c54` plus 68 from `origin/main`.
  - The final head differs from `feecf57` only by this section, in a folder the words check leaves out. HQ's
    handoff asks for CI's result on that head; it's in PR #203's checks.
- **The PR body** is #201's, plus "Fix round 1" and HQ's "Follow-ups (HQ review, round 0)" section as written.
- **Local checks:** the words check passed on the edited report (1,190 files; reports are outside its scope). Nothing
  else changed, so I relied on CI for the rest.

## Rules followed

- **5 (the flow runs one way):** doesn't apply. No stage or record is touched; the module is pure.
- **6 (every stage is accounted for):** doesn't apply. No stage's record is written.
- **11 (the record names who acted):** doesn't apply. Nothing is recorded.
- **21 (work never waits silently):** doesn't apply. There's no stage and no wait. Both functions are pure, so a repeat
  is harmless.
- **23 (a secret never appears on a command line, in a log, or in the record):** held by `test_rule_23.py`.
  - The command is built only from the approved `Dependency`'s name and new version and from fixed flags, never from the
    manifest.
  - No refusal (value, `str`, `repr`) or couldn't-check reason repeats the spec, the name, or manifest text. That
    includes a URL spec holding a secret-shaped text built at run time.
  - The couldn't-check exception keeps no context that holds the text.
- **28 (SDS only adds to the record):** doesn't apply. No record is touched.
- **30 (everything from outside is checked before it's used):** held by `test_rule_30.py` and the refusal tests in
  `test_npm.py`. The manifest is parsed strictly, and each of the four sections is checked as an object of text values
  before it's read. The spec is read only through `is_a_full_version`.
- **34 (Make can't change what Verify checks):** doesn't apply as a model rule, since no model is called. The command
  holds only the approved name and version, and the lock-only install leaves Verify's checks untouched.
- **35 (the Warden's stop outranks everything):** doesn't apply. Nothing acts; the module is pure.
- **37 (a model's work has a budget):** doesn't apply. No model is called.
- **12 and 18:** don't apply, as the handoff says (no instance, no landlord).

## Build qualities

1. **One home for each fact:** the name rule and the version parse are imported, the flags are constants, and the form's
   prefix is the enum's value. The test proves the flag's text from `reader.LOCK_FILE`, without a second copy.
2. **"Couldn't check" isn't "fine":** a malformed manifest raises `CouldntCheckError`, never gives a form, and is never
   read as a refusal. Tests hold this for each shape.
3. **One part, one job:** `npm.py` has two public functions and is about 150 lines.
4. **A stated contract, checked:** the area's docstring states it. A test feeds `install_command`'s output to
   `checked_command`, the launch run's contract.
5. **Tests prove behaviour and run:** 132 tests, written before the code.
6. **Nothing dead:** nothing calls the module yet. The area's docstring says "Called by: not yet; Make for Update", as
   the handoff directs.
7. **Documents match the code:** the docstrings in the area, in `npm.py`, and in `modules/__init__.py` describe what
   the code does.
8. **Standards checked by machine:** the words, areas, and exception-text checks all ran in `make check`.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** no log line. No reason, refusal, or `repr` repeats the spec, the name,
  or manifest text, as `test_rule_23.py` shows.
- **Code Brain 4 (never swallow an exception):** each `except` turns the error into a named answer, with a "Not
  swallowed" comment:
  - `ValueError` from the name check becomes `Refusal.NAME_NOT_NPMS_FORM`;
  - a JSON `ValueError`/`RecursionError` becomes couldn't check;
  - a key written twice becomes couldn't check.
- **Code Brain 3 (structured logs):** doesn't apply; no log line is added.
- **Code Brain 8 (no internals in an answer):** every reason is fixed words, and no error's text is used.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:**
  - Ruff check and format are clean.
  - `make check` gates the change.
  - Unit tests are written first, including adversarial inputs.
