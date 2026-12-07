# Question 2: the new `CantAccept` member needs a case in the acceptance tests' `CASES`

Worker W-476, handoff `p2-s4-release-branch-moved-round`, branch at `024edca` (base `0716c5e`). The
handoff's code is built and committed, with `page_text.py` changed as the scope amendment allows.
Every new test passes, and each of the three mutations the handoff names fails at least one test.

## What stops the work

`make check` (with `SDS_TEST_DATABASE` naming `sds_test_hq_w_476`) fails one test that my first
question missed:

- `tests/instance/web/client_paths/reading/test_whether_it_may_be_accepted.py:18,33-37`.
  `FROM_THE_READ` is every `CantAccept` member except `NOT_THIS_ROUND`, and
  `test_work_the_client_cant_accept_names_its_refusal` looks each one up in `CASES`
  (`tests/release/acceptance/conftest.py:113-123`). With `A_REBUILT_ROUND` added, the lookup raises
  `KeyError`.

Both files are outside the handoff's list, and the scope amendment says no test file outside the
list changes. The handoff's stop points cover this.

(The other failure in that run, `tests/checks/test_make_check.py:244`, was the clean-tree test: my
typing fixes were uncommitted. They're committed now.)

## The choice

May I change one of these test files, and which way?

- **A (my recommendation): add the case to `CASES`.** In `tests/release/acceptance/conftest.py`,
  add `CantAccept.A_REBUILT_ROUND: (_rebuilt, 2, Acceptance.ACCEPT)`, with a setup that makes
  Release fail once saying the default branch moved, runs the flow to the refusal at Verify in
  round 2, and asserts that the step is `REFUSED`. The setup imports
  `release_fails_once_with_the_fact` from my `tests/orchestrator/branch_moved/conftest.py`, so the
  stub has one home. This adds an entry and changes no assertion. Four test files parametrize over
  this `CASES`, and each then judges the rebuilt round too:
  `tests/release/acceptance/test_add_an_acceptance.py:82`, the read test named earlier,
  `tests/instance/web/client_paths/acceptance/test_the_route.py:111`, and
  `tests/instance/web/client_paths/acceptance/test_rule_23.py:67`.
  (`tests/change_manager/acceptance/test_rule_23.py` has a `CASES` of its own, and isn't affected.) I tried this in a scratch edit, since reverted:
  `pytest tests/release tests/instance tests/change_manager -k "accept or CASES or refus"` gave
  1,123 passed and none failed.
- **B: leave the member out of the read test.** In
  `tests/instance/web/client_paths/reading/test_whether_it_may_be_accepted.py`, exclude
  `A_REBUILT_ROUND` from `FROM_THE_READ` as `NOT_THIS_ROUND` is, and reword its docstring. That
  changes an existing test's data, and the read route then has no test for the new refusal.

No other test enumerates `CantAccept` beyond those that read the shared `CASES` and the two Change
Manager tests the first answer covered. The full `make check` run had no other failure.
