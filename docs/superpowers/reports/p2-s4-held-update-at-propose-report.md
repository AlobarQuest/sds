Outcome: done

# Report: a held update ends at Propose (D-156 change 1, D-159; the hold, piece H3c)

Worker W-545. Branch `hq/p2-s4-held-update-at-propose`, based on `0e3245c` (#184), with `origin/main`
merged at `7534b35` (#185) and then at `54018af` (#187). PR: AlobarQuest/sds#188.

## What I built

1. **Same precedence.** `src/sds/verify/major_version.py` has a new public function,
   `same_precedence(a, b) -> bool`, next to `is_later`. It compares `_precedence(a) == _precedence(b)`,
   which is the module's one parse, so build parts are ignored and the release numbers and
   pre-release parts must be equal. A text that isn't a full version, or isn't text at all, raises
   `CouldntCheckError` from `release_numbers`, naming the "first" or "second" version. Nothing else
   parses a version.
2. **The pure match.** `holds(updates, dependency) -> bool` in `src/sds/orchestrator/held_updates.py`.
   The name must match exactly. The new version is compared with `same_precedence` only for a held
   update with the same name, so a held version of that name that can't be read raises
   `CouldntCheckError`. It is never "not held". An unreadable version held for another dependency
   isn't read, because that hold can't cover this update whatever its version is.
3. **The reason.** `WhyProposeEndsTheWork.THE_UPDATE_IS_HELD = "the update is held"`. The conveyor's
   `_ends_at_propose(place, why, now)` takes the reason. `next_move`'s
   `_the_version_limit_stops_it` is renamed `_why_propose_ends_it`: it returns any
   `WhyProposeEndsTheWork` on Propose's "nothing was needed" line, or None. `_forward` uses
   `why.value` as the move's `because`. Both endings now share one path: Decide, Make, Verify, and
   Release each get "nothing was needed, because <reason>", Watch and report gives its own line, and
   there is no alert.
4. **The check at Propose.** A new `Orchestrator.held_updates: ReadsHeldUpdates | None` field, shaped
   like `version_limits`. `_propose_from_a_fact` calls `_why_propose_ends_it(happened, dependency)`
   only when the version carries a dependency. That runs the version limit first and then the hold
   (`_the_update_is_held`). The first that stops the work names the one reason, and a refused step
   from either is returned as it is. `_past_a_version_limit` now takes the `Dependency` instead of
   the `ProposalVersion`, which drops its `assert`; its behavior and reasons are unchanged.
   `_the_update_is_held` refuses, with a fixed reason and no entry, in four cases:
   - No reader is joined: "checking the holds needs the member's held updates".
   - The reader raises anything (`HoldUnreadError`, `CouldntCheckError`, a read error), or the record
     read raises: "the held updates couldn't be read: <type>".
   - The reply holds something that isn't a `HeldUpdate`, or a held update whose work's first entry,
     in this record, doesn't name the member (another member's work, or work the record doesn't
     hold): "the held updates read aren't all the member's". Each distinct work is read once.
   - `holds` raises `CouldntCheckError`: "the held updates couldn't be checked".

   A work with no dependency never reads the holds.
5. **Documents.** `held_updates.py`'s docstring drops "Nothing calls it yet" and describes `holds`
   and its caller. `conveyor.py`'s Propose part gets one new paragraph after the version-limit
   paragraph. I didn't touch the part that #185 rewrapped, and the merge was clean. Two docstrings
   outside item 5 changed, both to keep build quality 7. They're listed under concerns.

## Tests and checks

### Rule tests first, and how they failed against the base

The rule tests are in `tests/orchestrator/propose/fact/held/`, a sub-directory beside the version
limit's tests, because `fact/` already has `test_rule_6.py`, `test_rule_21.py`, and the others.
Against the bare base the tests can't import `WhyProposeEndsTheWork.THE_UPDATE_IS_HELD`, and
`Orchestrator(held_updates=...)` is an unknown keyword. Both are import or setup errors, not
behavior. To see behavior (#182 follow-up 1), I added only inert scaffolding to the base source and
ran the new tests:

- the enum member;
- an unused `held_updates: object = None` field.

Result: 25 failed, 13 passed, 2 errors.

- Every rule test whose claim is that the work ends or is refused failed, each on an assertion:
  - rule 36: held, held with build metadata, closed, cancelled, and one standing among lifted;
  - rule 6: both tests;
  - rule 11;
  - rule 21: all eight couldn't-check cases, the re-ask past the limit, and the whole run from each
    point;
  - rule 23;
  - rule 30: both tests, after I added a check that the step ended or refused, so neither can pass
    vacuously;
  - `test_the_hold`: held under the limit, and reads the member's;
  - `test_next_move`'s new test;
  - `test_at_propose`, in memory.

  The failures were `assert False is True`, `RAN != REFUSED`, `FINISHED is not REFUSED`, and an
  empty unpack of the missing Propose line in rule 6.
- The 13 that passed on the base are the negative cases, which say a hold doesn't end the work:
  - rule 36: a later version, a pre-release, a minor, three other dependency names, another member,
    and a lifted hold;
  - a work with no dependency never reads the holds (two);
  - past the limit, the limit's reason;
  - after a lift, the work goes past Propose (in memory);
  - one existing `test_next_move` test that the `-k` filter picked up.

  The base never ends any work for a hold, so these pass there by nature. They guard against
  over-matching once the check exists.
- The 2 errors are the PostgreSQL params of `test_at_propose`, which can't run on this host (see
  below).

### New tests: 80

- `tests/orchestrator/propose/fact/held/` (7 files, a conftest, and 34 tests):
  - `test_rule_36.py`: (name, 41.27.53) held ends work for 41.27.53 and 41.27.53+build2. It doesn't
    end work for 41.27.54, 41.27.53-rc.1, 41.28.0, three near-miss names, or another member's hold.
    A lifted hold ends nothing. A hold on work that was closed or cancelled still ends it. One
    standing hold among lifted ones ends it.
  - `test_rule_6.py`: Propose's line and its fact. Each of `AFTER_PROPOSE` gets "nothing was
    needed, because the update is held". Watch and report gives its own line, with no alert and no
    stop.
  - `test_rule_21.py`: the eight couldn't-check cases, each a refusal with no entry, giving the same
    answer on a second run. The re-ask past the time limit raises the alert. No dependency means
    the holds are never read, whether a reader is joined or not. The whole run from every prefix
    ends the same.
  - `test_rule_23.py`: a reader that raises with a secret's shape in its message names only
    `ConnectionError`.
  - `test_rule_30.py`: no line or reason, held or refused, holds the name, a version, or part of
    one.
  - `test_rule_11.py`: Propose's line for a held update is by the instance.
  - `test_the_hold.py`: past the limit and held gives the limit's reason and reads no hold. Held and
    under the limit gives the hold's reason. The holds read are the work's member's.
- `tests/orchestrator/held_updates/test_holds.py` (18 tests): the pure match, including D-159's
  examples, exact names, a held version with build metadata, unreadable held versions (including
  `None`) raising, and another dependency's unreadable version not being read.
- `tests/orchestrator/held_updates/test_at_propose.py` (2 tests × in memory and on PostgreSQL):
  end to end through the conveyor on one record. The held update finishes with every stage lined
  and no proposal version. After the Warden's `Lifted`, the same new work keeps its proposal
  version.
- `tests/verify/test_same_precedence.py` (25 tests): equal pairs in both orders, unequal pairs in
  both orders (pre-release identifiers, numeric against alphanumeric, case), and eight unparseable
  inputs on each side.
- `tests/orchestrator/test_next_move.py`: one new test. A held line moves to Watch and report,
  accounting for Decide through Release, `because="the update is held"`.

### Existing tests changed

- `tests/orchestrator/propose/fact/test_why_propose_ends_the_work.py::test_the_facts_name_and_value_are_the_models_words`:
  the list of the enum's values now has the second member.
- `tests/orchestrator/propose/fact/conftest.py` (the fixture, not a test): `FactFlow`'s record is now
  `InMemoryWorkList`, imported from `held_updates/conftest.py`, and it joins
  `held_updates=HeldUpdatesOnTheRecord(self.record)`. It takes an optional `record`, so the end to
  end can run on PostgreSQL. Without this, every existing dependency test that passes the limit
  would be refused for having no reader.

The `next_move` rename needed no existing test change, because nothing tested the private name.
No test is skipped and none is on `recorded_failures.toml`.

### Counts

- Base `0e3245c`: 12696 collected. Branch before the merge: 12776 (+80).
- `origin/main` `7534b35`: 12717 collected. Branch after the merge: 12797 (+80), as `make check`
  reported.

### Checks run

- `ruff check` and `ruff format --check` on `src` and `tests`: pass.
- `uv run --project ~/Developer/code-standards code-standards risk --repo .`: **normal**, so no
  vendor review was needed.
- `/code-review` (medium) gave four findings.
  - **Fixed:** the record was re-read once per held update; it's now one read per distinct work.
  - **Fixed:** the scratch directory `.tmp-w545/` was deleted before the commit.
  - **By design:** a held version of the same name that can't be read refuses every later update of
    that dependency until the read works. D-159 says the work "waits at Propose and is raised as an
    alert past its time limit". The record can't hold such a version anyway, because `Dependency`
    validates both versions.
  - **By design:** with no `held_updates` joined, a dependency update is refused. The handoff says
    so, and no reader is wired into a running instance today, as for `version_limits`.
- `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_545`, with `tests/record/`,
  `tests/orchestrator/`, `tests/verify/`, and `tests/propose/`: 10 failed, 4122 passed, 645 errors.
  Every failure and error is the host's `fe_sendauth: no password supplied`. The record's own roles
  (`running`, `owner`) can't log in over TCP here. That includes this branch's two PostgreSQL cases,
  `test_at_propose.py::*[on PostgreSQL]`, which fail exactly as the existing `held_updates`
  PostgreSQL tests do. No fixture shadowing error appeared. **CI is the proof for the PostgreSQL
  cases.**
- Final `make check`: see the section below.

## Files changed

- `src/sds/verify/major_version.py`
- `src/sds/orchestrator/held_updates.py`
- `src/sds/orchestrator/kind_of_work.py`
- `src/sds/orchestrator/next_move.py`
- `src/sds/orchestrator/conveyor.py`
- `tests/orchestrator/propose/fact/conftest.py`
- `tests/orchestrator/propose/fact/test_why_propose_ends_the_work.py`
- `tests/orchestrator/propose/fact/held/`: `conftest.py`, `test_rule_6.py`, `test_rule_11.py`,
  `test_rule_21.py`, `test_rule_23.py`, `test_rule_30.py`, `test_rule_36.py`, `test_the_hold.py`
- `tests/orchestrator/held_updates/test_holds.py` and `test_at_propose.py`
- `tests/orchestrator/test_next_move.py`
- `tests/verify/test_same_precedence.py`
- this report

## Self-review

- **One path.** `_why_propose_ends_it` loops over the two checks in a fixed order. The first refusal
  or stop wins, so the line names one reason, as HQ called. `_ends_at_propose` and `next_move` read
  the reason from the enum, so the reason's text lives in one place.
- **Couldn't check is never a lift.** Every exception from the reader, and from the record read of a
  held work, becomes a refusal naming its type. `CouldntCheckError` from the match becomes a fixed
  refusal. No answer of "not held" comes from an error.
- **Retry.** Every refused step stores nothing, so a second step asks again. The whole run from
  every prefix of the record ends the same (rule 21 test).
- **No import cycle.** `held_updates` imports `propose.dependency` and `verify.major_version`; neither
  imports the orchestrator.
- One naming clash came up while building: `Orchestrator` already had `_held`, the Watch and report
  `Held` entry. The new method is `_the_update_is_held`.

## Concerns

1. **Two docstrings changed beyond item 5's "nothing else".** `kind_of_work.py` (its module
   docstring's Propose sentence) and `next_move.py` (the paragraph on Propose's ending) both said
   only the version limit ends work at Propose. Left alone, they would be false documents (build
   quality 7). Both files are in the handoff's list. I changed only those sentences, plus the
   rewrap they forced.
