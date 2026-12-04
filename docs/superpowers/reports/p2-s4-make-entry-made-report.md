Outcome: done

# Build report: Make's entry for what it made (the candidate's commit and base, and the statement, D-121)

PR: https://github.com/AlobarQuest/sds/pull/68 (branch `hq/p2-s4-make-entry-made`, from `origin/main` at `6f96365`; not merged).

## What changed

- `src/sds/make/candidate.py` (new): `Candidate`, `CandidateRefusedError`.
  - `commit` and `base`: each `None` or 40 lowercase hex characters, checked with `COMMIT` imported from
    `src/sds/modules/github/repository.py` (not copied). Both or neither; a commit equal to its base is
    refused.
  - `statement`: a tuple of `(ItemKind, item)`. Each item is checked with `check_text` from
    `what_it_may_touch.py`. A duplicate is refused, and so is a `FILE_PATH` item (`names a file: the files are
    the commit's`). `check_path` isn't called, because the only kind it checks is refused first.
  - At least one of a commit and a statement; an empty candidate is refused.
  - `content()` is what the record keeps: `commit`, `base` (null when missing), and `statement` as
    `[[kind value, item], ...]` in Make's order.
  - `encoding()` and `fingerprint()`: derived each time, never stored. JSON of one object with keys
    `commit`, `base`, `statement` in that order; the statement sorted by kind and then item; no space between
    tokens; non-ASCII written as it is (`ensure_ascii=False`); hashed as UTF-8 with `fingerprint_of`. The
    module docstring states the encoding.
  - Every refusal is fixed text naming the part; none repeats a value given.
- `src/sds/orchestrator/entries.py`: `Made(Entry)`, with `by_whom = {ActorKind.MODULE}`, stage Make only, one
  field `candidate` that must be a `Candidate`, and its name the fixed constant `MADE = "candidate"`, declared
  once.
- `src/sds/record/bodies.py`: `_made_body` (the candidate's `content()`) and `_made` (reads `commit` and `base`
  with `text_or_none`, the statement with the existing `_may_touch_entry`, which calls `entry_of`). A
  `CandidateRefusedError` becomes a `FieldError`, so the record's existing `UnreadableEntryError` names why.
  `Made` is in `KINDS`. No migration: only `by_kind` is constrained, and the PostgreSQL round trip passes.
