Outcome: done

# Report: a proposal version names its dependency and versions (D-123, piece 4b-2a)

Worker W-435. Branch `hq/p2-s4-propose-dependency`, from `origin/main` at `eeba90c`. `origin/main` was
still at `eeba90c` at the final push, so merging it changed nothing.

## What I built

- **The tenth part.** `dependency` is last in `PARTS` (`src/sds/propose/proposal_version.py`). Its
  content is JSON null, or `{"name", "old", "new"}` in that order, each text. It's always in the
  content, so the fingerprint covers it. The module docstring says what it holds and who writes it.
  `ProposalVersion` gains `dependency: Dependency | None = None` and refuses any other type by the
  part's name.
- **The value type.** `Dependency(name, old, new)`, frozen, in a new file,
  `src/sds/propose/dependency.py`. `name` passes `check_text`. `old` and `new` must each pass
  `is_a_full_version`, a new public function in `src/sds/verify/major_version.py`. That module's
  own `_major` uses it too, so the version pattern still has one home. A refusal is `ValueError`
  with fixed words that name `name`, `old`, or `new`, and that never hold a value or chain to an
  error that does. An unchanged version is accepted.
- **No model writes it (rule 22).** `NEVER_FROM_A_MODEL` is `("kind", "dependency")`, so
  `DRAFT_PARTS` and the model's prompt (`ASK`) leave it out, and a draft that holds it is refused as
  `PART_NOT_ITS_OWN`.
- **The reporting module fills it.** `ProposalText` gains `dependency: DependencyValues | None = None`.
  `DependencyValues(name, old, new)` is a frozen declaration of which three of the fact's values
  hold the dependency. Each name passes `require_a_name`, and the three must be distinct. In
  `from_a_fact._filled`, after what it may touch is listed, `_dependency_of` builds the value from
  those three values. A missing value, or values that `Dependency` refuses, gives the new
  `NotBuilt.DEPENDENCY_REFUSED`: "the fact's values that the text names don't make a dependency".
  With no declaration, the version's dependency is none.
- **The record keeps it.** `bodies._proposed` reads the part through `_dependency`. A new
  `Fields.fields_or_none` reader takes a nested object strictly, or null. The three texts are read
  with `text`, and `end()` refuses a key more. A value the type refuses becomes a `FieldError`,
  `its dependency: <the type's fixed words>`, so the row isn't read and its error repeats nothing.
  The body is JSON, so no migration was needed. `samples.py` gains `VERSION_WITH_A_DEPENDENCY`, a
  constant only; `every_kind` is unchanged.
- **Docstrings.** The Propose and Verify area docstrings, and those of `draft.py`,
  `proposal_texts.py`, and `from_a_fact.py`, now say what the part holds and who writes it.

Small choices I made:

- The value type is named `Dependency`, in its own file, so that the record and the reporting
  module can import it without going through `proposal_version`.
- The declaration type is named `DependencyValues`. Its field is `ProposalText.dependency`.
- There's one new `NotBuilt` reason for both a missing value and a refused value, since the
  handoff asks for "a new `NotBuilt` reason".
- `is_a_full_version` takes `object` and returns false for anything that isn't exactly `str`.
- `_major` now reads the major number as `text.partition(".")[0]`, after `is_a_full_version` has
  matched the whole text. The named group is gone from the pattern.
- A major number with more digits than `int` reads, such as `"1" * 5000 + ".0.0"`, is SemVer's full
  form, so `Dependency` accepts it. Verify still answers couldn't check on it, as before.
- `Reported` refuses a blank value before Propose runs, so the reporting module's tests show a
  refused dependency through refused versions and a missing value. The blank-name case is tested on
  the value type itself.

## Tests and checks

Order: the fingerprint, value-type, draft, reporting-module, proposal-text, and record tests were
written before any of the code they guard, and I didn't run them before writing it. They couldn't
have passed then, since the names they import didn't exist. The `is_a_full_version` test and the
`fields_or_none` tests were written after their code. The mutations, which follow this list, are the
evidence that the tests fail without the code.

