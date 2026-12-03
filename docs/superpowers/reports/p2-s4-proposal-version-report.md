Outcome: done

# Report: a proposal version, its fingerprint, and its entry in the record (D-112)

Worker W-398. Branch `hq/p2-s4-proposal-version`, PR AlobarQuest/sds#42 (not merged). Based on `0de9438`;
`origin/main` had nothing newer when I merged it before the final push.

## What I built

- **A proposal version** (`src/sds/propose/proposal_version.py`). `ProposalVersion` is a frozen value with
  exactly eight fields for the model's seven parts: `restatement`, `what_would_change`, `may_touch`, `client`
  and `member` (the one member, as `Requested` names it), `what_the_client_sees`, `breaks_asked_for`, and
  `follow_ups`. It holds no task and no fingerprint. Construction refuses a bad part by its name and never
  repeats the text it refused.
- **What it may touch** (`src/sds/propose/what_it_may_touch.py`). `ItemKind` declares the model's three
  examples, and no others: `a file path in the member`, `a named setting`, and `a database`.
  `WhatItMayTouch` holds a non-empty tuple of `(ItemKind, item)` pairs in the order the proposal gives it.
  `WhatItMayTouch.covers(kind, item)` is the one place that says whether an item is covered.
- **The fingerprint.** `fingerprint(version)` is `fingerprint_of(version.encoding())`, reusing
  `identity_and_secrets.values` unchanged, with no inline `hashlib`. The encoding, stated in the module's
  docstring, is JSON of one object:
  - its keys are in `PARTS` order, whatever order the content is given in;
  - each list is in the order the proposal gives it, so order is part of what's approved;
  - `separators=(",", ":")`, `ensure_ascii=False`, and `allow_nan=False`;
  - the text is encoded as UTF-8.

  `encoding_of(content)` refuses content without exactly its parts. It's used for the version's own
  encoding, and by the test that recomputes the fingerprint from the stored body.
