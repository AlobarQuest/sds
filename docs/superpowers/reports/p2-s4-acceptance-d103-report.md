Outcome: done

# Report: the orchestrator's acceptance, after D-103

Worker W-382. Branch `hq/p2-s4-acceptance-d103`, from `origin/main` at `2bdc3a3` ("Follow D-96 and D-97", sds #23).
`origin/main` hadn't moved at the final push, so the merge before the push had nothing to bring in.

## What I built

- **Work something happened to start is accepted by SDS's check, whatever approved it** (rule 10's last sentence,
  D-103). In `src/sds/orchestrator/next_move.py`, `_is_covered` is renamed `_sds_check_accepts`, because "covered"
  no longer says what it answers (build quality 7). Only the door decides: "something happened" gives `True`, so
  after Verify passes the move to Release carries `accepted_by_check=True`, and the conveyor adds `AcceptedByCheck`
  by the instance, as it already did for a directive or a house rule. "The client" at Decide now gets the same answer.
- **"Someone asked" is unchanged:** `False`, so the work waits for the client's acceptance whatever approved it.
- **The refusals by name that stay:** a door that couldn't be read, and an approval that couldn't be read. The
  approval is still read and refused when unread, though the answer no longer depends on it, so a Decide line with
  no readable approval never reaches Release. `UnstatedCaseError` is still raised, never caught here.
- **No stated case is left to refuse by name in the acceptance.** The old refusal of "something happened, and the
  client approved it" is gone. The other refusals by name in `next_move.py` are untouched: Verify checked nothing
  after Make made a candidate, a stage reached without a done line at Decide, and a failure at a stage other than
  Make or Verify.
- **Docstrings:** the module docstring and `MoveTo`'s docstring in `next_move.py`, and the area statement in
  `src/sds/orchestrator/__init__.py`, say what the code does now.

## Tests and checks

- **Rule tests written before the code.** I changed `test_rule_10.py` and added `test_rule_31.py`, then ran them on
  the old code: 9 failed, all on the something-happened-plus-the-client case, and 51 passed. After the code change,
  all passed.