- **Fingerprint** (`tests/propose/test_fingerprint.py`): the encoding ends in
  `"dependency":{"name":…,"old":…,"new":…}}` and `PARTS[-1]` is `dependency`; changing the name, the
  old version, or the new version, or swapping the versions, changes the fingerprint; a dependency
  and none differ. The `CHANGED` dict has the tenth part, so the existing "each part changes the
  fingerprint" test covers it too.
- **Value type, rule 30** (`tests/propose/test_rule_30.py`): a name that isn't text, is blank, or
  isn't UTF-8 is refused by its name. For each of `old` and `new`: empty, a leading `v`, two ranges
  (`>=`, `^`), a leading zero, non-ASCII digits (`٧`), a trailing newline, no patch number, bytes,
  and none are each refused with the exact fixed message. No message holds `dep-zq31`,
  `7.31.4-zq`, `8.0.0-zq`, `zq`, `7.31.4`, or `dep-`, and none chains to another error. A version
  refuses a dependency that isn't its value type.
- **Draft, rule 22** (`tests/propose/draft/test_rule_22.py`): a draft holding `dependency`, as null
  or as an object, is refused; `dependency` isn't in `DRAFT_PARTS` or `ASK`; every drafted version
  holds none.
- **Reporting module** (`tests/orchestrator/propose/fact/test_the_dependency.py`): with the
  declaration, the stored version holds the three values, read by the names given; without it, it
  holds none. A missing value, a refused old version, and a refused new version each stop the work
  with `DEPENDENCY_REFUSED`, and the reason holds none of the values. In
  `tests/propose/test_proposal_texts.py`, a declaration that names one value twice is refused (three
  cases), as is a blank or non-text name, and a `ProposalText.dependency` that isn't a declaration.
- **Record** (`tests/record/test_proposed.py`): a `Proposed` with a dependency round-trips, in
  memory and on PostgreSQL; none round-trips; the raw PostgreSQL body hashes to the same
  fingerprint. Thirteen malformed bodies aren't read: the part missing, text, a list, a number, an
  empty object, a key less, a key more, another key, a non-text name, a blank name, a refused old
  version, a refused new version, and a null new version. Each error names `dependency` and holds no
  value or stray key name. `tests/record/test_fields.py` covers `fields_or_none`.
- **Verify** (`tests/verify/test_major_version.py`): `is_a_full_version` on eight texts.

Mutations, each run on `tests/propose`, `tests/orchestrator/propose`, and
`tests/record/test_proposed.py`, with `src/` restored by `git checkout src` after each one:

1. With `dependency` removed from `NEVER_FROM_A_MODEL`, 69 tests failed, including
   `test_rule_22_a_draft_that_names_a_dependency_is_refused` (both cases) and
   `test_rule_22_every_version_a_draft_makes_holds_no_dependency`.
2. With `dependency` removed from `content()`, collection stopped at `tests/record/conftest.py`
   (`ValueError: a proposal version's content doesn't have exactly its parts`), because the samples
   build versions at import. Run again on `tests/propose/test_rule_30.py` and `tests/propose/draft`,
   which don't import the samples, named tests failed, among them
   `test_rule_30_a_good_version_is_taken_as_given` and
   `test_rule_22_every_version_a_draft_makes_holds_no_dependency`: no version can be built.
3. With `dependency=_dependency(fields)` removed from the record's reader, every `Proposed` read
   failed. These include `test_a_version_with_a_dependency_comes_back_as_kept` (both records),
   `test_a_dependency_s_body_on_postgresql_gives_the_same_fingerprint`, and the reporting module's
   three building tests.

`make check`, locally, with `SDS_TEST_DATABASE` naming my own database `sds_test_hq_w_435`:

