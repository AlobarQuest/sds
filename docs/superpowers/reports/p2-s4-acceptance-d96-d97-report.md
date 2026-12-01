Outcome: done

# Report: the orchestrator's acceptance, after D-96 and D-97

Handoff: `~/Projects/sds-hq/state/handoffs/p2-s4-acceptance-d96-d97.md`. Branch
`hq/p2-s4-acceptance-d96-d97`, from `origin/main` at `b628409` (`origin/main` hadn't moved at the
final merge).

## What I built

1. **Work someone asked for is accepted by the client, whatever approved it (rule 10, D-96).** In
   `_is_covered`, the door "someone asked" now returns "not covered" for every approval, so Release
   waits for a person at the client's acceptance after Verify. No `AcceptedByCheck` is added for it.
   An approval that couldn't be read is still refused by name first, for either door.
2. **"Something happened" approved by the client stays refused by name.** The refusal and its test
   stay. The by-name test that used the someone-asked-with-a-house-rule case now uses this case.
3. **Decide's "nothing was needed" can't reach Make (rule 6, D-97).** `next_move` at Decide with
   `NOTHING_NEEDED` returns `MoveTo(Watch and report, round, accounts_for=(Make, Verify, Release,
   Watch and report))`. The conveyor adds a "nothing was needed, because Decide needed nothing"
   line for each of those four stages, then the move to Watch and report. The next step reads the
   work as finished. No later stage runs and no station is called. Nothing visits Release, and no
   acceptance of either kind is added.
4. **The old refusal at Verify for work Decide needed nothing for is gone.** In its place, `_forward`
   refuses by name any good outcome at Make, Verify, or Release when Decide's line isn't done:
   "`<stage>` was reached without a done line at Decide". This widens the old guard (done at Make or
   Release) to every stage that holds a candidate, and to a Decide line that's missing.
5. **The area statement and the docstrings** in `__init__.py`, `next_move.py`, and `conveyor.py`
   say what the code now does.

## Small choices I made

