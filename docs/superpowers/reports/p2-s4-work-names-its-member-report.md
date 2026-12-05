Outcome: done

# Report: the work names its member, so a module call may act on it (rule 25)

Worker W-439. Branch `hq/p2-s4-work-names-its-member`, from `a23300a` (`origin/main` was still
`a23300a` at the final merge). This piece follows HQ's answer of 2026-12-05 (about 07:50 UTC) to my
question. The question is in `p2-s4-work-names-its-member-question-answered.md`; HQ's answer came
in the resumed session.

## What I built

- `sds.orchestrator.place.first_entry(work, entries)` is a public function, as HQ's answer to
  question 2 directs. It returns the work's first entry: the one `Requested` or `Happened` among
  `entries` whose `work` is the given work. It returns `None` in each of the following cases, and
  doesn't raise:
  - There's no such entry.
  - There's more than one.
  - Its member is empty or blank.

  Its docstring explains why it returns `None`. No existing function in `place.py` changed.
- `Given.named()` in `stage_contract.py` gives that entry's `member`. It still gives the names on
  Intake's and Propose's lines beside it. It reads only `.member` from the entry, never its text.
  Its docstring says both, and says when no member is named.
- No stage's calls changed. Verify's reads still name nothing to act on or delete.

## Tests and checks

The tests were written first. I ran them before the code existed: 12 of `test_rule_25.py`'s 16
failed. `test_first_entry.py` couldn't be imported.

The new files are under `tests/orchestrator/member/`:

- `conftest.py`: each door's first entry (`requested`, `happened`), a `door` fixture with one
  value per door, and a `started` flow whose record holds the first entry before anything else.
  It also has `intake_calls`, which makes a module call at Intake. A fact's work never reaches
  Propose in these tests, where the conveyor writes the version itself.
- `test_first_entry.py` (8 tests) covers the following cases:
  - It finds the work's first entry through each door.
  - It finds none for an empty record, or for another work's first entry. With both, it finds
    this work's own.
  - It finds none for two `Requested` entries, for a `Requested` with a `Happened`, or for two
    `Happened` entries.
  - It finds none for an empty or blank member. The test sets that member after the entry is
    built, because the entry's own check refuses it.
- `test_rule_25.py` (16 tests) covers the following cases:
  - `named()` gives the member through each door.
  - It gives the member beside Intake's and Propose's line names.
  - Another work's first entry adds nothing.
  - A second first entry leaves the work naming no member.
  - A member named only in a fact, a `Proposed` version, or a reply's data adds nothing.
  - Through the conveyor, `contract_problems` accepts `may_act_on=(member,)` and refuses another
    member.
  - The conveyor places a call on the member, and a reply that `acted_on` it is kept.
  - The conveyor refuses a call on another member, with an alert and nothing placed.
  - A reply that `acted_on` another member stops the work.

I ran two mutations, then restored `src/` from copies. `git status` showed only my intended
changes afterward.

1. `named()` drops the member (`member = ()`): 12 tests failed.
2. `first_entry` reads another work's entry (I removed the `entry.work == work` filter): 4 tests
   failed. They're the "another work" tests in both files, through each door.

`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_439 make check` on the final tree
printed the following lines:

- `tests: passed (6326 tests collected, 6326 passed: ...)`. That's 6,302 at `a23300a`, plus the
  24 new tests.
- `recorded failures: 0 failed`
- `areas: passed (437 files of code)`
- `words: passed (445 files)`
- `all checks: passed`

CI on PR #77 (run `47496354223`, on `3617bfe`) passed. Its log
printed the following lines:

- `tests: passed (6326 tests collected, 6326 passed`
- `recorded failures: 0 failed`
- `areas: passed (437 files of code)`
- `words: passed (445 files)`
- `all checks: passed`

Commits after `3617bfe` change only this report; the PR's head run covers them too.

The other checks:

- `code-standards risk --repo .` gave `normal`, so I didn't run `vendor-review`.
- `/code-review` (medium) gave three minor findings, covered under the self-review.

## Files changed

- `src/sds/orchestrator/place.py`: adds `first_entry` and imports `Happened` and `Requested`.
- `src/sds/orchestrator/stage_contract.py`: `Given.named()` and its docstring, and the import.
- `tests/orchestrator/member/conftest.py`, `test_first_entry.py`, and `test_rule_25.py`: new
  files.
- `docs/superpowers/reports/p2-s4-work-names-its-member-question-answered.md`: my question. HQ
  renamed it after answering and left it untracked, and I committed it so the tree is clean.
- This report.

The test lines `tests/orchestrator/verify/test_rule_25.py:23` and `:52` are unchanged, as HQ
directed. Both still pass: those works hold no first entry, so they name no member.

## Small choices

The model leaves the following choices open, so I made them:

- The function's name is `first_entry`, after the handoff's "the work's first entry".
- The new tests sit in their own directory, `tests/orchestrator/member/`, because
  `tests/orchestrator/test_rule_25.py` already exists.
- The conveyor tests make their module call at Intake, not Make. A fact's work then never reaches
  Propose, where the conveyor writes the version itself and would need a member's record.
- A padded member isn't trimmed. The self-review explains why.

## Self-review