- **`tests/orchestrator/test_rule_10.py`:**
  - The tests of work something happened to start now run over every `Approval`, not only a directive and a house
    rule: `test_rule_10_other_work_is_accepted_by_sds_check_at_verify` and
    `test_rule_10_other_work_moves_on_the_check_whether_or_not_a_person_accepted`. The helper `covered` is renamed
    `happened`, and test names with "covered work" now say "other work", the model's words in rule 10.
  - New: `test_rule_10_something_happened_and_the_client_approved_opens_release_on_sds_check`, `..._names_the_machines_acceptance`
    (the `AcceptedByCheck` is Release's, round 1, by the instance), and `..._never_waits_for_a_person`
    (`next_move` gives `MoveTo(Release, accepted_by_check=True)` with no person's acceptance).
  - Removed: `test_rule_10_work_something_happened_to_start_that_the_client_approved_is_refused` (the old refusal).
  - `test_rule_10_the_unstated_cases_are_refused_by_name_where_the_move_is_worked_out` now holds the refusals that
    remain: a door that couldn't be read, and an approval that couldn't be read, for each door.
- **`tests/orchestrator/test_rule_31.py`** (new, 5 tests): the client approved, but SDS's check is recorded as an
  `AcceptedByCheck` by an instance and no `Accepted` is added. For every approval, no acceptance on work something
  happened to start is by a person. The Decide line still says the client approved it, and one machine's acceptance follows.
- **Mutations**, each run against `test_rule_10.py` and `test_rule_31.py`, then reverted (the file was compared
  with a saved copy):
  1. Something happened + the client still refused with `UnstatedCaseError`: 9 failed, 51 passed.
  2. That case sent to wait for a person (`return door is SOMETHING_HAPPENED and approval is not the client`):
     9 failed, 51 passed.
- **Collected tests:** 2,828 at `2bdc3a3`, 2,840 here (+12): `test_rule_10.py` went from 48 to 55, and
  `test_rule_31.py` adds 5.
- **`make check` on `0e94ed7`, locally**, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_382`, which I created:
  lint, format, and types passed (202 Python files); tests passed (2,840 collected, 2,839 passed); recorded failures:
  1 failed, the listed `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`;
  areas passed (203 files of code); words passed (211 files); secrets passed (239 files, 336 versions of files, and
  26 commits); `all checks: passed`. The recorded-failures list is unchanged.
- An earlier run without `SDS_TEST_DATABASE` gave `tests: couldn't check` (the record's tests need it) and a lint
  failure on a docstring line of mine over 100 characters, which commit `0e94ed7` fixed.
- **CI:** the `make check` job on `b208872` (run 46682724915, PR #24) passed: `all checks: passed`, with 2,840
  tests collected and 2,839 passed. The commit after `b208872` changes only this report.
- **`code-standards risk`:** `normal`, so no vendor review.
- **`/code-review`** (medium) gave three nits; see the self-review.

## Files changed

- `src/sds/orchestrator/next_move.py`
- `src/sds/orchestrator/__init__.py`
- `tests/orchestrator/test_rule_10.py`
- `tests/orchestrator/test_rule_31.py` (new)
- `docs/superpowers/reports/p2-s4-acceptance-d103-report.md` (this report)

## Self-review

- The change is the smallest one that follows D-103: one function's last lines become `return door is
  Door.SOMETHING_HAPPENED`, and the `Approval` import goes, since nothing in the module uses it now.
- Review nit: `AcceptedByCheck`'s docstring in `src/sds/orchestrator/entries.py` still says "covered work". The
  handoff forbids touching `entries.py`, so I left it; see the concerns.
- Review nit: the asked-for tests at the end of `test_rule_10.py` run over `COVERING` (a directive and a house rule)
  only. I left them: asked-for work approved by the client is already tested by
  `test_rule_10_asked_for_work_moves_only_on_a_persons_acceptance` and
  `test_rule_10_a_machines_acceptance_never_opens_release_for_asked_for_work`, which run over every `Approval`, and
  by `test_rule_10_asked_for_work_waits_at_verify_until_the_client_accepts`.
- Review nit: no test has both the door and the approval unread, so the order of the two refusals isn't pinned. I
  left it: the model says nothing on which to name first.

## Small choices I made

- The new name `_sds_check_accepts`: it answers "is SDS's check this work's acceptance?".
- An approval that can't be read is still refused, though the door alone decides the answer. Rule 6 needs a done
  line at Decide that names what approved the work; dropping the refusal would let such work reach Release.
- The rule 10 tests' helper and test names use "other work", the model's words in rule 10, in place of "covered".

## Concerns

- `src/sds/orchestrator/entries.py`, `AcceptedByCheck`'s docstring, says SDS's check is "the acceptance of covered
  work". After D-103 it's also the acceptance of work the client approved at Decide, when something happened to
  start it. The file is outside this piece; a later piece that owns it can reword it to "work something happened to
  start, whatever approved it". The code doesn't depend on the docstring.
- `make check` needs `SDS_TEST_DATABASE` for a `passed` answer. I created the local database `sds_test_hq_w_382`
  for this and left it in place, as earlier workers did with theirs.

## Rules followed

- **1** (no change without a decision): unchanged; Decide's done line naming what approved the work is still read
  and refused by name when it can't be.
- **2** (SDS acts alone only where something covers the act): the client's approval at Decide covers the work, and
  SDS's check covers the acceptance under rule 10. Rule 2's listed test stays on the recorded-failures list,
  unchanged.
- **5** (the flow runs one way): the move is still Verify to Release; nothing goes back to Decide.
- **6** (every stage accounted for): unchanged; work at Make, Verify, or Release still needs a done line at Decide.
- **7** (only the client approves the client's work): the approval stays the client's; SDS accepts only by its check,
  which rule 10 now gives it, and doesn't approve anything.
- **8** (house rules): unchanged.
- **9** (a change that breaks the app never rolled out): the acceptance is given only after Verify passes; a failed
  check is still never the acceptance (`test_rule_10_a_failed_check_is_never_the_machines_acceptance`).
- **10:** followed in full, with D-103's sentence. Work someone asked for waits for the client whatever approved it;
  work something happened to start, approved by a directive, a house rule, or the client, is accepted by SDS's check
  at Verify, and the record names it as a machine's. Tested in `test_rule_10.py`.
- **11** (the record names who acted): the acceptance is by the instance.
- **16, 18, 24, 27, 34, 36, 37:** not touched by this piece.
- **21** (work never waits silently): this piece removes a refusal and a wait; no new wait is added.
- **23** (secrets): no secret is handled.
- **28** (the record only grows): the conveyor still only adds the acceptance entry; this piece doesn't touch the
  record.
- **30** (outside input is checked): the door and the approval are still read through their contract, and an
  unreadable one is refused.
- **31:** the acceptance on work the client approved is `AcceptedByCheck`, by an instance, never a person's.
  Tested in `test_rule_31.py`.
- **35** (the Warden's stop): untouched; the conveyor asks the stop before every step, as before.

## Standards followed

- **Code Brain 4 (BLOCK), no silently swallowed exceptions:** `UnstatedCaseError` is still raised by name for an
  unreadable door or approval; nothing catches and drops it.
- **Code Brain 5 (BLOCK), no secrets in logs:** this piece logs nothing.
- **Code Brain 3 (BLOCK), structured JSON logs:** not applicable; no logging added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and the type check pass; `make
  check` passes; each behavior change has a rule test written first, and two mutations each fail tests.
