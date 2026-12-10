Outcome: done

# Report: p2-s4-same-change-readers

Worker W-494, branch `hq/same-change-readers`, PR AlobarQuest/sds#131 (not merged). The branch starts
at `d08acc0`. `origin/main` hadn't moved when I merged it before the final push.

## What I built

Piece B of the join reads Verify's `REBUILT_CHANGE` fact. I made HQ's five choices as written.

1. **`orchestrator/accepting.py`**
   - `CantAccept.A_REBUILT_ROUND` is removed. Two members replace it: `ACCEPTED_AS_THE_SAME_CHANGE`
     and `REBUILT_CHANGE_UNSAID`.
   - A public `rebuilt_change(place)` is the one reader of the fact. It reads only a Verify line
     with an outcome in `REBUILT_CHANGE.only_when`, and gives None when there's no line.
   - In a rebuilt round, THE_SAME gives `ACCEPTED_AS_THE_SAME_CHANGE`, and an absent fact gives
     `REBUILT_CHANGE_UNSAID`. DIFFERENT and COULDNT_BE_COMPARED fall through to the checks after
     it.
   - Both functions keep their signatures, and I updated the module docstring.
2. **`orchestrator/next_move.py`**
   - `MoveTo` has a new field, `accepted_as_the_same_change`.
   - The Verify part of `_forward` moved into `_after_verify`, because ruff's C901 complexity
     limit failed otherwise.
   - THE_SAME in a rebuilt round of asked-for work returns
     `MoveTo(RELEASE, round, accepted_as_the_same_change=True)`. This check comes after the
     `not_accepted` and `accepted` checks and before `refusal_once_verified`.
   - THE_SAME on work something happened to start, or in a round that isn't rebuilt, raises
     `UnstatedCaseError` by name. When the door is unread, the door is named first.
3. **`orchestrator/conveyor.py`**
   - `step` passes the entries to `_go_on`.
   - On the new move, `_accept_as_the_same_change` adds
     `AcceptedAsTheSameChange(matched_round=accepted_round(entries, round))` by the instance, then
     the move.
   - When `accepted_round` gives None, the step adds nothing and returns `StepKind.REFUSED` with
     `NO_ACCEPTED_ROUND`, a reason in fixed words.
4. **`release/stage.py` `_check_accepted`**: asked-for work passes on `place.accepted`, or on an
   `AcceptedAsTheSameChange` in this round. The shared `_in_this_round` helper reads that entry and
   `AcceptedByCheck` the same way. I updated the docstring. `place.py` is unchanged.
5. **`change_manager/page_text.py`**: `CANT_ACCEPT_NOT_SHOWN` lists both new members in place of
   `A_REBUILT_ROUND`, and I updated the module docstring.

### Small choices

These are choices the model leaves open:

- **Where the refusal of a misplaced THE_SAME runs.** `_the_same_change` runs at the start of
  `_after_verify`, before `_sds_check_accepts`. Otherwise, work something happened to start would
  return its `AcceptedByCheck` move before the refusal is reached. The consequence: a misplaced
  THE_SAME is refused even when a client's answer is in the round. I treat it as a record SDS can't
  judge, as `case_sds_cant_judge` is treated.
- **Only THE_SAME is refused out of place.** DIFFERENT or COULDNT_BE_COMPARED on a round that isn't
  rebuilt, or on work something happened to start, keeps today's behavior. That's the handoff's
  stated scope.
- **Member names.** I picked `ACCEPTED_AS_THE_SAME_CHANGE` and `REBUILT_CHANGE_UNSAID`. The words
  check passed on both.

## Tests and checks

I wrote the tests first and saw them fail for the expected reason, the old `A_REBUILT_ROUND`
refusal, before I changed any source. There's one exception:
`test_a_rebuilt_round_whose_change_isnt_found_the_same_may_be_accepted`, in the read-route test
file, was added after the source. It can't be collected against `d08acc0`, because `CASES` names
the new members. Instead, I mutated `_rebuilt_round` to refuse DIFFERENT and COULDNT_BE_COMPARED,
as the old code did, and both of its cases failed. Then I restored the source.

**New tests in `tests/orchestrator/same_change/`:**

- `conftest.py`: `scripted_rebuild` (scripted Verify), and `rebuilt_to_its_line` and
  `chain_to_its_line`, which run Verify's own stage through `Rebuilding`. The `Rebuilding` helpers
  are reused, not copied.
- `test_the_move.py`: the same change moves to Release with the new field. DIFFERENT and
  COULDNT_BE_COMPARED wait, and the client's acceptance moves them on. A missing fact is refused
  by name. THE_SAME is refused outside a rebuilt round and on work something happened to start,
  with the door named first when it's unread. The client's answer is read first.
- `test_the_conveyor.py`:
  - THE_SAME gives one `AcceptedAsTheSameChange` by the instance in round 2, with
    `matched_round` 1 and no `Accepted` for round 2.
  - The chain test runs round 3 against round 1, past round 2 accepted by SDS, and ties
    `matched_round` to the base and commit Verify's ask named.
  - For DIFFERENT and COULDNT_CHECK: the work waits, the client's acceptance through the
    add-an-acceptance path moves it to Release, and their not accepting ends it.
  - The client's answer on a THE_SAME round is refused.
  - With no accepted round, the step is refused and the record is unchanged.