- **The record keeps it.** `Proposed` in `src/sds/orchestrator/entries.py` is at Propose, holds `number`
  and `version`, and is by a model or the Warden. Its `name` is `str(number)`. Its body in `bodies.py` is
  `version.content()` exactly, without the number (that's the name) and without the fingerprint. Reading a
  body back goes through `Fields`, `kind_named`, and `ProposalVersion`, so a stored body is checked
  again. `samples.py` gains two versions: one with every part filled and all three kinds, by a model, and
  one with optional parts left empty, by the Warden.
- **Rule 11's kind count** went from 8 to 9 (only that number changed).
- **The area's statement** says Propose holds a proposal version and its fingerprint, and that the stage
  isn't built.

### HQ's choices, as built

- The restatement, what would change, and what the client sees: each is non-blank text.
- The client's name and the member's own name: each is non-blank text.
- A break asked for and a follow-up: zero or more non-blank texts, kept as text.
- What it may touch: a non-empty list. A file path is POSIX and relative to the member's root, with no
  empty segment, no `.` or `..` segment, and no leading `/`. A path ending in `/` names a folder, which
  covers itself and what's under it. A setting and a database are each named by non-blank text.
  An entry given twice is refused.
- `Proposed`'s name is the number as text; its `by_whom` is a model or the Warden. The same entry added
  again adds nothing. Different content, or a different writer, under the same work, stage, round, and
  number is a `ConflictError`.

### Small choices I made

- **Size cap.** I used one cap, `CONTENT_BYTES = 262_144`, on the whole encoding, refused as "a proposal
  version's content is over 262144 bytes". There's no per-text cap. No part is a key text: the entry's only
  key text is its name, the number. So the key text cap applies to none of the parts.
- **Member names not capped at 512.** I didn't hold the member's two names to Intake's `KEY_TEXT_BYTES`.
  Importing it from `sds.intake.keeping` would make a cycle, because `entries` imports `propose` and
  `intake.keeping` imports `entries`. Copying `512` would duplicate a fact. When the Propose stage is
  joined, the member comes from the work's `Requested` entry, which Intake already capped.
- **UTF-8 only.** A text that UTF-8 can't encode, such as half of a surrogate pair, is refused. That keeps
  the stated encoding true. `fingerprint_of`'s `surrogatepass` therefore never applies here.
- **No duplicates in text lists.** A break asked for and a follow-up given twice are refused, as a
  duplicate in what it may touch is.
- **Overlaps aren't duplicates.** A file and a folder of the same name, and a folder with a path under it,
  are different entries, and both are kept. A setting and a database with the same name are kept too.
- **Paths are matched exactly.** Backslashes, spaces, and other characters POSIX allows are taken in a
  path. `covers` compares exactly, and a folder covers only by its trailing `/`. So `src/` doesn't cover
  `srcx/a`, and `app/menu.py` doesn't cover `app/menu.pyc`.
- **A bad query is refused.** `covers` checks the item it's asked about with the same check as the list's,
  and raises on one the list would refuse (for example, `src/../x`). It never answers "not covered" for
  an item it couldn't check (build quality 2).
- **Strict number in the name.** A stored name that isn't the number written plainly (`01`, `1_0`, ` 1`)
  can't be read: the row reader's own name comparison refuses it.

### How `StageLine.names` would come from the list (item 3)

When the Propose stage is joined, it can derive `names` from `version.may_touch.items`, in order, one
text per entry:

- A file path in the member: the path as given, with a folder keeping its trailing `/`.
- A named setting: the setting's name.
- A database: the database's name.

A plain text in `names` can't hold two things:

- **The kind.** A setting and a database with the same name, or a file named like either, become one
  indistinguishable text.
- **A folder's coverage.** `a/` in `names` doesn't say that it covers `a/b`.

I didn't change `StageLine`, `Given`, or `ModuleCall`. I added no third list of names: the proposal's list
is the source, and `names` would be derived from it.

### Covered by the record's existing tests, without edits to `conformance.py` or `secret_samples.py`

I didn't need to change either file. `tests/record/test_rule_23.py` puts each secret shape after every
string each `every_kind` entry holds, at any depth. That walk now reaches every text part of both sample
versions, including each item in what it may touch. It also checks that the record refuses every one,
without repeating it, on both records. The only edit there adds `ItemKind`'s values to `FIXED`, the texts
a row holds that no entry gives. The conformance points cover `Proposed` through `every_kind`: each kind
comes back, a repeat adds nothing, and a secret anywhere is refused.

## Tests and checks run

| Run | Result |
|---|---|
| Baseline at `0de9438`, `pytest --collect-only` | 3,833 tests collected |
| `SDS_TEST_DATABASE=postgresql://postgres@127.0.0.1:5432/sds_test_hq_w_398 make check`, after merging `origin/main` | `all checks: passed`; 4,024 tests collected (4,023 passed, plus rule 2's listed test failing as recorded); `words: passed (276 files)`; `secrets: passed`; `secret files: passed` |
| `recorded failures` | Rule 2's listed test only (`test_rule_2_work_nothing_covers_waits_and_raises_an_alert`); none added, none newly passing |
| CI on PR #42, first run (`c2728ce`) | `all checks: passed`; see "CI" |
| `code-standards risk --repo .` | `normal` (no vendor review needed) |
| `/code-review` (medium) | Four findings; see "Self-review". It didn't run the tests (its `make check` passed its time limit), and its line numbers don't match the files |

New tests: `tests/propose/test_rule_30.py` (92), `test_what_it_may_touch.py` (36), `test_fingerprint.py`
(21), `test_proposal_version.py` (3), and `tests/record/test_proposed.py` (35, the record ones on memory and
PostgreSQL). The rest of the +191 comes from `every_kind` having two more entries, which other tests run
per entry.

### Mutations that each make a test fail

Each was applied, run, and reverted with `git checkout`:

1. **The member left out of the encoding** (`for name in PARTS if name != "member"` in `encoding_of`):
   3 failed, including `test_each_part_changes_the_fingerprint[member]` and
   `test_the_encoding_is_the_one_stated`.
2. **`..` accepted in a path** (only `.` refused in `check_path`): 4 failed, including
   `test_rule_30_a_bad_list_of_what_it_may_touch_is_refused_by_name[a dot dot segment]` and
   `test_a_query_the_list_would_refuse_is_refused_not_answered[src/../etc/passwd]`.
3. **The number dropped from the entry's name** (`Proposed.name` returns a constant): fails
   `test_its_name_is_its_number_as_text`,
   `test_a_new_version_is_a_new_entry_under_the_next_number`, and
   `test_its_fingerprint_is_recomputed_from_the_body_the_record_keeps`, among others.

### CI

- **First run**, on `c2728ce` (run 47155744738): `all checks: passed`. 4,024 tests collected and 4,023
  passed; the record tests ran on the job's PostgreSQL service. Rule 2's listed test was the only
  recorded failure.
- **Time.** The tests check took about 13 minutes 12 seconds: `types` finished at 16:52:55 and `tests` at
  17:06:07 UTC. That's under the 15-minute revisit line, but close to it. The whole `make check` step took
  13 minutes 27 seconds.
- **Second run.** The report push, with `every_kind`'s two `Proposed` entries moved before Propose's done
  line, starts a second run. Locally, `make check` passed on that tree with the report in it
  (`words: passed`, 4,024 collected).

## Files changed

- `src/sds/propose/__init__.py`: the area's statement.
- `src/sds/propose/proposal_version.py`: new.
- `src/sds/propose/what_it_may_touch.py`: new.
- `src/sds/orchestrator/entries.py`: the `Proposed` class and its import; no other class changed.
- `src/sds/record/bodies.py`: `Proposed`'s body and reader, and its line in `KINDS`.
- `src/sds/record/samples.py`: `VERSION`, `VERSION_2`, and two `Proposed` entries in `every_kind`,
  before Propose's done line (`Moved` stays first and `Stopped` last).
- `tests/orchestrator/test_rule_11.py`: the count, 8 to 9.
- `tests/record/test_rule_23.py`: `ItemKind`'s values added to `FIXED`.
- `tests/record/test_proposed.py`: new.
- `tests/propose/`: four new test files.

## Self-review

`/code-review` found four things:

1. **NUL in a text fails on PostgreSQL (rated important).** It's false. `record.entries.body` is `json`,
   not `jsonb` (see `table.py`'s comment), and the record already keeps a model's reply holding
   `\x00`. I ran a throwaway test that added a `Proposed` whose restatement holds a NUL to the PostgreSQL
   record and read it back equal. It passed. I deleted the test.
2. **`int(name)` takes `+1` or `1_0` (nit).** The row reader refuses those already, since `str(int(name))`
   doesn't equal the stored name. `test_a_row_whose_name_isnt_its_number_written_plainly_cant_be_read`
   covers it. A name too long for `int` raises a `ValueError` that the reader reports by type only. I left
   it as is.
3. **A possible import cycle (nit).** `make check` passed, and the import direction is in "Concerns".
4. **Backslashes in paths (nit).** That's the POSIX choice HQ made, and it's reported in "Small choices I
   made".

I checked the following myself:

- **No echo.** No refusal formats a part's value; every message names the part. Errors that could hold
  text (`UnicodeEncodeError`) are re-raised `from None`. The enum isn't built with `ItemKind(value)`,
  whose error repeats the value. `kind_named` raises its own message.
- **No dead code.** `covers` has no caller outside tests yet (build quality 6). Verify's comparison is the
  caller it's built for (handoff item 2). `kind_named` is used by `bodies.py`, and `encoding_of` by the
  version and its read-back test.

## Concerns

- **Import direction.** `sds.orchestrator.entries` imports `sds.propose.proposal_version`. So
  `sds.propose` can import only the standard library and modules that don't import `entries` (it uses
  `sds.identity_and_secrets.values`). Anything in Propose that later needs Intake or the record would
  make a cycle. The Propose stage (a later piece) might need its own module that imports both.
- **Intake's caps can't be shared.** `KEY_TEXT_BYTES` and `REQUEST_TEXT_BYTES` live in Intake, which
  imports `entries`, so Propose can't share them. `CONTENT_BYTES` is Propose's own cap with its own
  reason. If HQ wants caps to have one home across areas, they'd need to move to a lower module, which is
  outside this handoff's files.
- **The later Propose stage.** When it's built, the member must come from the work's `Requested` entry,
  never from what a model returns (handoff, "Left out").
- **The `names` gap.** `StageLine.names` can't hold the kind or a folder's coverage. Whoever joins the
  stage needs to decide whether `names` changes shape or Verify reads the proposal's list directly. See
  item 3.
- **A class name from plain words.** `ItemKind` is made of the plain words "kind" and "item", not a
  model phrase. I judged it within "plain words such as kind and item" rather than a stop point; HQ can
  rename it. `WhatItMayTouch` and `ProposalVersion` are model phrases.
- **An inline SHA-256 in a test.** `tests/propose/test_fingerprint.py` calls `hashlib.sha256` once, as an
  independent check that `fingerprint` is the SHA-256 of the encoding as UTF-8. The code has no inline
  SHA-256: `fingerprint` calls `fingerprint_of`.
- **Standards coverage.** The standards in the handoff covered this piece's concerns (error handling and
  secrets). It adds no logging.

## Rules followed

- **Rule 1** (no change without a decision): doesn't apply. This piece approves nothing. It builds the
  thing a decision is about.
- **Rule 2** (SDS acts alone only where something covers the act): doesn't apply. Nothing here acts. Its
  listed test is unchanged on `recorded_failures.toml`.
- **Rule 5** (the flow runs one way): doesn't apply. No stage or move is built.
- **Rule 6** (every stage is accounted for): doesn't apply. No stage line is written.
- **Rule 7** (only the client approves): doesn't apply. The version is approved later, at Decide.
- **Rule 8** (house rules): doesn't apply.
- **Rule 9** (a break that wasn't requested isn't accepted): a requested break is kept as text in
  `breaks_asked_for`, as part of what's fingerprinted. How Verify reads it is left out (D-110).
- **Rule 10** (two acceptances): doesn't apply.
- **Rule 11** (the record names who acted): `Proposed.by_whom` is a model or the Warden. Tests refuse a
  person at the client, an instance, and a module. The kind count is 9.
- **Rule 16** (SDS checks a step done by hand): doesn't apply.
- **Rule 21** (time limits, safe retries): adding the same `Proposed` again adds nothing, so a retry is
  safe (`test_the_same_entry_again_adds_nothing`). No stage, so no time limit.
- **Rule 23** (a secret never appears in the record): the record's screen refuses a secret's shape in
  every text part, list items included. `tests/record/test_rule_23.py` checks this over both sample
  versions, without repeating the secret. No refusal in Propose repeats a part's text.
- **Rule 24** (an exposed secret is dealt with at once): doesn't apply.
- **Rule 27** (Release puts live the exact candidate Verify checked): doesn't apply. The candidate's
  fingerprint is Make's and Verify's. This piece gives the proposal version's fingerprint that Decide's
  approval ties to.
- **Rule 28** (SDS only adds to the record): a new version is a new entry under the next number, and
  different content under a taken number is a conflict that changes nothing kept
  (`test_different_content_or_writer_under_the_same_number_is_a_conflict`).
- **Rule 30** (everything from outside is checked): `tests/propose/test_rule_30.py`, written before the
  code, refuses every bad part by its name. No refusal holds the marker text, and none chains an error
  that holds it. A stored body is checked again when it's read.
- **Rule 31** (an approval is tied to the fingerprint of the exact thing approved): `fingerprint` covers
  exactly the stored content. Each of the seven parts, and the order of a list, changes it. It's
  recomputed from the stored body. Rule 31's approval tests are left to Decide's piece.
- **Rule 34** (Make can't change what Verify checks): doesn't apply.
- **Rule 35** (the Warden's stop): doesn't apply.

### Build qualities

1. **One home for each fact.** `covers` is the one place that says whether an item is covered.
   `content()` is the one shape, used for both the body and the fingerprint. No third list of names
   exists. Intake's caps aren't copied.
2. **"Couldn't check" isn't "fine".** `covers` raises on an item it can't check.
3. **Small parts.** Each new module is under 110 lines, and does one job.
4. **A stated contract, checked.** The encoding is stated and pinned by a literal test. The body is read
   back strictly through `Fields`.
5. **Tests run.** They run in `make check` on memory and PostgreSQL.
6. **Nothing dead.** `covers` has no caller outside tests yet; Verify is the caller it's built for.
7. **The statement matches the code.** The area's statement says what's built and what isn't.
8. **Checked by machine.** Not applicable; this piece adds no standard.

## Standards followed

- **Code Brain 4 (BLOCK), no silent swallow:** the one `except` (`UnicodeEncodeError` in `check_text`)
  re-raises a named `ValueError`, with a comment saying why it drops the cause. Nothing is swallowed.
- **Code Brain 5 (BLOCK), never log secrets:** nothing logs. No refusal or message repeats a proposal's
  text. The tests check this for every part with a marker text.
- **Code Brain 3 (BLOCK), structured JSON logs:** not applicable; this piece adds no logging.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and the type check pass
  in `make check`, with no suppression comments added. Tests are behavior tests, collected and run in CI.
- **`secrets-handling`, `db-access`:** no secret or credential is used. Secret-shaped test values come
  from `secret_samples.py`, joined at run time. My test database was `sds_test_hq_w_398`, made for this
  run. No migration was needed: the body is JSON and `kind` has no CHECK.