- `src/sds/record/samples.py`: one `Made` in `every_kind`, holding a statement-only candidate (a setting with
  the samples' usual quotes, emoji, backslash, and newline, and a database). See Departures for why it has no
  commit.
- `src/sds/make/__init__.py`: "Gives out" names the candidate (`candidate.Candidate`), its commit and the base
  it's built on, and its statement, and that the module writes it as a `Made`. "Takes in" still opens with
  "Not settled" and adds that what makes the candidate, its commit and its statement, isn't built. It doesn't
  name the base. See Concerns.
- `tests/orchestrator/test_rule_11.py`: the kind count 13 to 14 (pre-authorized).
- Tests (new): `tests/make/test_rule_11.py`, `test_rule_22.py`, `test_rule_27.py`, `test_rule_30.py`,
  `test_rule_34.py`; `tests/record/made/conftest.py`, `test_made.py`, `test_rule_21.py`, `test_rule_23.py`,
  `test_rule_28.py`, `test_rule_30.py`.

Nothing in `conveyor.py`, `place.py`, `next_move.py`, or any stage reads or writes `Made`.

## Rules followed

- **Rule 5** (the flow runs one way): `Made` is refused at any stage but Make
  (`tests/make/test_rule_34.py::test_rule_34_it_is_written_at_make_and_at_no_other_stage`). Nothing returns
  to Decide.
- **Rule 6** (every stage is accounted for): an empty candidate is refused, so making nothing stays Make's
  nothing-needed line (`tests/make/test_rule_30.py::test_rule_30_a_candidate_that_holds_nothing_is_refused`).
- **Rule 9**, **rule 10**, **rule 16**, **rule 36**: don't apply. This piece adds an entry; it accepts nothing,
  rolls nothing back, and checks no step done by hand.
- **Rule 11** (the record names who acted): `tests/make/test_rule_11.py`. A module is named; a model, the
  Warden, a person at the client, and the instance are each refused by name
  (`Made can't be by <kind>`).
- **Rule 13** (a model never holds a secret): doesn't apply; no model is called.
- **Rule 21** (a retry is safe): one fixed name per round, `MADE`. `tests/record/made/test_rule_21.py` asserts
  the record's existing handling: the same `Made` again adds nothing and keeps the first time; a different
  candidate in the same round, including the same items in another order, is a `ConflictError` and changes
  nothing; each round has its own. The shared `every_kind` sample also runs through
  `tests/record/test_rule_21.py`.
- **Rule 22** (nothing a model returns decides): `tests/make/test_rule_22.py`; a `Made` by a model can't be
  built.
- **Rule 23** (a secret never in the record): `tests/record/made/test_rule_23.py` puts each existing secret
  sample into each statement item; the record's screen refuses it with
  `Made at Make, round 1 holds a secret's shape: <shape>`, and nothing is added, in memory and on PostgreSQL.
  The shared sample also runs through `tests/record/test_rule_23.py`, which screens every text it holds. The
  candidate holds no setting's value.
- **Rule 25** (a module acts only on what its work names): the statement is what Verify will compare against
  the approved list with `WhatItMayTouch.covers`; its items are `(ItemKind, str)` exactly for that. No module
  acts here.
- **Rule 27** (Release puts live what Verify checked, by fingerprint): `tests/make/test_rule_27.py`. The exact
  encoding is asserted, and the fingerprint is compared with a SHA-256 the test computes. A change to the
  commit, the base, or any item changes it; the same items in another order give the same fingerprint; the
  candidate stores only `commit`, `base`, and `statement`.
- **Rule 28** (only adds): `tests/record/made/test_rule_28.py`. The database refuses an `UPDATE` or `DELETE`
  of a `Made` row; a different `Made` in a round is refused and changes nothing; a correction is a new round.
  The record's existing tests that offer only reading and adding also cover it.
- **Rule 29** (a release never loses a record): no schema change and no migration;
  `tests/record/test_rule_29.py` and `test_migrations.py` run with the new sample and pass.
- **Rule 30** (checked before use): `tests/make/test_rule_30.py` refuses, by name and repeating nothing, a bad
  SHA (upper case, short, trailing newline, not text), a commit or a base alone, a commit equal to its base,
  a duplicate item, a file item, an undeclared kind, a malformed item, an empty or blank item, text UTF-8
  can't encode, and nothing at all. `tests/record/made/test_rule_30.py` refuses the same shapes as stored
  bodies, plus a folder item, a missing key, an extra key, and a row under another name, each as
  `UnreadableEntryError`, never a guess.
- **Rule 34** (Make can't change what Verify checks): `tests/make/test_rule_34.py`. `Made` adds exactly one
  field, `candidate`, to `Entry`; the candidate has exactly `commit`, `base`, `statement`; a model can't
  write it; nothing else stands in for the candidate.
- **Rule 37** (a model's budget): doesn't apply; no model is called.
- **Rule 3**, **rule 17**, **rule 18**, **rule 35**: don't apply. This piece doesn't release SDS, hold a hosting
  credential, or act in a lane.

## Standards followed

- **Code Brain 4** (never swallow an exception): the two `except` clauses each re-raise as a named refusal
  (`CandidateRefusedError`, `FieldError`) with `from None`, because the original message can hold the
  refused text; each has an inline comment or docstring saying so. Nothing is swallowed.
- **Code Brain 5** (never log secrets): nothing is logged. No refusal repeats a value; tests assert it with a
  marker text.
- **Code Brain 3** (structured logs): no logging added.
- **error-logging road, rule 7** (errors carry context): `CandidateRefusedError` is a named type, and each
  message is fixed text naming the part (for example, `a candidate's statement, item 2, names a file`).
- Build quality 1: `COMMIT`, `ItemKind`, `check_text`, `entry_of` (through `_may_touch_entry`), and
  `fingerprint_of` are imported, not copied.

## Departures

- **The shared sample has no commit.** `tests/record/test_rule_23.py`'s `holding()` appends a secret to every
  text of every sample and rebuilds the dataclass outside the refusal it tests. A commit or base text would
  make that rebuild raise in the candidate's own SHA check, so that existing, not pre-authorized test would
  error. The sample is statement-only, and the commit and base round trip is in
  `tests/record/made/test_made.py`. A commit and base can't hold a secret's shape: they're 40 hex
  characters, checked when made.
- **The encoding isn't `encoding_of`.** `encoding_of` refuses any key set but `ProposalVersion`'s `PARTS`, so
  it doesn't fit, and it isn't owned. `Candidate.encoding()` calls `json.dumps` with the same settings.
- **Sort key.** "Sorted by kind name" is read as the kind's value (`"a database"`, `"a named setting"`). That's
  the text the encoding holds, and the name a stored kind is looked up by: `kind_named` in
  `what_it_may_touch.py` finds a kind by its value. Sorting by the enum member's name (`DATABASE`, `SETTING`)
  gives the same order for today's two non-file kinds, so the fingerprint is the same under either reading.
  A future kind could make them differ; HQ can confirm the reading.
- **Non-ASCII.** The handoff says UTF-8; characters are written as they are, as `ProposalVersion` does.

## Concerns

- **What Make takes in isn't stated.** The handoff asks that "Takes in" name the candidate, but Make takes in
  approved work and gives out the candidate. "Takes in" stays "Not settled". HQ decides the wording.
- **The sort key is a reading.** See Departures: by the kind's value, which matches the name's order today.
- **A reordered retry is a conflict.** See Follow-ups.
- **`COMMIT` is in the GitHub module's package**, so the orchestrator's entries now import it through
  `sds.make.candidate`. See Follow-ups.
- **The shared sample has no commit**, to keep an existing rule 23 test unchanged. See Departures.
- No standard was missing, and no repository instruction disagreed with a handoff rule.

## CI

- Before (`6f96365`, locally): `all checks: passed`, 5,422 tests collected, 5,422 passed.
- After (`0b6d954`, locally, with `SDS_TEST_DATABASE` naming my test database `sds_test_hq_w_429`):
  `all checks: passed`, 5,543 tests collected, 5,543 passed. Lint, format, and types passed on 396 Python
  files; areas passed (397 files of code); words passed (405 files). An earlier run failed one test,
  `tests/checks/test_make_check.py::test_a_copy_leaves_out_only_the_proofs`, because I wrote this report
  while the run was going; the rerun on the committed tree passed.
- CI on the PR (run 47396043560, `0b6d954`): `all checks: passed`, 5,543 tests collected, 5,543 passed. The
  commit after it changes only this report.

## Follow-ups

- **A reordered retry is a conflict.** The record keeps the statement in Make's order, and only the fingerprint
  sorts it, so a retry that finds the same items in another order gets `ConflictError` with an equal
  fingerprint (asserted in `tests/record/made/test_rule_21.py`). The module that writes statements must give
  its items in a stable order, or `Candidate` can keep them sorted. HQ's call.
- **`COMMIT`'s home.** `sds.orchestrator.entries` imports `sds.make.candidate`, which imports
  `sds.modules.github.repository` for `COMMIT`. There's no cycle today. If the GitHub module ever imports the
  orchestrator's entries, there will be; moving `COMMIT` to a shared values module would prevent it.
  `repository.py` isn't owned here.
- From the handoff, still open: the module that writes the statement, the module that makes the commit,
  Verify's comparison of the statement, and whether the record ever holds a setting's value (rule 27 against
  rule 23).

## Self-review

`/code-review` (medium) found no correctness bug and raised the two follow-ups as nits. The
`code-standards risk` verdict is `normal`. No suppression comment was added: `git diff origin/main... | grep -nE "type: ignore|pyright: ignore|noqa"`
finds nothing. No word exception was needed.