- Rule tests: `test_rule_10.py`, `test_rule_21.py` (a repeated step keeps one acceptance),
  `test_rule_28.py` (the step only appends), and `test_rule_31.py` (a machine's acceptance, never a
  person's). The missing-fact test is
  `test_rule_10_a_rebuilt_round_whose_line_says_nothing_of_the_change_never_reaches_release`.

**Other new and changed tests:**

- New, `tests/release/acceptance/test_the_same_change.py`: Release passes on
  `AcceptedAsTheSameChange` in the round. It refuses one from an earlier round, and refuses
  `AcceptedByCheck` for asked-for work.
- Changed, `tests/release/acceptance/conftest.py`: `CASES` has both new members. The THE_SAME
  setup stops with Verify's line in place, before any step reads it. That feeds the
  add-an-acceptance path, the instance's route, its rule 23 test, and the read route.
- Changed, `tests/orchestrator/branch_moved/test_acceptance.py`: it's now about the missing fact,
  and adds THE_SAME, DIFFERENT, and COULDNT_BE_COMPARED cases.
- Changed, `tests/orchestrator/accepting/test_accepting.py`: two new cases in `cases()`.
- Changed, `tests/instance/web/client_paths/reading/test_whether_it_may_be_accepted.py`: a rebuilt
  round found DIFFERENT or COULDNT_BE_COMPARED may be accepted.
- Not edited: `tests/change_manager/test_pages.py` and `acceptance/test_the_page.py` iterate
  `CantAccept`, so they pick up the new members with no edit. No assertion outside the named files
  changed.

**Mutations.** I ran each one on `tests/orchestrator`, `tests/release`,
`tests/instance/web/client_paths`, and `tests/change_manager`, then restored the files and checked
them with `cmp`. Each mutation was caught:

| Mutation | Result |
|---|---|
| THE_SAME read as DIFFERENT in `rebuilt_change` | 19 failed |
| The writer's `matched_round=matched + 1` | 8 failed, including the round 3 against round 1 chain test |
| The missing-fact refusal dropped | 14 failed, including the named rule 10 test and the `next_move` and path tests |

**`make check`** on `803cc30`, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_494`, gave
`all checks: passed`:

- lint, format, types, areas, words, secrets, secret files, and pins all passed.
- `recorded failures: 0 failed`.
- The collected-test count went from 9,559 at `d08acc0` to **9,607**, all passed.

CI on PR #131: see `## CI` at the end of this report.

## Files changed

Source:

- `src/sds/orchestrator/accepting.py`
- `src/sds/orchestrator/next_move.py`
- `src/sds/orchestrator/conveyor.py`
- `src/sds/release/stage.py`
- `src/sds/change_manager/page_text.py`

Tests:

- `tests/orchestrator/same_change/`: `conftest.py`, `test_the_move.py`, `test_the_conveyor.py`, and
  `test_rule_10.py`, `test_rule_21.py`, `test_rule_28.py`, `test_rule_31.py`, all new
- `tests/release/acceptance/test_the_same_change.py` (new)
- `tests/release/acceptance/conftest.py`
- `tests/orchestrator/branch_moved/test_acceptance.py`
- `tests/orchestrator/accepting/test_accepting.py`
- `tests/instance/web/client_paths/reading/test_whether_it_may_be_accepted.py`

No other file changed.

## Self-review

- **`/code-review`** ran at the high level on the branch diff and made five findings, all graded
  nit:
  1. Release's gate doesn't recheck that the round is rebuilt or what `matched_round` names. Not
     changed: choice 4 says to pass on the entry, as the other door reads `AcceptedByCheck`. It's
     under concerns.
  2. A misplaced THE_SAME is refused before the client's answer is read. Kept on purpose; see the
     small choices.
  3. The rebuilt-round refusal comes before `NOT_THIS_ROUND`. Not changed: that is
     `A_REBUILT_ROUND`'s old place, and an existing test pins it.
  4. The conveyor's docstring cited `place.accepted_round` ambiguously. Fixed in `803cc30`.
  5. Verify's "nothing was needed" in a rebuilt round reads as `REBUILT_CHANGE_UNSAID`. Not
     changed: that's choice 3 as written.
- **`code-standards risk`** gave `normal`, so `vendor-review` wasn't required and I didn't run it.
- No logging was added, no exception is swallowed, and no reason holds a commit, path, or reply
  text.

## Concerns

- **Release's gate trusts the entry.** `_check_accepted` takes any `AcceptedAsTheSameChange` in
  the round for asked-for work. Only the conveyor writes it, and only after `next_move` read
  THE_SAME in a rebuilt round. Release itself doesn't recheck the round or Verify's fact. This is
  choice 4 as HQ wrote it, and it matches how the other door reads `AcceptedByCheck`. If HQ wants
  defense in depth for rule 10, a later piece can require the round to be rebuilt and Verify's
  line to say THE_SAME.
- **A Verify "nothing was needed" line in a rebuilt round is refused as `REBUILT_CHANGE_UNSAID`.**
  That keeps the model's "a rebuild that finds nothing left to change ends the work" unbuilt, as the
  handoff says.
- **Standards coverage.** No concern came up that the handoff's `## Standards` section doesn't
  cover.

## Rules followed

- **1 (no change without a decision).** Not touched. A rebuilt round still needed the client's
  acceptance of an earlier round of the same change.
- **2 (SDS acts alone only where something covers it).** SDS accepts alone only when its check
  finds the change the same as one the client accepted (D-136). Every other rebuilt round waits for
  the client.
- **5 (the flow runs one way).** A THE_SAME round goes forward to Release, and nothing returns to
  Decide. `test_rule_5` passes unchanged.
- **6 (every stage is accounted for).** The move accounts for no stage, and Verify's line is in the
  record before it.
- **7 (only the client approves the client's work).** SDS's acceptance stands only on a client's
  `Accepted` of the matched round. `accepted_round` counts only the client's `Accepted`.
- **8 (house rules).** Not touched.
- **9 (a change that breaks the app).** Not touched. Verify's checks still run in the rebuilt
  round.
- **10 (two acceptances for asked-for work).**
  - The same change carries the client's earlier acceptance forward.
  - A different change, or one that couldn't be compared, asks the client again.
  - A line that doesn't say never reaches Release (`test_rule_10.py`).
  - Release's gate takes the machine's acceptance only for asked-for work.
- **11 (the record names who acted).** `AcceptedAsTheSameChange` is by the instance.
- **16 (SDS checks a step done by hand).** Not touched. Piece A's Verify reads only the module's
  own reply.
- **18 (no instance holds the hosting credential).** Not touched.
- **21 (work never waits silently; retries are safe).**
  - The refusals are `StepKind.REFUSED`, which raises an alert.
  - A repeated step keeps one acceptance (`test_rule_21.py`).
  - The refusal for no accepted round adds nothing.
- **23 (secrets never in the record).** Every new reason and line is fixed text and round numbers.
- **24 (exposed secrets).** Not touched.
- **25 (a module acts only on what the work names).** No module call was added.
- **27 (Release puts live the candidate Verify checked).** Unchanged. `_candidate` and
  `_releasable` still run after the acceptance check.
- **28 (SDS only adds to the record).** The step only appends (`test_rule_28.py`).
- **30 (outside input is checked).** No outside input is read here. The fact is read through
  `KindFact.read`, which gives None on an unknown value.
- **31 (approval proven, kind recorded).** The machine's acceptance is its own entry kind, by the
  instance, never an `Accepted` (`test_rule_31.py`).
- **34 (Make can't change what Verify checks).** Not touched.
- **35 (the Warden's stop outranks everything).** Not touched. `step` reads the stop before
  `_go_on`.
- **36 (a rolled-back change is held).** Not touched.

## Build qualities

1. **One home for each fact.** `rebuilt_change` is the one reader of the fact, and `next_move` and
   `accepting` share it. `accepted_round` is the one home of the matched round, which Verify and
   the conveyor both use. `CASES` remains the one set of path cases.
2. **"Couldn't check" isn't reported as "fine".** An absent or unreadable fact is a refusal by
   name, never a pass. COULDNT_BE_COMPARED asks the client.
3. **One part, one job.** `_after_verify`, `_the_same_change`, `_accept_as_the_same_change`, and
   `_in_this_round` are each small.
4. **A stated contract.** `MoveTo`'s docstring states the new field. The page-text test holds
   `CANT_ACCEPT_NOT_SHOWN` to every `CantAccept`.
5. **Tests prove behavior.** The tests were written first, and all three mutations were caught.
6. **Nothing dead stays.** `A_REBUILT_ROUND` is removed everywhere.
7. **Documents say what the code does.** I updated the docstrings of `accepting`, `next_move`,
   `MoveTo`, `conveyor`, `release/stage`, and `page_text`.
8. **Machine-checked standards.** `make check` covers them, and it passes.

## Standards followed

- **Code Brain 4 (never silently swallow an exception).** No `except` was added. Each refusal is a
  named `UnstatedCaseError` or `StepKind.REFUSED`.
- **Code Brain 5 (never log secrets).** No logging was added. Reasons hold fixed text only, with no
  commit, path, or reply text.
- **Code Brain 3 (structured JSON logs).** Doesn't apply: this piece adds no logging.
- **Roads.** `linting-formatting`: ruff lint and format pass. `ci-gate`: `make check` passes. For
  `testing-strategy`, see the tests and mutations in the earlier sections.

## CI

GitHub Actions run 48468675429 on `803cc30` (PR #131) passed `make check` in 10m32s for the job.
The log gives no separate time for the tests check; 10m05s is the whole `make check` step, which
holds it. The report-only commit after it is checked by the run on the PR's final head. It reported `all checks: passed`, 9,607 tests collected and passed,
`recorded failures: 0 failed`, and passed areas, words, and secrets.