- **Move to the last stage, rather than walk each stage.** The work gets one `Moved` to Watch and
  report after the four lines. `Place.finished` (in `place.py`, which I don't own) needs the work at
  the last stage with a line there. Without that move, the work would read as unfinished, and
  `past_limit` would raise a false alert at Decide (tested). Visiting Make, Verify, and Release with
  a `Moved` each would read as the work reaching them, which rule 6's "work that reaches Make"
  sentence forbids here.
- **The line's text** comes from the conveyor: "because Decide needed nothing", or "because Make
  failed" as before. The conveyor reads the cause from the line it's moving on.
- **`MoveTo.accounts_for` may now include the stage moved to.** The docstring says so.
- **Widened guard.** I chose to keep a by-name refusal for a record that reaches a candidate stage
  without a done Decide line, rather than delete it, since the conveyor never makes such a record.
  It's the one place that holds rule 6's "work that reaches Make always has a done line at Decide".

## Tests and checks

- Collected tests: **2798 before, 2828 after.**
- `make check` on commit `32bbfd7`, with `SDS_TEST_DATABASE` naming my local test database
  `sds_test_hq_w_379` (PostgreSQL 16): `all checks: passed`. lint, format, types, areas, words, and
  secrets passed; `tests: passed (2828 tests collected, 2827 passed)`; `recorded failures: 1
  failed` (rule 2's listed test). A run without `SDS_TEST_DATABASE` gives errors in setup for the
  record's tests, as on `main`.
- CI on PR #23 (run `46674533808`): `make check` passed, `all checks: passed`, 2828 tests collected.
- `tests/orchestrator`: 811 passed, 1 failed. The failure is
  `test_rule_2_work_nothing_covers_waits_and_raises_an_alert`, the one listed in
  `src/sds/checks/recorded_failures.toml` (step 4). It was listed before and is still listed; no
  listed test started passing, and no failure was added.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium) on the first commit gave four findings, all marked nit:
  - Lines over 100 characters in `conveyor.py` and `test_rule_10.py`: fixed.
  - A ragged wrap in `__init__.py`: fixed.
  - The refusal said "Decide decided nothing" when Decide's line was missing: reworded to "without
    a done line at Decide", and the test covers a missing line too.
  - "A retry partway through the lines adds duplicates": not a defect. `where_it_stands` reads the
    place from the last `Moved`, which is still Decide, so the retry recomputes the same lines and
    the record keeps repeats once (`is_repeat`). I strengthened the retry test to cut the record
    after each of the four lines and after none. Each case ends with the same record as an
    uninterrupted run.
- The first `make check` run's types check found a test reading `accepted_by_check` on the
  `Next` union. I removed that line; the equality with `MoveTo(Stage.RELEASE, 1)` already checks it.

### Tests written before the code, and seen failing

Rule 6 (`tests/orchestrator/test_rule_6.py`):

- `test_rule_6_decide_needing_nothing_moves_to_the_last_stage_with_the_others_accounted_for`
- `test_rule_6_after_decide_needs_nothing_no_later_stage_or_station_is_called` (each door)
- `test_rule_6_after_decide_needs_nothing_each_later_stage_has_its_line` (each door)
- `test_rule_6_after_decide_needs_nothing_nothing_reaches_release_as_a_candidate` (each door)
- `test_rule_6_work_decide_needed_nothing_for_is_finished_and_never_past_its_limit`
- `test_rule_6_a_retry_after_some_later_lines_were_added_adds_each_once` (five cut points)

Rule 10 (`tests/orchestrator/test_rule_10.py`):

- `test_rule_10_asked_for_work_a_directive_or_house_rule_covers_waits_for_the_client` (directive,
  house rule): it waits at Verify, finishes once the client accepts, and has no `AcceptedByCheck`.
- `test_rule_10_asked_for_work_a_directive_or_house_rule_covers_is_not_accepted_by_check`
- `test_rule_10_work_that_decide_needed_nothing_for_finishes_with_no_acceptance` (each door)
- `test_rule_10_a_machines_acceptance_never_opens_release_for_asked_for_work` and
  `test_rule_10_asked_for_work_moves_only_on_a_persons_acceptance`: now for every approval.
- `test_rule_10_work_whose_kind_is_not_said_is_refused_at_verify`: now for each door.

Changed to hold the new behavior:

- Removed `test_rule_10_asked_for_work_that_a_directive_or_house_rule_approved_is_refused` and
  `test_rule_10_work_that_decide_needed_nothing_for_is_refused_at_verify`.
- `test_rule_10_the_unstated_cases_are_refused_by_name_where_the_move_is_worked_out` now uses
  "something happened" with the client.
- `test_next_move.py`: `test_work_goes_to_the_stage_that_follows` leaves out (Decide, nothing was
  needed). `test_a_change_that_nothing_decided_is_refused_by_name` is kept and covers Make, Verify,
  and Release, both good outcomes, and a Decide line that's "nothing was needed" or missing.
- `test_rule_5.py`: the one-way test allows exactly one forward jump, Decide's "nothing was needed"
  to the last stage with every later stage accounted for.

### Mutations

Each mutation was run on a scratch copy under `/tmp`, against `tests/orchestrator`. The rule 2 test
fails on every run (it's the recorded failure).

1. Asked-for work with a directive sent to Release as accepted by check: 4 rule 10 tests fail
   (`..._covers_waits_for_the_client`, `..._covers_is_not_accepted_by_check`,
   `..._a_machines_acceptance_never_opens_release_for_asked_for_work`,
   `..._asked_for_work_moves_only_on_a_persons_acceptance`).
2. The same with a house rule: the same 4 tests fail.
3. Decide's "nothing was needed" moving to Make: 7 tests fail (every new rule 6 test, and
   `test_rule_10_work_that_decide_needed_nothing_for_finishes_with_no_acceptance`).
4. Release left without its line (`AFTER_DECIDE` missing Release): 3 tests fail
   (`test_rule_6_after_decide_needs_nothing_each_later_stage_has_its_line`,
   `test_rule_6_decide_needing_nothing_moves_..._accounted_for`,
   `test_rule_5_only_a_failed_round_goes_back_and_only_to_make`).

## Files changed

- `src/sds/orchestrator/next_move.py`
- `src/sds/orchestrator/conveyor.py`
- `src/sds/orchestrator/__init__.py`
- `tests/orchestrator/test_next_move.py`
- `tests/orchestrator/test_rule_5.py`
- `tests/orchestrator/test_rule_6.py`
- `tests/orchestrator/test_rule_10.py`
- This report.

## Self-review

- `_is_covered` is shorter: three refusals and two answers, in the order door, approval, door.
- The Decide case returns before Verify's branch, so `_is_covered` is never asked about work that
  changes nothing.
- The lines come before the move, and every line is a repeat on a retry, so a retry is safe
  (rule 21).
- The Warden's stop is still asked at each step. When the stop holds, the work stays at Decide with
  its line, and the next clear step adds the later lines.

## Concerns

- **Follow-ups (D-100).** A follow-up enters through the "someone asked" door, so the orchestrator
  treats it as the client's ask and waits for the client's acceptance, as it did before. I added no
  case for it, as the handoff says.
- **D-98, D-99, and accepting again after Verify reruns** are left out, as the handoff says.
- **No `Moved` at Make, Verify, or Release for work Decide needed nothing for.** Those stages have a
  line but no arrival. Nothing in the record or in `place.py` requires an arrival before a line.
  A later reader (for example a work-status page) that lists stages by `Moved` would show the jump
  from Decide to Watch and report.
- No standard in the handoff was in conflict with a rule.

## Rules followed

- **1:** Unchanged. Work still has a done Decide line naming its approval before Make. Work with no
  decision ("nothing was needed") makes no change.
- **2:** Unchanged here. The rule 2 test stays on the recorded-failures list for step 4.
- **5:** The flow runs one way. The one jump is forward, from Decide to the last stage. Acceptance
  still gates Release, and nothing returns to Decide (`test_rule_5.py`).
- **6:** Decide's "nothing was needed" never reaches Make. Each later stage has a "nothing was
  needed" line, so none is skipped. Any good outcome at a candidate stage without a done Decide
  line is refused by name.
- **7:** Unchanged. Only the client accepts work someone asked for; a directive or a house rule
  doesn't stand in for the client's acceptance.
- **8:** Unchanged. A house rule's approval of asked-for work doesn't change who asked.
- **9, 16, 27, 34, 36, 37, 18, 24:** Not touched by this piece.
- **10:** Work someone asked for gets the client's acceptance after SDS's check, also when a
  directive or a house rule covers it. Other covered work is accepted by SDS's check, and the record
  names it as a machine's.
- **11:** The new lines and the move are by the instance.
- **21:** The work finishes, so it isn't past its limit (tested). A retry at any point is safe.
- **23:** The new lines hold only fixed text and the work's id, as before.
- **28:** Only adds to the record. The retry test checks that no entry is changed or repeated.
- **30:** Not touched. Intake's and Decide's facts are still read through the kind-of-work contract.
- **31:** `AcceptedByCheck` is added only for covered work that something happened to start, by the
  instance.
- **35:** The Warden's stop is asked before every step, including the one that writes the lines.
- **Build qualities:** 1, the later stages come from `ORDER` in one constant (`AFTER_DECIDE`).
  2, an unstated case is refused by name. 3, the functions stay small. 5, the tests prove each
  behavior, and each mutation breaks one. 6, the dead refusal was removed. 7, the area statement and
  the docstrings were updated.

## Standards followed

- **Code Brain 4 (BLOCK):** `UnstatedCaseError` stays a refusal by name. The conveyor turns it into
  a `REFUSED` step with an alert, as before; nothing catches and drops it.
- **Code Brain 5 (BLOCK):** No logging added; the new lines hold fixed text and the work's id.
- **Code Brain 3 (BLOCK):** Not applicable; no logging added.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format pass; `make check`
  is the gate; the rule tests are named `test_rule_<n>_...` and were written before the code.
