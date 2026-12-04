Outcome: done

# Report: a proposal version holds its kind of change (D-118, first piece)

Worker W-422. Branch `hq/p2-s4-proposal-version-kind`, PR #61 (https://github.com/AlobarQuest/sds/pull/61),
not merged. Head `b4c7761` (my commit `358e994`, then a merge of `origin/main` at `777f1ae`).

## What I built

- **`ProposalVersion.kind`** (`src/sds/propose/proposal_version.py`): `str | None`, default `None`. It's
  always in `content()` and the encoding; `PARTS` gains `"kind"`, so `encoding_of` still requires exactly
  `PARTS`. With no kind, the encoding holds `"kind":null`. A present kind is checked with `check_text`
  (non-blank text that UTF-8 can encode), and a refusal names "a proposal version's kind".
  - **Where `kind` sits in `PARTS`:** last, after `follow_ups`. The first eight keep the order of the
    model's list in "What a proposal holds" (D-112), and the kind, which D-118 adds, comes after them.
  - The dataclass field order matches `PARTS`, as `test_it_holds_exactly_its_parts` requires.
- **A model's draft never holds a kind** (`src/sds/propose/draft.py`): kept out of `DRAFT_PARTS` **by its
  own exclusion**, `NEVER_FROM_A_MODEL = ("kind",)`, not as a part the caller gives. A draft holding a
  `kind` key, text or null, is refused as `PART_NOT_ITS_OWN`. `read_draft` doesn't pass `kind`, so every
  version it builds holds none.
- **`Proposed`** (`src/sds/orchestrator/entries.py`): `by_whom` adds `ActorKind.MODULE`. `__post_init__`,
  after the version's type check, refuses:
  - a version by a model, or by the Warden, that holds a kind: "a proposal version by a model, or by the
    Warden standing in for one, holds no kind of change";
  - a version by a module that holds none: "a proposal version by a module holds its work's kind of change".
  Neither message holds any text from the version. The docstring says who writes one and when it holds a kind.
- **The record** (`src/sds/record/bodies.py`): `_proposed` reads `kind=fields.text_or_none("kind")`, the
  file's existing pattern for a nullable text (as `Answered.reason` does). A missing key is refused ("it has
  no kind"), and so is a value that is neither null nor text ("its kind isn't what was added"). A blank kind
  is refused by `ProposalVersion`, which the record reports as "can't be read: ValueError", repeating
  nothing. `_proposed_body` is unchanged: it stores `content()`, which holds the kind.
- **Samples** (`src/sds/record/samples.py`): `VERSION_WITH_A_KIND = replace(VERSION_2,
  kind="kind-made-up")`, and `every_kind` gains a third `Proposed`, by `MODULE`, number 3, with that
  version. The record's round-trip, conformance, rule 11, 21, 23, 26, 28, 29, and migration tests read
  `every_kind`, so they all cover it.
- **Area statement** (`src/sds/propose/__init__.py`): a proposal version holds its kind of change for work
  that came in because something happened, written by a module, and none for a request; the draft reader
  refuses a draft that holds one.

### Expected encodings and fingerprints changed

One expected encoding changed: `tests/propose/test_fingerprint.py::test_the_encoding_is_the_one_stated`
(it gains `,"kind":null`). No test pins a fingerprint's hex value; the fingerprint tests compare
fingerprints computed at run time, so none needed a new value.

## Tests and checks run

- **Tests first:** I wrote the new tests before the code. Against the unchanged code, 19 of the new cases
  in `tests/propose` and `tests/orchestrator/propose/test_rule_11.py` failed, and
  `tests/orchestrator/propose/test_rule_22.py` failed to collect (`ProposalVersion` had no `kind`).
