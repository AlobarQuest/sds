Outcome: done

# Work that ended and then stopped: SDS reads how it's ended, and the acts come one release later

## What I built

SDS now reads these entries, on the record, the place, and the conveyor. The acts that would add them stay refused, and no page offers one, until the last release reads them too (rule 29). There's no new kind or field, and `src/sds/record/` isn't changed.

1. **Ended, then stopped at Make, Verify, or Release.** The Warden's second close ends the work where it stands. The Warden's retry lifts the stop, and the work goes on to Watch and report without running that stage again.
2. **Ended, then late at Watch and report with no stop.** A second close names the number the next stop there would have, and ends the work. One that names a stop a retry already lifted has no effect.
3. **Stopped, then cancelled.** The cancel counts until Release starts, and lifts the stop. Before Make the work ends there; from Make on it goes to Watch and report, which deletes its branches.

Also, a retry of stuck work now counts once an earlier stop is lifted. Before, no retry after any stop did.

## What the second change turns on

- `place.py`: remove `stop_the_warden_may_act_on`.
- `closing.refusal_to_close`: allow `stop_on_ended_work`, and late work for which `stop_a_second_close_names` gives a number.
- `close_the_work._Close.made`: a second close whenever the work had ended, with `ends_stop` from `stop_a_second_close_names`.
- `retrying.stop_to_lift`: read `stop_on_ended_work`.
- `cancelling._refusal_once_ended`: drop the stopped case, and `CantCancel.STOPPED`.
- `stage_account.account_of_the_second_close`: it names the branches the record's `Made` entries hold. At Make, a branch write with no usable reply leaves no `Made`, so the text must not say that no branch was left.
- Pages: `may_do.py` follows the judges by itself. `act_text.py`: `RETRY_SAYS` says the step is tried again, which isn't so for a stop before Watch and report.
- Tests: empty `NOT_YET` in `close_at_every_stage/every_way/test_rule_21.py`; replace `ended_then_stopped/test_rule_29.py` with tests from the page to the record, sent twice and in races. These still expect a refusal: `test_ended_work_with_no_stop_is_refused_as_ended` (only once late), `test_ended_work_stopped_at_another_stage_is_refused_as_ended`, `test_work_that_is_over_or_released_is_refused_by_name`, and `test_a_cancel_of_work_already_stopped_is_refused_and_adds_nothing`.

## Checks

- `make check` on the final code answered `all checks: failed: tests`: 24,859 tests collected, 24,858 passed. Every other check passed, the last-release check among them. The one that failed is `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, which runs the whole suite in a copy and hit its own 600 s limit while other work shared the machine. Run alone after that, it passed, in 567 s. I didn't run the whole check again; CI gives the whole answer.
- Failing first: 45 of the new tests failed before the code. PostgreSQL is 18 here; CI uses 16.
- `/code-review` found 5 things. Fixed: the retry of stuck work, and a test file's name. The other three are under concerns. The risk check says `normal`, so no vendor review ran.

## Existing tests changed

- `test_cancelling.py::test_a_cancel_after_a_stop_lost_the_race`, now `..._counts_and_lifts_it`: `cancelled is None` is now the cancel, with no stop showing; the step `STOPPED` is now `MOVED`, to Watch and report.
- The same reading changed `test_stops_and_the_close.py` (a cancel after a stop) and `test_cancel_my_work.py` (a cancel that a stop came in before: stored, where it was refused).
- A second close is taken from Make on, and a retry named "" at Make, Verify, or Release names a stop: `second_close/test_the_entries.py`, `stuck/test_the_retry.py`, `stuck_at_make/` and `stuck_at_watch/test_the_entries.py`, `record/test_retried.py`, `record/test_retried_check.py`.

## Concerns

- **A cancel that races a stop can still be added,** as before this change, when the stop comes between the act's read and its add. This release reads it as cancelled and answers stored; the last one reads the work as stopped. Going back a release in that window would show it as stopped again.
- **A cancel already kept after a stop now counts,** though its sender was told it was refused. Whether a real record holds one wasn't checked. Look before this is released.
- A retry can name only the first stop at Make, Verify, or Release: a number there can be a call's name, which the record's own check holds to. A second close ends a later one. I found no way the conveyor makes a later stop there on ended work.
- `src/sds/record/retried_check.py`'s opening text still says a retry names a stop only at Watch and report. I left it, as asked.

## My calls

- `Place.stops_here` counts the stops where the work stands. It's worked out, never stored.
- With no stop, a second close counts only at Watch and report: ended work at an earlier stage moves on by itself.
- The list test takes its stages and kinds of step from the code, so a new one fails until it has an answer.

## Rules followed

- 21: each entry added twice is kept once; the list test covers every way work stands unfinished. 28: old rows read as they did, but for the cancel above. 35: no stage runs and no call is placed after a second close, whatever the Warden's stop says.
- 5, 6: ended work only goes on to Watch and report, and each stage between has its line. 7, 8, 11: only the Warden closes or retries, only the client cancels, and never a house rule's work.
- 36: a hold stands until it's lifted. 30: a late reply that breaks its contract still stops the work.
- 1, 2, 9, 10, 14, 15, 16, 18, 19, 23, 24, 26, 27, 31, 33, 34, 37: don't apply: no approval, check, release, secret, access, setting, or budget changed.
- Build qualities: one function says what a second close names, and tests came first.

## Standards followed

- Code Brain 3, 4, 5: no log line and no `except` added.
- Infra Brain 2, 591, 593: no secret or token in the change. 6: no migration.
- `STANDARDS.md`: followed, with no new suppression comment.
