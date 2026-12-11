# Question from W-506 (p2-s4-d146-clock): two tests outside the pre-authorized edits fail

## Where it stands

Choice 1 is built as written and committed locally (WIP, not pushed): `place.py` replaces
`_answers_a_stuck` with `_answers_what_it_names`. It counts a `Retried` when a `Stuck`, or a `Replied` at
Release, of its call name at its stage and round comes before it. The new tests in
`tests/orchestrator/waiting/test_the_clock.py` all pass, and the pinning test is flipped.
`tests/orchestrator/retry/test_the_clock.py::test_a_retry_naming_no_stuck_entry_before_it_restarts_nothing`
passes unchanged, since no Release `Replied` of `SECOND_CALL` comes before its retry. Every other in-memory test
passes except these two:

- `tests/orchestrator/waiting/test_the_acts.py::test_a_retry_sent_again_with_no_new_reply_adds_nothing_more`
- `tests/orchestrator/waiting/test_on_release.py::test_a_retry_after_the_tries_were_used_gives_release_fresh_tries`
  (line 42, the second `retry(flow)`)

## Why they fail

Each one sends the Warden's retry of waiting work a second time, with no new reply, and expects `STORED` with no new
entry (rule 21: running a step a second time does no harm; `retry_the_work`'s docstring says "a retry of waiting work
sent again with no new reply is the same entry, so the record adds nothing more"). Under D-146 the first retry
restarts the limit, so on the second send the work isn't past its limit. `retrying.refusal_to_retry` then answers
`CantRetry.NOT_STUCK_OR_WAITING`, before the record's same-entry dedup is reached. The record is unchanged (no harm),
but the answer is now refused instead of stored.

Stuck work doesn't hit this. Its retry answers the `Stuck`, so `_stuck` clears and the second send is refused as
not stuck. Its tests already expect that.

## The question

Which of these do you want?

A. **Accept the new answer.** A second send of a waiting-work retry, within the restarted limit, is refused as not
   stuck or waiting, and adds nothing. I'd change only those two tests: assert `Refusal.CANT_RETRY` with
   `NOT_STUCK_OR_WAITING` and the record unchanged. I'd also correct the one sentence in `retry_the_work.py`'s module
   docstring that says it's stored (build quality 7). That docstring is outside my files too.

B. **Keep the second send stored.** `retrying.py` or `retry_the_work.py` would have to read a repeat of a retry that
   counted (same call name as the last `Retried` here, with no newer reply) as stored before the limit check. That
   changes files that choice 3 says stay unchanged.

I recommend A. It adds nothing to the record, so rule 21's "no harm" holds. Telling the Warden that the work isn't
waiting is also true after D-146, because its limit restarted. If you choose A, please authorize the two test edits
and the docstring sentence in `src/sds/orchestrator/retry_the_work.py`.

The PostgreSQL tests haven't run yet (no `SDS_TEST_DATABASE` set). I'll run them on the test database after your answer.
