Outcome: done

# The acts for work that ended and then stopped, and the client's cancel of stopped work

## What I built

1. **Ended, then stopped at Make, Verify, or Release.** The Warden's close ends the work where it stands. The Warden's retry lifts the stop, and the work goes on to Watch and report without running that stage again.
2. **Ended, then past its limit at Watch and report, with no stop.** The Warden's second close ends it.
3. **The client's stopped work.** They can cancel it until Release starts, and the cancel lifts the stop. Work a house rule approved, and work nobody asked for or approved, are still refused.
4. **The second close's account** names each branch left. It also names each branch that may be left: one whose write has no usable reply, or gave a commit no `Made` holds. It says that none was left only when neither is so. A rollback's branch is read the same way.
5. **The pages** offer each act where its judge allows it. On ended work, the retry's form says the work goes on to Watch and report, and the close's says that SDS does no more for it.

There's no new kind of entry, no new field in one, and no change to `last_release.toml`.

## Checks

- `make check` on the final code, its tests in four parts, answered `all checks: failed: tests`: 25,314 tests collected, 25,311 passed. Every other check passed, the last-release check among them. The three that failed are in `tests/checks/test_make_check.py`, and each passed when run again: `test_a_copy_leaves_out_only_the_proofs` (this report wasn't committed yet), `test_types_is_failed` (its `pyright` was stopped from outside, most likely for memory), and `test_the_clean_tree_is_passed` (it hit its own 600 s limit beside the other parts; alone it took 297 s). I didn't run the whole check again; CI gives the whole answer.
- Failing first: 95 of the new or changed tests failed before the code. PostgreSQL is 18 here; CI uses 16.
- `/code-review` found 3 things. Fixed: a close of late held work that loses to the client's cancel is refused by name. The other two are the last two concerns. The risk check says `normal`, so no vendor review ran.

## Existing tests changed

The handoff says the four tests the 4-6c report names still expect a refusal. As written, three of them refused what items 1 and 3 allow, so each keeps its refusal on a case that's still refused:

- `test_ended_work_with_no_stop_is_refused_as_ended`: unchanged; it's inside the limit.
- `test_ended_work_stopped_at_another_stage_is_refused_as_ended`: its stop now names a stage where the work doesn't stand.
- `test_work_that_is_over_or_released_is_refused_by_name`: the stopped row (`CantCancel.STOPPED`) is now two: stopped and released, and stopped and cancelled.
- `test_a_cancel_of_work_already_stopped_is_refused_and_adds_nothing`: the work is now stopped at Release, and the reason is `RELEASE_STARTED`, not `STOPPED`.

Also:

- `retry/test_retrying.py::test_a_cancelled_and_stopped_place_names_the_cancel_first`: its stop is now the second at its place, which no retry can name; the assertion is the same.
- `close_at_every_stage/every_way/test_rule_21.py`: `NOT_YET` was to be empty, so it and its branch are gone, and every way must be closable.
- `ended_then_stopped/test_rule_29.py` is replaced by `test_the_acts.py` and `test_rule_21.py`.

## Concerns

- A stop that isn't the first at Make, Verify, or Release can be closed and not retried, since a number there can be a call's name. The page offers only the close.
- A second close of cancelled held work stops a rollback the default branch doesn't hold yet, as a first close of held work does today. The form says so. The hold stays until the Warden lifts it.
- A first close or cancel at Watch and report names only branches the record holds a commit for, as before this change.
- `docs/operations/` has no page that describes these acts, so none changed.

## My calls

- **A first close at Watch and report has that stage's limit to take effect** before a second is taken. Without this, a close of late work sent twice would end the work before its branches are deleted (rule 21). The alert's timing is as it was. It's a field of `PastLimit`, which is worked out and never stored.
- "May have left" also covers a write that gave a commit no `Made` holds: the text is true either way.
- `CantCancel.STOPPED` is removed, since nothing gives it.

## Rules followed

- 21: each act sent twice is kept once, and work can be closed in every way it can stand unfinished. 5, 6: ended work only goes on to Watch and report, and the entry is the stage's account.
- 7, 8, 11: only the Warden closes and retries, only the client cancels, never a house rule's work, and each entry names who acted. 28: each act only adds an entry. 29: the last release reads every entry these acts add.
- 30: a branch write's reply is read strictly, and one that can't be read is never "none left". 16: a person's reply isn't read as the module's. 23: the account holds branch names alone.
- 35: a second close runs no stage and places no call. 36: a hold outlasts the second close. 9: the Warden still chooses what follows a break.
- 1, 2, 3, 10, 14, 15, 17, 18, 19, 24, 26, 27, 31, 33, 34, 37: don't apply: no approval, check, release, secret, access, setting, or budget changed.
- Build qualities: one function says what a second close names, and each branch's kind has one name. Tests came first.

## Standards followed

- Code Brain 3, 5: no log line added. Code Brain 4: each new `except` says why it isn't swallowed. It logs nothing, since the account states what it means.
- Infra Brain 2, 591, 593: no secret or token in the change.
- `STANDARDS.md`: followed, with no new suppression comment.
