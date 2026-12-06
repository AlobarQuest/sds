Outcome: done

# Report: one home for the cases `next_move` refuses before the client's acceptance

Worker W-464, branch `hq/p2-s5-accepting-one-home`, from `origin/main` at `2122070` (merging `origin/main` again
before the push was a no-op).

## What I built

- **One home (choice 1).** `case_sds_cant_judge(place, verified)` in `src/sds/orchestrator/accepting.py` gives the
  message for each of the three records, or none. `HOLDS_A_CANDIDATE` moved there from `next_move.py`, because
  `next_move` imports `accepting` and the reverse import would be a cycle. `next_move._forward` calls the function
  first and raises `UnstatedCaseError` with its message. `refusal_once_verified` returns `CouldntRead` with the same
  message. Neither restates a condition. Both doors still reach it in `_forward`.
- **`next_move` unchanged (choice 2).** The same places raise with the same words at the same stages. The first case
  applies at Make, Verify, and Release; the second and third only at Verify. The approval case applies only when the
  door is read, so a place with both unread falls through to `_sds_check_accepts`, which names the door, as before.
  A door unread together with case 1 or case 2 still names the case, as before; a test pins this.
  `_sds_check_accepts` now checks only the door, and its unused `APPROVED_BY` import is gone.
- **Placement in the helper (choice 3).** The check comes after `NOT_THIS_ROUND` and before `ANSWERED`. I added no
  `CantAccept` member.
- **Assertions that flip (choice 4), and only these:**
  - `test_next_move_refuses_three_cases_the_helper_leaves_to_it` is renamed
    `test_each_case_next_move_refuses_is_couldnt_read_with_its_message`. It's parametrized over round `None` and
    `ROUND`, and asserts `CouldntRead` with `next_move`'s exact message.
  - In `test_verifys_outcome_given_apart_from_the_line_is_judged_as_the_lines`, the place is now `made=None`, and the
    `made=DONE` place is asserted to give `CouldntRead`.
  - `test_next_move_waits_exactly_when_the_client_may_answer` gains the three cases (`UNJUDGED` moved ahead of it).
- **Choice 5.** `refusal_once_verified` stays public, and its docstring says why.
- **Follow-up 2 (choice 6).** In `tests/orchestrator/accepting/test_ended_work_never_reaches_next_move.py`,
  `conveyor.next_move` is patched to raise. Stopped, cancelled, closed, and finished work each return their `StepKind`
  and add nothing. A control test shows that work that waits does reach the stand-in.
- **Follow-up 3 (choice 7).** `_after_adding` gives the fixed couldn't-check message "after the acceptance was sent to
  the record, the record held no entry for the work" when the read after the add is `NO_SUCH_WORK`. The message is
  inline, because I own `_after_adding` only.
- **Docstrings (choice 8)** in `accepting.py`'s module docstring, `next_move.py`'s module docstring,
  `refusal_once_verified`, `case_sds_cant_judge`, `_sds_check_accepts`, and `_after_adding`.

## Tests and checks

Each new test was written and run red before the code:

- 16 failed in `tests/orchestrator/accepting`.
- 4 failed in `test_records_sds_cant_judge.py`: 3 cases plus the follow-up 3 message.
- 3 failed in the read test.

The door-before-approval test passed before the change, as a pin should. Follow-up 2's tests pass on both trees,
because they pin behavior the conveyor already has.

- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_464 make check` at `12dd544`: `all checks: passed`.
  - lint, format, and types each passed (627 Python files).
  - `tests: passed`. Its `tests:` line was filtered out of my run's output, so the count comes from
    `pytest --co` (8,574) and from CI.
  - `recorded failures: 0 failed`.
  - `areas: passed (628)`, `words: passed (636 files)`.
  - `secrets: passed (751 files, 1385 versions, 131 commits)`, `secret files: passed`.
- **Collected tests:** 8,524 before, 8,574 after (+50).
  - `tests/orchestrator/accepting/test_accepting.py`: 34 → 71. The 34 is computed from the old file's
    parameters, because collecting it outside the tree failed; it agrees with the +50 total.
  - `tests/orchestrator/accepting/test_ended_work_never_reaches_next_move.py` (new): 5.
  - `tests/release/acceptance/test_records_sds_cant_judge.py` (new): 5.
  - `tests/instance/web/client_paths/reading/test_a_record_sds_cant_judge.py` (new): 3.
  - `tests/instance/web/client_paths/reading/test_whether_it_may_be_accepted.py`: 10, unchanged and passing.
- **Mutations**, each on a copy that I restored afterward:
  - With the cases judged before `_ended`, 13 tests fail, all in
    `test_a_case_is_judged_after_the_work_ends_and_after_where_and_when_it_waits`: `STOPPED`, `CANCELLED`, `CLOSED`,
    and `NOT_THIS_ROUND` with each case, and `NOT_WAITING` with the first.
  - With the second case dropped from the shared function, 8 tests fail, among them `test_next_move.py`'s
    `test_a_candidate_that_verify_did_not_check_is_refused_by_name` and the path's seeded record.
- **CI:** run 47653679469 on `be528b7` (the code commit `12dd544` plus the first version of this report):
  `success`. Its log has `tests: passed (8574 tests collected, 8574 passed`, `recorded failures: 0 failed`,
  `areas`, `words`, `secrets`, and `secret files` passed, and `all checks: passed`. The later push changes only this
  report.
- `code-standards risk`: `normal`, so `vendor-review` wasn't required.
- `/code-review` (medium, `origin/main...HEAD`): no findings.

## Files changed

- `src/sds/orchestrator/accepting.py`
- `src/sds/orchestrator/next_move.py`
- `src/sds/release/add_an_acceptance.py`: `_after_adding` only.
- `tests/orchestrator/accepting/test_accepting.py`
- `tests/orchestrator/accepting/test_ended_work_never_reaches_next_move.py` (new)
- `tests/release/acceptance/test_records_sds_cant_judge.py` (new)
- `tests/instance/web/client_paths/reading/test_a_record_sds_cant_judge.py` (new; the one read test the handoff allows)
- `docs/superpowers/reports/p2-s5-accepting-one-home-report.md` (this report)

## Self-review and small choices

- **Function name.** I named it `case_sds_cant_judge`, after what the three records are to the helper.
- **Order of the approval check.** The approval case reads `place.door is not None`. This keeps the door's message
  first in `next_move` without moving the door check, which would change the message when door-unread combines with
  case 1 or 2.
- **`_forward` passes the stage's outcome.** The function reads `verified` only at Verify, as its docstring says.
- **Finished work in follow-up 2.** "Finished at Verify" can't exist, because `Place.finished` needs the last stage.
  The finished case is work run to the end, with the client accepting.
- **Shared seed.** The seeded records' helper (`seed`, `UNJUDGED`) lives in the new release test file. The read test
  imports it from there, and `place_of` from `test_whether_it_may_be_accepted.py`. A helper-only file under `tests/`
  isn't allowed, and the acceptance `conftest.py` isn't mine.
- **Precedence tests** run on `Place` values directly. Through `where_it_stands`, a cancel after an unread approval
  doesn't count, so that combination can't be seeded from entries.

## Concerns

- **Follow-up 3's premise.** After a `NO_SUCH_WORK` refusal, `read.reason` isn't empty: `refused()` fills it from the
  refusal's value. Before this change, the message was "after the acceptance was sent to the record, no work goes by
  its name". I built the fixed message as asked; the earlier text already named the case.
- **Door message copies.** The door-unread message `f"Intake's {DOOR.name} couldn't be read"` is still written in
  four places: `accepting.py`, `next_move.py`, `decide/answering.py`, and `release/stage.py`. It's outside this
  piece's files, so I left it (build quality 1).

## Rules followed

- **1, 31 (Decide):** A record without Decide's done line, or whose approval can't be read, is never taken as
  approved. `next_move` refuses it, and the acceptance path gives couldn't check.
- **2, 7, 8, 24, 37, 18, 16, 27, 34, 36, 9:** Don't apply. This piece decides no act, approves nothing, and touches no
  house rule, secret, budget, credential, candidate, or rollback.
- **5:** The flow is unchanged. No path returns to Decide.
- **6:** Each "nothing was needed" case `next_move` refused is still refused, and the helper no longer answers as if
  the client may answer.
- **10:** The client's acceptance is taken only where `next_move` waits. Records SDS can't judge aren't taken
  (path, read, and `next_move` tests).
- **11, 28:** The path adds nothing for the three cases; the tests count the entries. No row is edited.
- **21:** Ended work is answered by the conveyor without an act (follow-up 2). A retry of a refused acceptance adds
  nothing.
- **23:** The new messages hold fixed text and SDS's own names only. No secret is involved.
- **30:** A record SDS can't judge gives couldn't check before anything outside SDS is stored.
- **35:** Unaffected. The conveyor still asks the Warden's stop before `next_move`.

## Build qualities

1. **One home:** The three cases have one home, `case_sds_cant_judge`. `HOLDS_A_CANDIDATE` moved with them.
2. **Couldn't check:** Each case gives `CouldntRead` from the helper, couldn't check from the path, and
   `may_accept` false with refusal `CouldntRead` on the read. None gives "may answer".
3. **One job:** The function is 12 lines, and the helper gains 3.
4. **Stated contract:** The function returns a message or none, and tests on both callers check it.
5. **Tests prove behavior:** Red before green, and two mutations caught.
6. **Nothing dead:** `_sds_check_accepts`'s approval branch and `next_move`'s unused import were removed.
7. **Documents match the code:** The docstrings listed in What I built were updated.
8. **Checked by a machine:** `make check` passes.

## Standards followed

- **Code Brain 4 (BLOCK):** Nothing is swallowed. `UnstatedCaseError` stays raised in `next_move`, and only the
  conveyor turns it into a step, as before.
- **Code Brain 5 (BLOCK):** No secret, token, or request body appears in a message. Follow-up 3's message is fixed
  text.
- **Code Brain 3 (BLOCK):** No log line was added.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and the type check pass. The tests run
  in `make check`, and I added no suppression comment.
