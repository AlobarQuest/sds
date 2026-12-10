Outcome: done

# Report: the client's version limit, joined to the conveyor (p2-s4-version-limit-join, W-490)

Branch `hq/version-limit-join`, from `origin/main` at `2905051`. Before the push I merged
`origin/main` at `4835d31` (sds #127), with no conflicts. PR: AlobarQuest/sds#128 (not merged).

## What I built

- **The reader (choice 1).** `ReadsVersionLimits` is a `Protocol` in
  `src/sds/members_and_directives/version_limits.py`, beside `VersionLimit`:
  `limits(member: MemberName) -> tuple[Member, tuple[VersionLimit, ...]]`. It raises when the limits
  can't be read. `MemberName` imports cleanly from `sds.record.member_entries`; a fresh interpreter
  imports the module, and the `areas` check passes, so the `str` fallback wasn't needed. There's no
  store and no default reader.
- **The join (choice 2).** The conveyor's new optional field is **`version_limits`**, not
  `limits`: `Orchestrator.limits` already holds the `TimeLimits`. In `_propose_from_a_fact`, after
  `version_from_a_fact` builds the version and before `Proposed` is kept, a version whose
  `dependency` isn't `None` goes through `_past_a_version_limit`:
  - With no reader joined, the step is `REFUSED`: "checking the version limits needs the member's
    version limits". A kind with no dependency never reads the limits, so today's fact tests are
    unchanged.
  - The read, including unpacking the pair and `tuple(...)` of the limits, sits in one `try`. A
    raise is `REFUSED`: "the version limits couldn't be read: <type>". The reason holds only the
    type, never the text.
  - A returned member that isn't a `Member`, or whose `MemberName` isn't the work's member, is
    `REFUSED`: "the version limits read are for another member".
  - The check runs through `run_check`, as the repository's checks do. The three answers are compared
    with `is`:
    - Passed: `Proposed` is kept as before.
    - Failed: the work ends at Propose.
    - Couldn't check (a limit for another member, which raises `ValueError`, or something that
      isn't a limit): `REFUSED` with "the version limits couldn't be checked". The result's reason
      isn't repeated, because it can hold an error's text.
  - On every refusal, nothing is kept. A later step asks again, and Propose's time limit raises the
    work.
  - Past a limit, `_ends_at_propose` keeps no `Proposed`. It adds Propose's line through
    `_line` and `_keep`, so the secret screen applies: `Outcome.NOTHING_NEEDED`, the line text "the
    client's version limit stops it", and the fact `("why Propose ends the work", "the client's
    version limit stops it")`.
- **The kind fact (choice 3).** `WhyProposeEndsTheWork.THE_CLIENTS_VERSION_LIMIT` and
  `WHY_PROPOSE_ENDS_THE_WORK = KindFact("why Propose ends the work", Stage.PROPOSE, ...,
  frozenset({Outcome.NOTHING_NEEDED}))` are added to `KIND_FACTS`, `FactValue`, and `FactValues`.
  `WHY_THE_WORK_ENDS` isn't changed. The enum value is the one home of the words: the line text, the
  fact's value, and `MoveTo.because` all read it.
- **What follows (choice 4).** `next_move._forward` gets `_the_version_limit_stops_it(place,
  outcome)`, which holds only for Propose, "nothing was needed", and a line whose fact reads as the
  version limit. Its result is `MoveTo(LAST, place.round, accounts_for=AFTER_PROPOSE,
  because="the client's version limit stops it")`, where `AFTER_PROPOSE` is Decide through Watch and
  report. The conveyor's `_account_for` writes each "nothing was needed, because the client's
  version limit stops it" line. Then the last stage has its line, and the next step finishes the
  work. A Propose "nothing was needed" line without the fact, or with it said twice, keeps today's
  move. A failed Propose is still `UnstatedCaseError("Propose failed")`. The module docstring has a
  paragraph for this case.
- **Docstrings.** I updated the conveyor module and `Orchestrator`, `kind_of_work`, and
  `next_move`. I updated `version_limits.py`, which no longer says nothing reads a limit. I added
  the "Takes in" and "Gives out" sentences in both area `__init__.py` files.

## Tests and checks

The tests were written first, and each failed on import before the code existed.

- `tests/orchestrator/propose/fact/conftest.py`:
  - Added `LimitsReader`, `RaisingLimits`, `below`, `THE_MEMBER`, and the dependency constants.
  - Moved `with_dependency` here from `test_the_dependency.py`, so it has one home.
  - `FactFlow` joins a `LimitsReader()` with no limits by default.
- `test_rule_6.py` (new):
  - Propose's line, outcome, and fact.
  - Each later stage gets exactly one "nothing was needed" line that names the version limit. The
    work finishes, no step is an alert, there's no `Stopped`, and there's no `Proposed`.
  - No reason or line names the dependency or a version.
  - The whole run, from each point, ends the same.
- `test_rule_21.py` (extended):
  - Not joined with a dependency: refused, and nothing is kept.
  - Not joined with no dependency: proposes as before.
  - A raising reader is refused three times as the clock passes Propose's time limit.
    `past_limit` isn't `None`, the reader is asked each time, and a later working reader proposes.
- `test_rule_23.py` (extended): a reader that raises with a secret-shaped message is refused naming
  only `ConnectionError`, and no entry holds the message.
- `test_rule_30.py` (extended): each of these is refused by its fixed reason, and nothing is kept:
  another member, a returned value that isn't a `Member`, a limit for another member, an item that
  isn't a limit, and a reader result of the wrong shape (`TypeError`).
- `test_the_version_limit.py` (new):
  - Proposes as before with no limits, under the limit, with a limit for another dependency, or
    under each of two limits.
  - The reader is asked for the work's member.
  - A kind with no dependency never reads the limits.
- `test_why_propose_ends_the_work.py` (new): the kind fact's contract. It covers its name and value,
  that it's in `KIND_FACTS`, and that Propose with "nothing was needed" is allowed. It's refused at
  another outcome, at another stage, said twice, or with an unknown value.
- `tests/orchestrator/test_next_move.py`: the version-limit move. It also checks that "nothing was
  needed" with no fact, or with the fact said twice, moves to Decide as before, and that a failed
  Propose is still refused by name.
- `test_kind_fact_unread.py` runs over `KIND_FACTS` and passes with the new fact, so it needed no
  change.

I ran three mutations. Each was applied, its tests were run, and it was reverted with
`git checkout`:

1. **Decide dropped from the accounted stages** (`AFTER_PROPOSE` starting after Decide) was caught by
   `test_rule_6_every_later_stage_gets_one_line_and_the_work_finishes` and
   `test_propose_needing_nothing_for_the_version_limit_ends_the_work`.
2. **The check skipped.**
   - With the whole block removed, 11 tests failed, including both `test_rule_6` line tests, the
     rule 21, 23, and 30 refusals, and `test_the_limits_read_are_the_work_s_member_s`.
   - With only a failed check proposing (`FAILED` returning `False`),
     `test_rule_6_propose_says_nothing_was_needed_and_why` and
     `test_rule_6_every_later_stage_gets_one_line_and_the_work_finishes` failed.
3. **A reader that raises treated as no limits** (`except ConnectionError: return False`) was caught
   by `test_rule_21_limits_that_can_t_be_read_are_asked_again_and_raised_past_the_limit` and
   `test_rule_23_limits_that_raise_a_secret_s_shape_are_refused_naming_only_the_type`.

These are the `make check` results, local, on the merged tree, with `SDS_TEST_DATABASE` set to
`sds_test_hq_w_490`:

- lint, format, and types: each passed (717 Python files).
- tests: passed, with 9,467 tests collected and 9,467 passed.
- recorded failures: 0 failed.
- areas: passed (718 files of code).
- words: passed (726 files).
- secrets, secret files, and pins: each passed.
- all checks: passed.

CI: run 48433437864 on PR #128 succeeded. Its log says `all checks: passed` and `tests: passed
(9467 tests collected, 9467 passed`.

`code-standards risk` gave `normal`, so `vendor-review` wasn't needed. `/code-review` (medium,
`origin/main...HEAD`) gave three findings. None changed the code, for the following reasons:

1. "A model's Propose reply could carry the version-limit fact and end a request's work." A model
   can't write a stage line. A model's reply at Propose reaches the record only through `read_draft`
   (rule 22), and every `StageLine` is written by the instance from a stage contract's return.
   The contract allows the fact only at Propose, with "nothing was needed", as choice 3 says. See
   the concerns.
2. "Refusing a persistent couldn't-check case retries until the time limit." Choice 2 requires
   exactly this, with no tries count.
3. "`except Exception` around the read is broad." This matches the member-record read on the same
   path, as choice 2 requires. The reason names the type, and the inline comment says why it isn't
   swallowed.

## Files changed

The following files changed, all of them owned:

- `src/sds/members_and_directives/version_limits.py` and `src/sds/members_and_directives/__init__.py`.
- `src/sds/orchestrator/conveyor.py`, `kind_of_work.py`, `next_move.py`, and `__init__.py`.
- `tests/orchestrator/propose/fact/`: `conftest.py`, `test_rule_6.py` (new), `test_rule_21.py`,
  `test_rule_23.py`, `test_rule_30.py`, `test_the_dependency.py`, `test_the_version_limit.py` (new),
  and `test_why_propose_ends_the_work.py` (new).
- `tests/orchestrator/test_next_move.py`.

## Self-review

- The version limit's words have one home, the enum value.
- `_past_a_version_limit` returns `bool | Step`, which keeps `_propose_from_a_fact` to one added
  branch. Its `assert version.dependency is not None` narrows the type for the type checker. The
  caller has already checked it.
- No reason repeats a version, a dependency's name, a limit, or an error's text. Tests check this
  with distinctive made-up values and a secret-shaped message.
- No suppression comment was added. No dependency, no `word_exceptions.toml` entry, and no
  `recorded_failures.toml` entry were added.

## Concerns

- **Who may say the new fact.** Any Propose stage contract may return a "nothing was needed" line
  with `why Propose ends the work`, and the work then ends with every later stage accounted for. The
  only Propose stage, `ProposeStage`, never says it. A model can't, as explained under the review's
  first finding. The fact's contract doesn't tie it to work a fact started, which is the same trust
  the other kind facts rely on. If HQ wants it tied to the fact path, `next_move` could also require
  `place.door is Door.SOMETHING_HAPPENED`.
- **The field's name.** The field is `version_limits`, not the handoff's example `limits`, which
  would clash with the time limits.
- **Left for later, as the handoff says.** Limits joining `Known` is the follow-up to note. Storing
  limits, how the client is told, house rule 7's security patches, and the same-change join are out
  of scope.
- **Standards.** No concern arose outside the standards the handoff gives.

## Rules followed

- **1 (no change without a decision):** No change is made. Work past a limit proposes nothing and
  never reaches Make.
- **2 (SDS acts alone only where something covers the act):** SDS takes no act on such work. It
  writes only "nothing was needed" lines, and no alert is called for, by D-137.
- **5 (the flow runs one way):** The work moves forward from Propose to the last stage, and nothing
  returns to Decide.
- **6 (every stage is accounted for):** Propose and each of Decide, Make, Verify, Release, and Watch
  and report get exactly one line, tested in `test_rule_6.py`. Decide's "nothing was needed" is for
  work that changes nothing, which this work is.
- **7 (only the client approves and sets directives):** Nothing approves the work, and no directive
  or limit is changed. The client's limit is only read.
- **8 (house rules):** No house rule is read or changed. House rule 7's security patches past a
  limit are left out, as the handoff says.
- **9 (a change that breaks the app):** No change is made, so nothing rolls out or back.
- **10 (two acceptances):** No candidate reaches Verify, so nothing is accepted. The work finishes
  with no `AcceptedByCheck`.
- **11 (the record names who acted):** Every line is by the instance, through `_line`.
- **16 (SDS checks a step done by hand):** There's no step done by hand on this path.
- **18 (no instance holds the full hosting credential):** No credential is used.
- **21 (work never waits silently):** Limits that aren't joined, can't be read, are another
  member's, or can't be checked are refused with nothing kept, and every refusal is an alert. Each
  later step asks again. Propose's time limit then holds, which
  `test_rule_21_limits_that_can_t_be_read_are_asked_again_and_raised_past_the_limit` checks with
  `past_limit`. There's no tries count. The member-record read on this path has none either, and
  asking again every step until the time limit alerts is rule 21's "asked again". Running the end
  again from any point adds only repeats (`test_rule_6_the_whole_run_from_each_point_ends_the_same`).
- **23 (a secret never appears in the record):** A reader's error is named by type only, and the
  lines go through `_keep`, so the secret screen applies. This is tested with a secret-shaped
  message in `test_rule_23.py`.
- **24 (an exposed secret is dealt with at once):** No secret is handled.
- **27 (Release puts live what Verify checked):** Nothing reaches Release.
- **28 (SDS only adds to the record):** The record is only added to. A refused step adds nothing.
- **30 (everything from outside is checked before use):** The reader's answer is checked whole. A
  read that raises, a result of the wrong shape, another member, a limit for another member, or an
  item that isn't a limit is each refused, and the check's three answers come from `run_check`.
- **31 (an approval is proven):** No approval is given or recorded.
- **34 (Make can't change what Verify checks):** Make doesn't run.
- **35 (the Warden's stop outranks everything):** The step reads the Warden's stop before this path,
  as before. The existing fact-path rule 35 tests pass.
- **36 (a rolled-back change is held):** No change is rolled back.
- **37 (a model's work has a budget):** No model is called.

## Build qualities

1. **One home:** The words live in `WhyProposeEndsTheWork`. The accounted stages are
   `AFTER_PROPOSE`, built from `ORDER`. `with_dependency` lives in `conftest.py`.
2. **Couldn't check isn't fine:** A limits read that can't be made or checked is refused, never
   proposed. The check's answer comes from `run_check` and is compared with `is`.
3. **One part, one job:** The reader is a `Protocol`. The conveyor has one method that checks and
   one that ends the work. `next_move` has one predicate.
4. **Stated contract:** `ReadsVersionLimits` states the reader's contract, and the kind fact's
   contract is checked by `contract_problems`. The tests check both.
5. **Tests prove behavior and run:** Three mutations were caught. Locally and in CI, 9,467 tests
   were collected and passed.
6. **Nothing dead:** Nothing was added that isn't used. The moved test helper left no copy behind.
7. **Documents say what the code does:** All the docstrings listed in the preceding sections were
   updated.
8. **Checked by a machine:** `make check` runs every new test.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** The reader's error becomes a `REFUSED`
  step that names its type, with an inline comment that says why. A couldn't-check answer from
  `run_check` becomes a fixed `REFUSED` step, with an inline comment on why its reason isn't used.
- **Code Brain 5 (never log secrets):** No step reason or entry holds an error's text, a version,
  or the dependency's name. Tests check this.
- **Code Brain 3 (structured JSON logs):** This doesn't apply, because no logging was added.
- **The `linting-formatting`, `ci-gate`, and `testing-strategy` roads:** Ruff lint and format pass,
  and so do the types. `make check` is the gate, and the tests are behavior tests with mutations
  checked.
