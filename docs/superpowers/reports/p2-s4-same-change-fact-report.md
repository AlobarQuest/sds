Outcome: done

# Report: p2-s4-same-change-fact (piece A of the join)

## What I built

In a round rebuilt because the default branch moved after Verify, for work someone asked for, Verify
asks the GitHub module whether the rebuilt change is the same as the change of the round the client
accepted. Its done line says the answer as a kind fact. Nothing reads the fact yet, so the work's
behavior after Verify doesn't change: `A_REBUILT_ROUND` still refuses.

- **The fact** (`src/sds/orchestrator/kind_of_work.py`): enum `RebuiltChange` with
  `THE_SAME = "the same as the accepted round's"`, `DIFFERENT = "different from the accepted round's"`,
  and `COULDNT_BE_COMPARED = "couldn't be compared"`. `REBUILT_CHANGE = KindFact("rebuilt change",
  Stage.VERIFY, RebuiltChange, frozenset({Outcome.DONE}))`. It's in `FactValue`, `FactValues`, and
  `KIND_FACTS`, and the module docstring has one sentence on it.
- **The ask** (`src/sds/verify/stage.py`): `run` hands `_judged`'s line to
  `_with_the_rebuilt_change`. A line that isn't DONE comes back untouched. Otherwise
  `_rebuilt_change` reads the place with `where_it_stands`; when it's None, the door isn't
  `Door.SOMEONE_ASKED` (None included), or this round isn't in `place.rebuilt_rounds`, it gives
  None and the line comes back unchanged. Otherwise `_rounds` builds `Rounds` from
  `accepted_round`'s candidate (`round_candidate`) and this round's candidate, each through the
  existing `_compared`. No matched round, a candidate with no commit, or `Rounds`' `ValueError` is
  `COULDNT_BE_COMPARED` with no call. Then `this_round.tries(given, SAME_CHANGE)`: no reply gives
  the call (`SAME_CHANGE = "whether the rebuilt change is the same"`, to `files_changed_call.MODULE`,
  ask `same_change_call.ask(rounds)`); a reply not by the module itself is `COULDNT_BE_COMPARED`; the
  module's own couldn't check (`COULDNT_READ`) is asked again while a try is left, then
  `COULDNT_BE_COMPARED`; any other couldn't check is `COULDNT_BE_COMPARED` at once; `THE_SAME` and
  `DIFFERENT` give their facts. The fact is added to the DONE line's facts; the line's text is
  unchanged. The module docstring has one paragraph on this ask.

### Small choices I made

- The fact's name is "rebuilt change", so its unread text reads "Verify's rebuilt change couldn't be
  read".
- The DONE line's text doesn't add the fact's words; the fact is only in `facts`. So the line text
  in a rebuilt round is the same text as any other DONE line.
- The fact is appended to the line's facts (`(*judged.facts, ...)`), not put in place of them. A DONE
  line has no facts today, so this changes nothing now. It came from the review.
- `run` got too complex for Ruff's C901 (11 > 10), so the step after `_judged` is its own function,
  `_with_the_rebuilt_change`.