2. **"Another member's work" is checked against the conveyor's own record.** `HeldUpdate` carries no
   member. To build "a reply holding another member's work is refused" without changing the read's
   contract (adding a field would have changed existing `held_updates` tests), the conveyor reads
   each held work's first entry from `self.record` and compares its member. This assumes the reader
   reads the same record as the conveyor, which `HeldUpdatesOnTheRecord` over the instance's record
   does. If HQ would rather the read carry the member (`HeldUpdate.member`), that's a small
   follow-up.
3. **#182 follow-up 2 still stands.** The read scans the whole record, and the check now runs on
   every Propose step for a dependency update. This piece doesn't change that, by name.
4. **Not covered by the handoff's standards:** none found. Nothing is logged, and no network call is
   made by the code or the tests.

## Rules followed

- **Rule 5 (the flow runs one way):** the held ending moves forward to Watch and report. Nothing
  returns to Decide.
- **Rule 6 (every stage is accounted for):** Propose's line says nothing was needed and why. Decide,
  Make, Verify, and Release each get "nothing was needed, because the update is held", and Watch and
  report gives its own. Decide's "nothing was needed" is allowed because the work changes nothing.
  Tested in `held/test_rule_6.py`.
- **Rule 21 (work never waits silently, and a retry is safe):** each couldn't-check case is a
  refused step that stores nothing, and Propose's time limit raises it. A second run gives the same
  answer. Tested in `held/test_rule_21.py`.