```
lint: passed (419 Python files)
format: passed (419 Python files)
types: passed (419 Python files)
tests: passed (6016 tests collected, 6016 passed: …)
recorded failures: 0 failed
areas: passed (420 files of code)
words: passed (428 files)
secrets: passed (510 files, and 955 versions of files and 103 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

That was on `a75639b`. After HQ's answer, `make check` gave the same lines on `fee855b`, the pushed
commit (`secrets` then counted 511 files, 958 versions, and 105 commits). `origin/main` was still at
`eeba90c` when I fetched before the push, so the merge changed nothing. The collected count went
from 5,914 at `eeba90c` to 6,016.

CI on PR #73 (https://github.com/AlobarQuest/sds/pull/73), run 47454767941, `make check` job, on
`fee855b`, passed in 5m55s. Its log:

```
tests: passed (6016 tests collected, 6016 passed: …)
recorded failures: 0 failed
areas: passed (420 files of code)
words: passed (428 files)
all checks: passed
```

`code-standards risk --repo .`: `normal`, so no vendor review was run.

## Files changed

Source: `src/sds/propose/__init__.py`, `src/sds/propose/dependency.py` (new),
`src/sds/propose/draft.py`, `src/sds/propose/from_a_fact.py`, `src/sds/propose/proposal_texts.py`,
`src/sds/propose/proposal_version.py`, `src/sds/record/bodies.py`, `src/sds/record/fields.py` (one
reader added), `src/sds/record/samples.py` (one constant added), `src/sds/verify/__init__.py`,
`src/sds/verify/major_version.py`.

Tests: `tests/orchestrator/propose/fact/test_the_dependency.py` (new); new tests in
`tests/propose/draft/test_rule_22.py`, `tests/propose/test_proposal_texts.py`,
`tests/propose/test_proposal_version.py`, `tests/propose/test_rule_30.py`,
`tests/record/test_fields.py`, `tests/record/test_proposed.py`, and
`tests/verify/test_major_version.py`; the pre-authorized tenth part in
`tests/propose/test_fingerprint.py` (the pinned encoding, the `endswith` assertion, and `CHANGED`),
and new tests there; one new `CASES` entry in `tests/orchestrator/propose/fact/test_rule_30.py`
and the docstring of `tests/propose/draft/test_rule_22.py` (see the scope amendment).

## Self-review

`/code-review` (medium) on `origin/main...HEAD` gave four findings:

- **Rows stored before this change hash differently and don't read** (two findings, marked
  important). With the tenth part, an older body has no `dependency` key, so its row isn't read and
  its encoding differs. This follows HQ's choice 5, which makes a missing part a field error, and
  the handoff's "no migration". `kind` was added the same way. I changed nothing; see concerns.
- **Propose imports Verify** (nit). This is HQ's choice 2. The areas check passed, and Verify's
  `major_version.py` imports nothing from Propose, so the import is acyclic.
- **`_major` matches, then parses by `partition`** (nit). It's correct for every text the pattern
  matches, and it keeps the pattern in one home, as choice 2 asks. Unchanged.

I also read the diff for messages: none of the new refusals, reasons, or field errors formats a
value. Every one is fixed text, or the type's fixed text behind a part name.

## Scope amendment

I asked HQ about two changes to existing test files that the handoff doesn't list
(`p2-s4-propose-dependency-question-answered.md`). HQ's answer, 2026-12-05 ~00:40 UTC: "Yes to
both, as a scope amendment. 1: keep the one CASES entry for NotBuilt.DEPENDENCY_REFUSED in
tests/orchestrator/propose/fact/test_rule_30.py and its DependencyValues import; change no assertion
there. 2: keep the docstring change in tests/propose/draft/test_rule_22.py (build quality 7: the
docstring says what the tests check)."

1. **`tests/orchestrator/propose/fact/test_rule_30.py`:** one `CASES` entry,
   `NotBuilt.DEPENDENCY_REFUSED: the_texts(dependency=DependencyValues(name="library", old="version",
   new="release"))`, which names a value the kind of fact doesn't have, and the `DependencyValues`
   import. That test runs over `list(NotBuilt)`, so without the entry it fails with `KeyError`. No
   assertion changed.
2. **`tests/propose/draft/test_rule_22.py`:** the module docstring says a model never says the kind
   of change or the dependency it moves, so a draft that holds either is refused.

## Concerns

1. **Rows kept before this change.** As in the self-review, a `Proposed` row written before this
   change isn't read, and its fingerprint would differ. That's harmless only while no instance holds
   such rows. I followed HQ's choice. If an instance does hold them, it needs a decision, not a
   change in this piece.
2. **Standards not covered.** The handoff's standards covered everything this piece touches. No
   logging was added.

## Follow-up for 4b-2b

The three value names now have two declarations: the kind of fact's `values`, read by its rule by
name, and the `ProposalText`'s `DependencyValues`. One home is possible. The kind of fact for a
dependency update could declare which of its values are the dependency's name, old version, and new
version, and the reporting module would read that declaration instead of the proposal text's. Then
a `ProposalText` for that kind of fact couldn't name other values, and a kind of fact with no such
declaration would give none. This piece's check, that a declared name is one of the fact's values,
happens only when the version is built, where it gives `DEPENDENCY_REFUSED`. With one home on the
kind of fact, it could be checked when declared instead.

## Rules followed

- **1, 2, 7, 8 (Decide):** no change to who approves or what acts alone. The new part joins the
  content that an approval's fingerprint covers, so an approval covers the dependency too.
- **31:** the fingerprint covers `dependency`, proven by the fingerprint tests. An approval is tied
  to the exact name and versions.
- **5:** no flow change.
- **6:** no stage is skipped. A refused dependency stops the work with a reason by name, as the
  other `NotBuilt` reasons do.
- **21:** building a version is a pure function of the record, so a retry is safe. No wait added.
- **25:** the reporting module acts only on the work's own fact. It reads the three values its text
  names, and nothing else.
- **30:** the name and versions come from a reported fact, so `Dependency` checks them before use.
  The record reads them through the same checks. Tested in `tests/propose/test_rule_30.py`.
- **9, 10, 16:** not touched. Verify's use of the data is 4b-2b's.
- **27:** the part is in the fingerprinted content, so Release's match by fingerprint covers it.
- **34:** Make can't change it: it's in the approved version, which Make doesn't write.
- **11:** the version is still by the module that reported the fact. Unchanged.
- **28:** the record only adds. The new reader refuses a row it can't read whole, and edits nothing.
- **13:** no secret is involved.
- **22:** `dependency` is in `NEVER_FROM_A_MODEL`, so no draft holds it and a draft that does is
  refused. Tested in `tests/propose/draft/test_rule_22.py`.
- **23:** no message, reason, or field error repeats a name or version text. Tested with distinctive
  made-up values.
- **24, 35:** not touched.

## Build qualities

1. **One home.** The SemVer pattern stays in `verify/major_version.py`; Propose imports
   `is_a_full_version` and copies nothing. The parts list stays `PARTS`. The duplicate home for the
   three value names is the 4b-2b follow-up.
2. **Couldn't check isn't fine.** Verify's answers are unchanged; an unreadable version is still
   couldn't check there, and refused here.
3. **One part, one job.** `Dependency` checks the value, `DependencyValues` checks the declaration,
   `_dependency_of` builds it, and `_dependency` reads the row.
4. **Stated contracts, checked.** The content's parts, the declaration's three distinct names, and
   the record's three-key object are each enforced and tested.
5. **Tests prove behavior and run.** Mutations 1 to 3 show they fail when the code is removed.
6. **Nothing dead.** The pattern's unused named group was removed.
7. **Documents say what the code does.** Area and module docstrings are updated.
8. **Checked by a machine.** Everything here is enforced in code and covered by `make check`.

## Standards followed

- **Code Brain 4 (BLOCK), no silent swallow:** `_dependency_of` catches `KeyError` and `ValueError`
  and answers `NotBuilt.DEPENDENCY_REFUSED`, with an inline "Not swallowed" reason, following
  `from_a_fact.py`'s pattern. The record reader turns the type's `ValueError` into a `FieldError`
  that the row reports.
- **Code Brain 5 (BLOCK), no secrets in logs:** no message holds a value (choice 6, rule 23).
- **Code Brain 3 (BLOCK) and 7 (WARN):** not applicable; no logging added.
- **Code Brain 6 (WARN):** no `print()`.
- **The estate's code standards:** followed by `make check` (Ruff lint and format, Pyright types) and
  `/code-review`. No suppression comments were added.
