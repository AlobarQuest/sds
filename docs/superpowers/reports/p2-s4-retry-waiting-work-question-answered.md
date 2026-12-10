# Question: p2-s4-retry-waiting-work (W-504)

Stop point reached: an existing assertion must change, and it isn't one of the pre-authorized edits.

## What conflicts

HQ's choice 6 widens the record's check: a `Retried` is taken when it names a kept `Replied` at
Release with the same work, round, and call name. Two existing tests assert that exactly this case
is refused:

1. `tests/record/test_retried.py::test_one_that_names_no_stuck_entry_in_its_place_is_refused`,
   case `"a reply with no stuck entry"` (`ELSEWHERE`, line 67). It keeps `_stuck(work)[:2]`: a
   `Called` and its `Replied` at Release, round 2, call name `merge`. Then it asserts that a
   `Retried` at Release, round 2, naming `merge` is refused. The test runs on the in-memory record
   and on PostgreSQL.
2. `tests/orchestrator/stuck/test_rule_28.py::test_rule_28_a_retry_naming_no_stuck_entry_is_refused_and_nothing_is_added`
   (line 50). It runs to Release, adds the call and its reply (`add_refusal(flow)`), and asserts
   that `retried_entry(flow)`, which names that reply, is refused. This is a rule test (rule 28).

With the widened check, both now fail, as choice 6 says they should. These are the only failures
left: every other test I can run locally passes. I can't run the PostgreSQL tests because there is
no local credential. In the full suite, the other failures were the clean-tree test, which fails
while the tree has uncommitted work, and three cases of test 1 that matched on the refusal's text.
I fixed those by keeping the old text as the start of the new message, so no assertion changed.

## The edit I'd make (A), if approved

1. `tests/record/test_retried.py`: change the `"a reply with no stuck entry"` case to
   `"a reply in another round"`: `lambda work: _stuck(work, round=1)[:2]`. Rename the test and the
   module docstring from "names no stuck entry" to "names no stuck entry or reply" in its place.
   The case where a reply in the same place is taken is already covered by my new
   `tests/record/test_retried_check.py` and the new conformance point.
2. `tests/orchestrator/stuck/test_rule_28.py`: keep the test, and make the retry name something
   nothing kept holds: `retried_entry(flow, "another-call")`. It still proves rule 28: a refused
   entry adds nothing. The test's name stays accurate ("naming no stuck entry").

Option B is to keep both assertions, which means choice 6 can't be built as written.

## Where the work stands

All code and new tests are in the worktree, uncommitted: choices 1 to 10, the web paths, the
conformance point, and the clock pin naming D-146. One small choice to flag now: to keep
`refusal_to_retry(place, past)` pure, `Place` gains one field, `replied`, the latest `Replied` at
the stage and round where the work stands. It's in `src/sds/orchestrator/place.py`, which isn't on
the handoff's file list, though it is inside `src/sds/orchestrator/`. `_stuck`,
`_limit_counts_from`, and `_answers_a_stuck` are unchanged.

`code-standards risk` gives `high-risk`, because the diff touches
`tests/instance/web/wardens_paths/test_another_audience_or_login.py`, a pre-authorized call-site
edit. So `vendor-review` will run before the PR.