- **A padded member** (from `/code-review`): `Requested` and `Happened` accept a member such as
  `" member-1 "`, because they only refuse a blank one. `named()` gives the name as the record
  holds it, and `may_act_on` matches names exactly, as the existing rule 25 tests require (`"App"`
  isn't `"app"`). I didn't trim the name: that would make the record and `named()` disagree.
  Trimming belongs in the entry's own check, outside this piece.
- **Rescanning the record** (from `/code-review`): `named()` runs `first_entry` over the whole
  record on each call. It's called once for each module call's contract check, so I didn't cache
  it.
- **Choice 3** (from `/code-review`): there are now three finders. That's concern 1.
- The test for "a member named anywhere else" uses `version()` from
  `tests/orchestrator/verify/conftest.py`, whose member is `member-1`. That's the same name the
  first entry would give, so the test shows that a `Proposed` version's member adds nothing on its
  own.
- I built the `Given` objects for choice 2 by hand: `where_it_stands` raises on another work's
  entry, so the conveyor can't hold such a record.

## Concerns

1. **Build quality 1: three finders for a work's first entry.** HQ asked me to report this.
   `sds.propose.from_a_fact.happened_of` reads only `entries[0]`, and only a `Happened`.
   `sds.propose.stage.request_of` takes the first `Requested` anywhere, and raises when there's
   none. `sds.orchestrator.conveyor` imports `happened_of`. On a work with no first entry, or more
   than one, they can disagree with `place.first_entry`. A later piece can make them use
   `first_entry`. I didn't touch `sds.propose` or `conveyor.py`.
2. **Two premises didn't hold** (now settled). The handoff pre-authorized changing
   `tests/orchestrator/verify/test_rule_25.py` lines 23 and 52 to name a member, but those works
   hold no first entry. Choice 3's helper didn't exist in `src/sds/orchestrator/`. HQ answered
   both questions: the lines stay unchanged, and the helper is a public `first_entry` in
   `place.py`.
3. `StageLine.names` are still read from every entry in `Given.entries`, without checking the
   entry's work. That's the behavior from before this piece, and I didn't change it. The new
   member read does check the work.

## Rules followed

- **Rule 25:** a module acts only on what its work names. `named()` gives the work's own member,
  so a call may name `(member,)` and no other member. The conveyor refuses a call on another
  member, and stops the work when a reply acted on one. The tests in `member/test_rule_25.py`
  cover both. This piece doesn't touch deletion: `may_delete` must still be inside `may_act_on`.
- **Rule 23:** a secret never appears in the record or a log. Only the member's name is read
  from the entry. Its text, client, fact, and kind never reach `named()`, and nothing is logged.
- **Rule 30:** what comes from outside is checked. A member named in a reply's data, a fact's
  value, or a model's `Proposed` text adds nothing to `named()`. Only the record's own first
  entry counts, and that entry was checked when it was added.
- **Rule 4:** one front door. The member comes only from the entry that started the work at
  Intake, through either door. `named()` doesn't read the member from any other entry.
- **Rule 11:** the record names who acted. Not changed: the replies and stops through the
  conveyor are named as before.
- **Rule 28:** SDS only adds to the record. `named()` and `first_entry` only read.
- **Rule 21:** work never waits silently, and a retry is safe. Both functions are pure, so the
  same entries give the same answer. A call that's refused raises an alert, as the conveyor test
  shows.
- **Rule 5:** the flow runs one way. Not changed. No stage after Propose adds names, and the
  member comes from Intake's first entry.
- **Rules 6 and 35:** every stage is accounted for, and the Warden's stop outranks everything.
  Not changed, and no stage's outcome changed.
- **Rules 1, 2, 7, 8, 31, 24 (Intake and Decide), 9, 10, 16, 27, 34, 36, 37, and 18:** these
  don't apply. This piece changes no approval, acceptance, check, Release, rollback, budget, or
  credential, and no stage's calls (choice 4).

## Build qualities

1. **One home for each fact:** the work's first entry has one public home, `place.first_entry`.
   Concern 1 names the two older finders in `sds.propose`.
2. **"Couldn't check" isn't reported as "fine":** a work with no first entry, more than one, or
   one with an empty member names no member. A module call on a member is then refused, never
   allowed.
3. **One part does one job:** `first_entry` finds the entry, and `named()` combines the names.
   Each is a few lines long.
4. **Parts talk through a stated contract, and something checks it:** `named()` bounds
   `may_act_on` in `contract_problems`, and the conveyor tests check that bound through each door.
5. **Tests prove behavior, and they run:** 24 new tests. Both mutations make tests fail.
6. **Nothing dead stays:** this piece adds no unused code.
7. **A document says what the code does:** the docstrings of `first_entry` and `named()` say what
   they give and when they give no member.
8. **A machine checks a standard that matters:** the tests and `make check` do. This piece adds
   no standard.

## Standards followed

- **Code Brain 4 (BLOCK), no silent swallow:** nothing is caught. Returning `None` for zero,
  several, or a blank member is a deliberate answer, not a swallowed error, and the docstring
  says why: the record's own checks refuse those cases.
- **Code Brain 5 (BLOCK), no secrets in logs:** nothing is logged, and only a member's name is
  read.
- **Code Brain 3 (BLOCK), structured logs:** doesn't apply, because this piece adds no logging.
- **`linting-formatting`, `ci-gate`, and `testing-strategy`:** `make check` passes Ruff lint,
  format, and types. The tests were written before the code, mutation-tested, and named in the
  rule-test shape (`tests/orchestrator/member/test_rule_25.py::test_rule_25_...`).
- I didn't change `pyproject.toml`, `uv.lock`, the `Makefile`, the workflow, the word exceptions,
  or the recorded failures, and I added no dependency.