- **Rule 30 (outside values are checked before use):** the reply is checked before use. Each item
  must be a `HeldUpdate` of the member's work, and versions go through the one SemVer parse. No
  reason repeats a name or a version. Tested in `held/test_rule_30.py` and `held/test_rule_21.py`.
- **Rule 9:** doesn't apply. No rollout or rollback happens at Propose; the hold comes from Watch and
  report's rollback.
- **Rule 36 (a rolled-back change is held):** the same update, by exact name and the same
  precedence, isn't tried again on that member while the hold stands. That holds even when the held
  work was closed or cancelled. A lift ends the hold. Tested in `held/test_rule_36.py` and
  `held_updates/test_at_propose.py`.
- **Rule 11 (the record names who acted):** Propose's line is by the instance. Tested in
  `held/test_rule_11.py`.
- **Rule 28 (only adds to the record):** the check only reads. The ending adds stage lines and
  moves, and nothing is edited or removed.
- **Rule 23 (secrets never in the record or logs):** reasons name only an error's type. Tested in
  `held/test_rule_23.py`.
- **Rule 35 (the Warden's stop outranks everything):** unchanged. The step asks the stop before
  Propose runs, as before. The existing `propose/fact/test_rule_35.py` still passes.

## Build qualities

1. **One home:** the reason's text is in `WhyProposeEndsTheWork`, the parse in `_precedence`, and
   the match in `holds`. The refusal texts are module constants or appear once.
2. **Couldn't check is never "fine":** an unreadable hold, an unreadable record, or an unreadable
   version each refuses. None of them reads as "not held".
3. **One part, one job:** `same_precedence` compares, `holds` matches, `_the_update_is_held` reads
   and refuses, and `_why_propose_ends_it` orders the two checks.
4. **Stated contract:** `ReadsHeldUpdates` is the contract. The reply is checked against it, and
   tests run both a scripted reader and the real `HeldUpdatesOnTheRecord`.
5. **Tests prove behavior, and they run:** the positive tests failed on the base on assertions, and
   none is skipped.
6. **Nothing dead:** the `ProposalVersion` import and the `assert` left over in
   `_past_a_version_limit` are removed, and the old `_the_version_limit_stops_it` is replaced.
7. **Documents say what the code does:** the `held_updates`, `conveyor`, `kind_of_work`,
   `next_move`, and `major_version` docstrings are updated (concern 1).
8. **A machine checks it:** the new tests run in `make check` and CI.

## Standards followed

- **Code Brain 5 (no secrets or outside values echoed):** no reason or error text carries a
  dependency's name, a version, or an error's message. Tested by the rule 23 and rule 30 tests.
- **Code Brain 4 (never swallow an exception):** each `except` returns a refused step naming the
  type, or the fixed couldn't-check reason, and the work is raised past its limit. Nothing is
  dropped. Exceptions are matched by type only, never by text.
- **Code Brain 3 (structured JSON logs):** no log line is added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format pass, and
  `make check` is the gate (result below). The tests are behavior tests at the conveyor's seam, the
  pure match, and the parse.

## Final `make check`

I ran `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_545 make check` on the
merged tree. Before the final run it found one problem of mine, which I fixed:

- types: `test_at_propose.py:37`, the optional `dependency` read without a None check. I added the
  check, and pyright now reports 0 errors on the file.

On the committed tree, the final run printed:

- `lint`, `format`, `types`, `areas`, `words`, `secrets`, `secret files`, `pins`, `exception text`:
  passed. (`types` is as it stands after the fix above.)
- `tests: failed`, with 12797 collected. A full pytest with the same database gave 15 failed and
  1099 errors.
  - 14 of the failures and every error are the host's `fe_sendauth: no password supplied`, in the
    record, instance health, migrations, Decide, change manager, and `held_updates` PostgreSQL tests,
    which log in as the record's own roles. I checked a sample of each kind and found the same
    error.
  - The other is `test_the_clean_tree_is_passed`. It failed on the committed tree too, with
    `git status` empty. It copies the tree and runs `make check` in the copy. That nested run printed
    12724 collected, and its tests step met the same `fe_sendauth` errors, so the inner check ends
    failed. That's the host, not the tree.
- So locally the run ends `all checks: failed: tests`, as the handoff expected for this host.

## CI

- PR #188, run `48986538488`, job `make check`: **pass**. It ran on `49b4082`, merged by GitHub with
  `main` at #187. The log printed:
  - `tests: passed (12811 tests collected, 12811 passed`, including this branch's PostgreSQL cases;
  - `types: passed`, `areas: passed`, `words: passed`;
  - `all checks: passed`.
- After that run, I merged `origin/main` at `54018af` (#187) into the branch, with no conflict, and
  pushed again. Locally it collects 12811 tests: main's 12731 plus this branch's 80. The CI run on
  that final push is on the PR.

I dropped the test database `sds_test_hq_w_545` when I finished.