- The new tests live in `tests/orchestrator/verify/rebuilt/`, with their own `conftest.py`
  (`Rebuilding`, a subclass of the verify conftest's `Verifying`). What happens between Verify's line
  in one round and Verify in the next (the acceptance, Release's failed line, the next round's Make
  and `Made`) is added to the record by hand, because the conveyor refuses a rebuilt round of
  asked-for work after Verify (`A_REBUILT_ROUND`), and that refusal is piece B's.

## Tests and checks

- Collected tests: 9,521 at `58b8207`; 9,559 after (38 new: 37 in `rebuilt/`, plus 1 from the new
  fact in the parametrized `tests/orchestrator/test_kind_fact_unread.py`).
- Tests written first: the new tests failed on `ImportError: cannot import name 'SAME_CHANGE'`
  before `stage.py` changed.
- `make check` with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_492`, on the final
  commit after merging `origin/main` (`main` hadn't moved from `58b8207`): `all checks: passed` in
  537 seconds. lint, format, types, recorded failures (0 failed), areas, words, secrets, secret
  files, and pins passed; `tests: passed (9559 tests collected, 9559 passed)`.
- Earlier full runs failed only on `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`,
  whose nested run had a setup error in
  `tests/decide/test_decide_on_the_record.py::test_an_approval_on_postgresql_gives_decides_line_and_the_move_to_make`:
  database `sds_test_hq_w_492` didn't exist. I created it with `createdb`; that test then passed.
- CI, run 48457326286 on `ee238d1` of PR #130: `all checks: passed`, `tests: passed (9559 tests collected,
  9559 passed)`, `recorded failures: 0 failed`. The tests check ran from 02:33:30 to 02:40:02 UTC,
  about 6 minutes 31 seconds; the whole job took 7 minutes 23 seconds.

### The tests (all in `tests/orchestrator/verify/rebuilt/`)

`test_the_comparison.py`:
- `test_the_same_change_call_comes_first_naming_both_rounds`: round 2's first Verify call after the
  files read is the same-change call, named `SAME_CHANGE`, to the GitHub module, with the ask
  naming round 1's base and commit and round 2's; acting on and deleting nothing; no line yet.
- `test_the_done_line_says_the_modules_answer[the same|different|couldn't check]`.
- `test_the_line_holds_no_commit_and_no_reply`.
- `test_the_modules_own_couldnt_check_is_asked_again_up_to_the_tries`, and
  `test_a_later_try_that_answers_gives_its_answer`.
- `test_a_reply_it_cant_read_is_couldnt_be_compared_at_once[for other rounds|not JSON|missing the rounds]`:
  one call, DONE, couldn't be compared. The other-rounds reply is a well-formed "the same".
- `test_a_persons_reply_is_couldnt_be_compared_whatever_it_says`: a person standing in for the
  module replies a well-formed "the same".
- `test_a_chain_names_the_round_the_client_accepted`: round 3 rebuilt, round 2 holds
  `AcceptedAsTheSameChange` and no client `Accepted`, round 1 holds the client's `Accepted`. The
  ask names round 1's base and commit and round 3's, never round 2's (six distinct commits).
- `test_the_same_given_gives_the_same_call`: the stage gives back the same call for the same given,
  and `contract_problems` is empty for it.
- `test_couldnt_be_compared_never_turns_the_line_into_anything_but_done`.

`test_no_comparison.py`:
- `test_nothing_to_compare_is_couldnt_be_compared_with_no_call[...]`: no round has the client's
  acceptance; the accepted round's candidate has no commit; the rebuilt round's candidate has no
  commit; both rounds are one base and commit (`Rounds`' `ValueError`).
- No call and no fact: `test_work_something_happened_to_start_makes_no_call_and_says_no_fact`,
  `test_a_round_after_a_failed_verify_isnt_rebuilt`,
  `test_a_release_that_failed_without_the_branch_moving_isnt_a_rebuild` (round 1 accepted, so a
  mutation that asks in a round that isn't rebuilt does make a call here),
  `test_a_rebuilt_round_whose_checks_fail_makes_no_call` (FAILED line, no fact), and
  `test_a_rebuilt_round_whose_checks_couldnt_check_makes_no_call` (the stage raises, no line).

`test_the_fact.py`: the stage contract takes the fact only on Verify's DONE line, refuses it on
FAILED and NOTHING_NEEDED, from any other stage, twice, and with a value it doesn't hold; and its
name and values.

### Mutations

Each was applied to `src/sds/verify/stage.py`, run against `tests/orchestrator/verify/rebuilt/`, and
reverted from a saved copy (the file matched the index afterward).

1. Compare against the round before (`matched = given.round - 1`): fails
   `test_a_chain_names_the_round_the_client_accepted` and
   `test_nothing_to_compare_is_couldnt_be_compared_with_no_call[no round has the client's acceptance]`.
2. Ask in a round that isn't rebuilt (`if given.round < 2:` in place of the `rebuilt_rounds` test):
   fails `test_a_round_after_a_failed_verify_isnt_rebuilt` and
   `test_a_release_that_failed_without_the_branch_moving_isnt_a_rebuild`.
3. Read the module's couldn't check after the tries as THE_SAME: fails
   `test_the_modules_own_couldnt_check_is_asked_again_up_to_the_tries`,
   `test_couldnt_be_compared_never_turns_the_line_into_anything_but_done`,
   `test_the_done_line_says_the_modules_answer[couldn't check]`, and the three
   `test_a_reply_it_cant_read_is_couldnt_be_compared_at_once` cases.
4. Use the rebuilt round's base as the accepted round's: fails
   `test_the_same_change_call_comes_first_naming_both_rounds`, `test_a_chain_names_the_round_the_client_accepted`,
   and two more.

### Existing tests

No existing test needed a change. No test in `tests/orchestrator/branch_moved/`,
`tests/release/branch_moved/`, or `tests/release/acceptance/` drives a rebuilt round through the real
`VerifyStage` (they script Verify), so none had a new call to answer, and every assertion there,
`A_REBUILT_ROUND` included, still holds. `recorded_failures.toml` is unchanged and empty of new
entries.

## Files changed

- `src/sds/orchestrator/kind_of_work.py`
- `src/sds/verify/stage.py`
- `tests/orchestrator/verify/rebuilt/conftest.py` (new)
- `tests/orchestrator/verify/rebuilt/test_the_comparison.py` (new)
- `tests/orchestrator/verify/rebuilt/test_no_comparison.py` (new)
- `tests/orchestrator/verify/rebuilt/test_the_fact.py` (new)
- `docs/superpowers/reports/p2-s4-same-change-fact-report.md` (this report)

## Self-review

- `/code-review` (medium) on `main...HEAD` found no correctness bug, and four nits. I fixed three: the
  fact is appended to the DONE line's facts; the `ValueError` comment names both causes `Rounds`
  refuses (one base and commit, or a commit that isn't one); the test's expected values are literal
  pairs, not a copy of the stage's mapping. The fourth asked why no file is named `test_rule_<n>.py`:
  the handoff says no rule's listed test is written in this piece, so these are ordinary tests.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't run.
- The comparison's answer never enters `_judged`, and a line that isn't DONE never asks.

## Concerns

- The full `make check` takes more than ten minutes locally, and the nested clean-tree run in
  `test_make_check.py` needs the test database to exist. Until I created `sds_test_hq_w_492`, the
  check failed for that reason alone.
- The `place.where_it_stands` read in Verify runs on every Verify step, including rounds that aren't
  rebuilt. It reads the record already in memory, so the cost is small.

## Rules followed

- **1, 2, 7, 8 (Decide):** nothing here approves anything or acts without cover. The fact is a
  reading, not an approval; piece B turns "the same" into `AcceptedAsTheSameChange`.
- **31:** the fact is what piece B records as a machine's acceptance; this piece writes no
  acceptance, so nothing is recorded as a person's. A person's reply standing in for the module is
  never read as the comparison (`test_a_persons_reply_is_couldnt_be_compared_whatever_it_says`).
- **5:** the flow still runs one way; this piece adds no move.
- **6:** Verify's line is still written in every case; the fact is added to it.
- **21:** the module's own couldn't check is asked again up to `TRIES`, and each try is safe to run
  again: the same given gives the same call (`test_the_same_given_gives_the_same_call`).
- **25:** the call acts on and deletes nothing, and the contract accepts it.
- **30:** the module's reply is read by `same_change_call.read_reply`, which is strict; a reply for
  other rounds, not JSON, or missing the rounds is couldn't be compared.
- **9, 10:** the second acceptance for asked-for work is unchanged here; `A_REBUILT_ROUND` still
  refuses. The fact is what lets piece B skip asking only when the change is the same.
- **16:** only the module's own reply is read.
- **27:** each round's candidate is the one in its own `Made`; the check against Verify's candidate
  is unchanged.
- **34:** whether the call is made comes from the record (the door, the rebuilt round, the accepted
  round); Make's candidate supplies only the commits compared, and changes no check Verify runs.
- **36, 18, 24:** not touched.
- **11:** the call's reply names the module; the line is the instance's as before.
- **28:** only new entries; nothing edits the record.
- **23:** no commit, path, or reply text enters the line or a reason
  (`test_the_line_holds_no_commit_and_no_reply`).
- **35:** the stop is the conveyor's, and unchanged.

## Build qualities

1. One home: the call name `SAME_CHANGE` is in `verify/stage.py`; the fact's name and values only in
   `kind_of_work.py`; the matched round only from `place.accepted_round`.
2. Couldn't check is never "the same": every path that can't read a reply is
   `COULDNT_BE_COMPARED` (mutation 3).
3. `_with_the_rebuilt_change`, `_rebuilt_change`, `_rounds`, and `_same_change_call` each do one
   step.
4. The fact goes through the stage contract, which checks it (`test_the_fact.py`).
5. Tests prove the behavior, and four mutations each fail named tests.
6. Nothing dead was added.
7. The docstrings in `kind_of_work.py` and `verify/stage.py` say what the code does. At `7dbbca2` this
   line was wrong: `kind_of_work.py`'s module docstring had no sentence for the rebuilt-change fact.
   Fix round 1 (`43eb11b`) added it, and reworded the `ValueError` comment in `verify/stage.py`.
8. Not applicable: no new standard.

## Fix round 1

Worker W-493, on `43eb11b`, fast-forward on `7dbbca2`. `git log 7dbbca2..origin/hq/same-change-fact`
printed nothing before the commit.

- `src/sds/orchestrator/kind_of_work.py`: the module docstring gains one sentence, in stage order
  after Verify's "out of date" sentence and before Release's: Verify's line, when it's done in a
  rebuilt round of asked-for work, says whether the change is the same as the round the client
  accepted, different, or couldn't be compared (D-136, D-139).
- `src/sds/verify/stage.py`: the comment on the `ValueError` handler no longer starts "Not
  swallowed:"; it says the refused rounds become the couldn't-be-compared fact on Verify's line.

No behavior, test, `word_exceptions.toml`, or `recorded_failures.toml` changed.

Checks:

- `make check` with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_493` on `43eb11b`:
  lint, format, and types passed (722 Python files); `tests: passed (9559 tests collected, 9559
  passed)`; `recorded failures: 0 failed`; areas, words, secrets, secret files, and pins passed;
  `all checks: passed`.
- CI, run 48460703405 on `43eb11b`: `tests: passed (9559 tests collected, 9559 passed)`,
  `recorded failures: 0 failed`, `all checks: passed`.

## Standards followed

- **Code Brain 4:** the `ValueError` from `Rounds` is caught on purpose, with an inline reason,
  and turned into the couldn't-compare fact. No error is logged, as in the module's own code.
- **Code Brain 5:** no commit, path, or reply text is logged or written into the line.
- **Code Brain 3:** not applicable; no logging is added.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format pass, `make check`
  is the gate, and the tests drive the stage through the conveyor with a fake module.