- **Collected tests:** 5,124 at `8b4f2f0` (my baseline `make check`), 5,159 after (+35).
- **`make check` locally**, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_422`, which I created on the
  local PostgreSQL 16: on `8b4f2f0`, `all checks: passed`; on `b4c7761` (after merging `origin/main`), lint,
  format, types passed (352 Python files); `tests: passed (5159 tests collected, 5159 passed)`; recorded
  failures: 0 failed; areas passed (353 files of code); words passed (361 files); secrets passed (428 files,
  795 versions of files, 91 commits); secret files passed; `all checks: passed`. The recorded-failures list
  is still empty.
- **CI:** run 47340143463 on PR #61 (`b4c7761`): `make check` passed, `all checks: passed`,
  `tests: passed (5159 tests collected, 5159 passed)`. The tests check took about 3 minutes 57 seconds
  (from `types` at 13:04:46 to `tests` at 13:08:44 UTC); the whole job took 4 minutes 35 seconds.
- **`code-standards risk`:** `normal`, so `vendor-review` wasn't required and wasn't run.
- **`/code-review`** (medium, `main...HEAD`): four findings, none changed the code:
  1. Adding `kind` changes every fingerprint and makes rows without `kind` unreadable. The handoff says
     nothing is in production and asks for this; a stored body without `kind` is refused on purpose, and a
     test states it.
  2. A missing `kind` is refused instead of read as none: the same decision, and the handoff asks for it.
  3. Nothing checks the kind's name against declared kinds: left out on purpose (Decide's job, later).
  4. No code in `src/` writes a `Proposed` by a module yet: left out on purpose (the reporting module's
     writer is the next piece).

## Files changed

- `src/sds/propose/proposal_version.py`, `src/sds/propose/draft.py`, `src/sds/propose/__init__.py`
- `src/sds/orchestrator/entries.py` (`Proposed` only)
- `src/sds/record/bodies.py`, `src/sds/record/samples.py`
- `tests/propose/test_fingerprint.py`, `tests/propose/test_proposal_version.py`,
  `tests/propose/test_rule_30.py`, `tests/propose/draft/test_rule_22.py`
- `tests/orchestrator/propose/test_rule_11.py`, `tests/orchestrator/propose/test_rule_22.py`
- `tests/record/test_proposed.py`
- This report.

Nothing in `tests/decide/` needed a change: its versions hold no kind and are written by a model.

## Proof, against the handoff's list

| What to prove | Test |
|---|---|
| A version with no kind and one with a kind each round-trip; their fingerprints differ | `tests/record/test_proposed.py::test_a_version_with_a_kind_and_one_with_none_each_come_back_as_kept` (in memory and on PostgreSQL), `::test_a_kind_changes_the_fingerprint`, and the `every_kind` round-trips |
| Versions that differ only in `kind` have different fingerprints | `tests/propose/test_fingerprint.py::test_each_part_changes_the_fingerprint[kind]`, `::test_a_version_with_a_kind_and_one_with_another_differ` |
| The encoding holds `"kind":null` | `test_the_encoding_is_the_one_stated`; `test_a_kind_is_encoded_as_its_name` |
| `encoding_of` refuses content missing `kind` | `test_content_without_exactly_its_parts_has_no_encoding` (new case) |
| A blank or non-text kind is refused | `tests/propose/test_rule_30.py::test_rule_30_a_kind_that_isnt_text_or_none_is_refused_by_its_name` |
| A model's draft holding `kind` is refused; every version `read_draft` builds holds none | `tests/propose/draft/test_rule_22.py::test_rule_22_a_draft_that_says_a_kind_of_change_is_refused`, `::test_rule_22_every_version_a_draft_makes_holds_no_kind` |
| `Proposed` by a model or the Warden with a kind: refused; with none: kept | `tests/orchestrator/propose/test_rule_22.py::test_rule_22_a_version_by_a_model_or_the_warden_that_holds_a_kind_is_refused`, `::test_rule_22_a_version_by_a_model_or_the_warden_with_no_kind_is_kept` |
| `Proposed` by a module with no kind: refused; with a kind: kept | `tests/orchestrator/propose/test_rule_11.py::test_rule_11_a_version_by_a_module_with_no_kind_is_refused_and_repeats_nothing`, `::test_rule_11_a_module_writes_a_version_that_holds_a_kind` |
| Each refusal's message holds no text from the version | the two refusal tests in the preceding rows look for the version's words in the message |
| The record refuses a body with no `kind`, or a non-text, non-null `kind` | `tests/record/test_proposed.py::test_a_row_whose_kind_cant_be_read_names_why_and_doesnt_repeat_it` |

## Self-review

- Small choices I made: `kind` last in `PARTS`; `kind` defaults to `None`, so a model's path and every
  existing caller hold none without change; kept out of drafts by its own exclusion (`NEVER_FROM_A_MODEL`);
  the module's `Proposed` sample uses number 3, by `MODULE`, at `WEST`; the made-up kind is
  `"kind-made-up"`.
- The `Proposed` guard runs after the version's type check, so a non-version still gets its own refusal.
- The guard keys on the actor's kind, so the Warden is held to a model's rule, as the docstring says.
- No import cycle: `proposal_version.py` imports nothing from the orchestrator. No migration: the record
  stores the body as JSON.

## Concerns

- `src/sds/propose/draft.py` already imported `sds.orchestrator` at `8b4f2f0` (`ActorKind`,
  `CaseForTheWarden`), so "`src/sds/propose/` must not import the orchestrator" doesn't hold for the whole
  area as written. No cycle appears, because `proposal_version.py`, which `entries` imports, imports
  nothing from the orchestrator. I added no import.
- A blank stored `kind` reads as "can't be read: ValueError", like any other value that `ProposalVersion`
  refuses on read; the record names the error's type only, so it repeats nothing. That's the existing
  behavior, unchanged.
- I left the local test database `sds_test_hq_w_422` in place, as earlier workers did with theirs.

## Rules followed

- **1** (no change without a decision): not affected; Decide is unchanged. The kind is in the fingerprint,
  so an approval covers it.
- **2** (SDS acts alone only where something covers it): not affected; Decide's match is left out.
- **5** (the flow runs one way): no flow change.
- **6** (every stage is accounted for): no stage change.
- **7** (only the client approves): unchanged; no directive or approval code touched.
- **8** (house rules): not affected.
- **11** (the record names who acted): a module is now a named writer of `Proposed`, and the record keeps
  the actor. Rule 11 tests prove a module's version is kept and named, and that one with no kind is refused.
- **13** (a model never holds a secret): not affected.
- **21** (work never waits silently; a retry is safe): a repeated `Proposed`, kind included, is the same
  entry; the record's existing idempotence tests now cover a module's version through `every_kind`.
- **22** (nothing a model returns decides): a model's draft can't say a kind (refused), every version a
  draft makes holds none, and `Proposed` refuses a version with a kind by a model or the Warden. Rule 22
  tests in `tests/propose/draft/` and `tests/orchestrator/propose/`.
- **23** (a secret never appears in the record): no refusal repeats the version's or a draft's text; the
  record's secret-screen tests read the new sample through `every_kind`.
- **24** (an exposed secret is dealt with at once): not affected.
- **25** (a module acts only on what its work names): not affected; no module acts here.
- **28** (SDS only adds to the record): unchanged; a new version is a new entry.
- **30** (everything from outside is checked): a present kind is checked with `check_text`; a stored body's
  `kind` is checked on read; a draft's `kind` is refused. Rule 30 test added.
- **31** (an approval is proven): the fingerprint covers the kind, so an approval is of the exact kind.
- **35** (the Warden's stop): not affected.
- Build qualities: one home for the parts (`PARTS`; `DRAFT_PARTS` derives from it); named refusals, never
  a pass; tests prove behavior and run; the docstrings and the area statement say what the code does.

## Standards followed

- **Code Brain 4** (never silently swallow an exception): no new `except`. Each refusal raises a named
  `ValueError` or `FieldError`; a draft's `kind` gives the named `PART_NOT_ITS_OWN` refusal.
- **Code Brain 5** (never log secrets or full bodies): no refusal repeats a version's or a draft's text,
  and tests look for the refused words in each message.
- **Code Brain 3** (structured JSON logs): not applicable; this piece adds no logging.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format pass, pyright passes,
  `make check` passes locally and in CI, and every new behavior has a test written before its code.
