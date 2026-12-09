Outcome: done

# Report: the client's version limit and Propose's check against it (piece 1)

Worker W-488. Branch `hq/version-limit-check`, PR #126 against `main`, not merged.

## What I built

- **The limit.** `src/sds/members_and_directives/version_limits.py` holds a frozen `VersionLimit`
  with `member: Member`, `dependency: str`, and `below: str`. `__post_init__` refuses, with
  `ValueError`, a member that isn't a `Member` ("a version limit is for a member"), a blank or
  non-text name ("a version limit's dependency needs a name", through the area's `require_a_name`),
  and a `below` that isn't a release version ("a version limit's version to stay below isn't a
  release version"). No refusal repeats a value. The module docstring says it imports
  `sds.verify.major_version`, which imports only `sds.checks`, so there's no cycle.
- **One parse.** `src/sds/verify/major_version.py` gains two public functions:
  - `is_a_release_version(text: object) -> bool`: SemVer's three numbers and nothing more.
  - `release_numbers(text, which)`: the three numbers of any full SemVer version as `_numeric`
    orders them, with its pre-release and build parts ignored. A text that isn't a full version
    raises `CouldntCheckError` naming `which`.

  Both come from one pattern: I named the existing three-number fragment `_THREE_NUMBERS`, and
  `_SEMVER` and `_RELEASE` both build on it. `_precedence` now takes its three numbers from
  `release_numbers`, so splitting the core of a version has one home.
- **The check.** `src/sds/propose/version_limit.py` holds one public function,
  `check_version_limits(dependency, member, limits) -> Found`, for its caller to run through
  `run_check`. A limit applies when its `dependency` equals `dependency.name` exactly. It's past
  when the new version's `release_numbers` tuple is `>=` the limit's. Each applying limit that's
  passed is one problem: "the new version is past the client's version limit". A limit for
  another member raises `ValueError`. The docstring says the caller reads the limits, so an
  unread store is the caller's couldn't check.
- **The `Found` count.** The check returns `Found(1, "dependency update", problems)` in every
  case, including when no limit applies. One dependency update is always examined, so the
  count is 1: no problem is passed and any problem is failed. A count of 0 would make
  `run_check` give couldn't check, which is wrong for "no limit applies".
- **Docstrings.** I added "Takes in" and "Gives out" sentences for the new parts to the
  `__init__.py` docstrings of `members_and_directives`, `verify`, and `propose`.

## Tests and checks

- Tests were written first and failed on the missing imports before any code existed.
  - `tests/members_and_directives/test_version_limits.py` covers each refusal; `6`, `6.0`,
    `6.0.0-rc.1`, `6.0.0+b1`, and others refused as a limit; `6.0.0` taken; no refusal repeating
    the name or the version; and frozen.
  - `tests/verify/test_major_version.py` covers `is_a_release_version`; the three numbers with a
    pre-release and a build part ignored; ordering major first, including 20-digit runs and
    5,000-digit runs (past `int`'s text limit); and couldn't check.
  - `tests/propose/test_version_limit.py` covers `5.9.9` under `6.0.0` passing; `6.0.0`,
    `6.0.0-rc.1`, `6.0.0-rc.1+b1`, `6.0.1`, and `7.0.0` failing; `7.0.0` failing and `6.0.9`
    passing under `6.1.0`; no limit; another dependency's limit; a name differing only in case;
    two applying limits with one passed; one problem per passed limit; a limit for another member
    raising; no result repeating a version or the name; and limits given as a one-shot iterator.
- **Mutations.** I ran each one against the three test files and restored the code after it:
  1. `>=` to `>`: caught by `test_a_version_at_or_past_the_limit_fails[6.0.0]`,
     `[6.0.0-rc.1]`, and `[6.0.0-rc.1+b1]`.
  2. The pre-release no longer ignored. I ran this two ways.
     - The check compares by SemVer precedence (`not is_later(new, below)`): caught by
       `test_a_version_at_or_past_the_limit_fails[6.0.0-rc.1]` and `[6.0.0-rc.1+b1]`.
     - `release_numbers` stops dropping the pre-release part: caught by the same two cases
       and by `test_the_three_numbers_ignore_a_pre_release_and_a_build_part`.
  3. The exact-name match made case-insensitive: caught by
     `test_a_name_that_differs_only_in_case_doesnt_apply`.

  Two more: `_numeric` replaced by `int` in `release_numbers` fails the 5,000-digit cases, and
  `frozen=True` removed fails `test_a_version_limit_cant_be_changed`.
- **`make check`.** With `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_488`, on
  `3d0e9f5` after merging `origin/main`, it gave `all checks: passed`. Lint, format, types,
  areas, words, secrets, secret files, and pins all passed, and the tests line was `tests: passed
  (9396 tests collected, 9396 passed)`.
- **CI.** Run 48415957458 on PR #126 (commit `3d0e9f5`) passed `make check` in 7m49s. Its log
  reads `tests: passed (9396 tests collected, 9396 passed)` and `all checks: passed`. The count at
  `5b9485e` was 9,251.
- **Risk.** `code-standards risk --repo .` gave `normal`, so no `vendor-review` was needed.
- **`/code-review`.** I ran it at medium on `origin/main...HEAD`. It gave four findings:
  - **Important, fixed.** The member check used `any(...)` over `limits`, so a one-shot iterable
    was used up there and the check passed. The check now reads the limits in one loop. It's
    typed `Iterable[VersionLimit]`, which makes that true without a suppression comment. The
    handoff gave `tuple[...]` only as an example. A test covers this case.
  - **Nit, not changed.** An exact name match misses a name that differs in case, spacing, or
    ecosystem normalization. Exact matching is HQ's choice 3, so I left it; see Concerns.
  - **Nit, not changed.** The check doesn't type-check `dependency` or the limits' type. A wrong
    type raises inside `run_check`, which gives couldn't check, never passed. The handoff names
    only the other-member mistake.
  - **Nit, not changed.** A pre-release of the limit's own version counts as past, while
    `is_later` orders it below. D-138 A settles this, and the docstring states it.

## Files changed

- `src/sds/members_and_directives/version_limits.py` (new)
- `src/sds/propose/version_limit.py` (new)
- `src/sds/verify/major_version.py`
- `src/sds/members_and_directives/__init__.py`, `src/sds/propose/__init__.py`, and
  `src/sds/verify/__init__.py`: the "Takes in" and "Gives out" sentences only
- `tests/members_and_directives/test_version_limits.py` (new)
- `tests/propose/test_version_limit.py` (new)
- `tests/verify/test_major_version.py`
- This report

## Self-review

- This piece has no conveyor join, store, reader, or `Unread` path. No file outside the
  handoff's list was touched, and no `word_exceptions.toml` or `recorded_failures.toml` entry was
  needed.
- No version text or dependency name appears in any problem, refusal, or reason. Tests check this
  with marked values.
- `VersionLimit` is `kw_only=True`, a choice the handoff didn't make. `Dependency` uses the same
  form. With two text fields, `dependency` and `below`, keywords keep piece 2 from swapping them.
  `Directive` is positional, so this is a choice HQ can reverse.

## Concerns

- **Scope in `major_version.py`.** The handoff gave me "one or two functions" there. I also named
  the shared `_THREE_NUMBERS` fragment, added `_RELEASE`, and changed `_precedence` to take its
  numbers from `release_numbers`. I did this for build quality 1: without it, the three-number
  pattern and the core split would each have had two homes. The existing `is_later` tests pass
  unchanged.
- **Exact name match.** A limit whose stored name differs from the reported name in case,
  surrounding spaces, or ecosystem normalization (PyPI treats `_`, `-`, and `.` alike) doesn't
  apply, and the update passes. That's HQ's choice 3 as written, and a test fixes it in place.
  Piece 2, or the place limits are stored, might want to normalize names or refuse
  surrounding spaces. `require_a_name` doesn't strip the name.
- **The `propose` docstring's last paragraph.** That paragraph ("It holds a proposal version, …")
  lists the area's parts and doesn't name the version limit check. I own only the "Takes in" and
  "Gives out" sentences, so I left it for HQ.

## Rules followed

- **5. The flow runs one way.** The check only reads and gives a result; it returns nothing to
  Decide.
- **6. Every stage is accounted for.** The check gives passed or failed for every dependency update
  (count 1), including when no limit applies, so piece 2 can write Propose's ending line from it.
- **21. Work never waits silently.** Not built here: piece 2 maps an unread store to couldn't
  check and the wait under rule 21's tries. This piece raises `CouldntCheckError` and never
  swallows it.
- **30. Everything from outside is checked before it's used.** A limit's version must be a release
  version when built. The new version is already a full SemVer version from `Dependency`, and
  `release_numbers` checks it again, giving couldn't check, never a wrong compare.
- **9, 10, 16, 27, 34 (Verify).** They don't apply: this piece adds a parse helper in Verify's
  area and changes no Verify check, acceptance, candidate, or step done by hand.
- **11. The record names who acted.** Doesn't apply: nothing is written to the record.
- **28. SDS only adds to the record.** Doesn't apply: nothing touches the record.
- **23. Secrets never appear.** No secret is handled; no value appears in any message.
- **35. The Warden's stop outranks everything.** Doesn't apply: no acting path is added.

## Build qualities

1. **One home.** There is one version pattern, `_THREE_NUMBERS`, shared by the full and release
   parses. There is one split of a version's core, in `release_numbers`, which `_precedence` uses.
   The problem text is one constant.
2. **Couldn't check is never fine.** An unparsable version raises `CouldntCheckError`, which
   `run_check` turns into couldn't check. A count of 1 means "no limit applies" is passed, never
   couldn't check, and never the other way round.
3. **One part, one job.** The value, the parse, and the check are three small modules.
4. **A stated contract.** The docstrings state the inputs, the outputs, and the caller's part
   (reading limits), and the tests check each.
5. **Tests prove behavior and run.** They ran in `make check`; the mutations in "Tests and checks"
   show they catch the named faults.
6. **Nothing dead.** The old core split in `_precedence` was replaced, not left beside the new one.
7. **Documents match the code.** The area docstrings describe the new parts.
8. **Checked by a machine.** No new standard is introduced.

## Standards followed

- **Code Brain 4 (BLOCK).** No exception is swallowed. `CouldntCheckError` propagates to
  `run_check`, and `ValueError` propagates to the caller.
- **Code Brain 5 (BLOCK).** No version text or dependency name appears in a problem, a refusal, or
  a reason. Tests check this with marked values.
- **Code Brain 3 (BLOCK).** Doesn't apply: no logging is added.
- **`linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff lint and format and pyright
  passed in `make check`. No suppression comment was added. Tests came before code, and
  mutations prove them.
- **Infra Brain.** Doesn't apply: no infrastructure is touched.
