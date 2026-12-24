Outcome: done

# An exposure's alert closes when its rotation ends

## What it does now

- **An exposed secret's alert is resolved** once its rotation finished with the new value in use. The lane reads that from the record (`exposed_rotations_lane.py`), and each process says it once, so a restart in between changes nothing. Closed, cancelled, stopped, stuck, or unread: the alert stays open.
- **One mechanism for the rest.** `AlertBook.now_open` sends the resolved alert for a condition a whole look no longer finds. It's tried until alert-hub takes it, and then forgotten.
- **Couldn't check resolves nothing.** A subject with a report that couldn't check isn't looked at whole, and neither is any when the unread work may be anyone's. The npm lane needs an answer for each newer release too, and house rule 4's lane doesn't call a down app looked at whole when it didn't ask the restarts' limit.

## Every key, and how its alert ends

| Key | Ends |
|---|---|
| `exposed_rotation_key` | Resolved, from the record; left open when the rotation ended any other way |
| `down_key` | Resolved by the app being back, as before |
| Work: past its limit, refused, stopped, came to the Warden, stuck, waiting for the client | Resolved by the book |
| Work: held | Resolved by the book once the hold ends, each time it was raised |
| Work: expired, a launch left | A person closes it: it happened once |
| `pass_key`, `reporter_key`, `stop_key`, `alarm_key`, `read_key`, `step_key` | Resolved by the book |
| `restart_key`, `backup_key`, `report_key`, `vulnerability_key`, `rotation_key`, `client_age_key` | Resolved by the book |
| `record_backup_key`, `credential_key` | Resolved by the book, once a backup is stored, or the check passes |
| `exposure_key` | Its couldn't check is resolved by the book |
| `telling_key`, `ServerErrorAlerts`, `lock_key` | A person closes it |
| `path_key` | Never fires |

## Checks

- `make check`: `all checks: failed: tests`, on a busy machine: 24,726 tests collected, 24,725 passed, and every other check passed. The one that failed, `test_the_clean_tree_is_passed`, runs a whole `make check` on a copy of the tree, and ran past its own limit of 600 seconds. Run again alone, on the same code, it passed. Two runs before gave couldn't check: Pyright was killed in one, and the tests ran past their 2,400 seconds in the other. No single run passed whole here, so CI's is the one to go by. Only this report changed after.
- `test_the_alert_ends.py`: on `main`'s code 10 of its 14 fail. The other 4 check that a closed rotation's alert stays open, which held already. `test_how_alerts_end.py`: 11 of 12 failed there; the one that passed checks that an expiry stays open. All pass now.
- `/code-review` (low): no findings. The risk check: `normal`.
- Not run: a real alert-hub. Tests changed: the made-up alert-hub now answers a resolved alert as the real one does, and two tests that counted alerts by title now tell firing from resolved. None is weakened.

## Concerns

- After a restart the book knows nothing. A condition other than an app's or an exposure's that ended before the new process first looked stays open until a person closes it. The book's text says so.
- An exposure whose rotation was closed stays open even when a later rotation of the same secret succeeds: only that rotation's own key is resolved.
- Turning Update off for a member closes its npm alerts, as the lane already had it, so they're now resolved too. The same goes for a missed backup when no database of the member's is ready.
- `docs/operations/exposed-secret.md` isn't mine to change. It could say that the alert resolves itself, and that a closed rotation leaves it open.
- No standard given covers alerts. No rule disagrees with the repository's CLAUDE.md.

## Calls

- "In use" means finished, with the module's own done reply to the switch: a reply a person gave doesn't count.
- The lane has a gist of its own, `EXPOSED_ROTATION`, so no pass reads a finished rotation again.
- A rotation that ended otherwise isn't sent again every `alert_again_after`: it's left open, as HQ's call says.
- A held change's earlier alerts stay open while it's held, since the hold hasn't ended.
- The lock's alert is left to a person: it's on a book that ends when the lock is taken.

## Rules followed

- 4, 5, 6, 9, 12, 14, 15, 19, 26, 33, 36: don't apply. No work enters, moves, or is released, and no access, setting, or pin changes.
- 11, 28: nothing is added to the record, and no kind of entry or field is new (29).
- 21: a resolve is tried until it's taken, and one sent twice does no harm.
- 23: an alert names the secret and the work, never a value.
- 24: the exposure is told of until the new value is in use.
- 30: alert-hub's reply is checked as before.
- 35: the lane only alerts, so it runs under the stop. A step the stop holds closes nothing.
- Build qualities 1 and 2: one place resolves, and couldn't check never does.

## Standards followed

- Code Brain 3: log lines stay JSON on stdout.
- Code Brain 4, 5: no exception is newly swallowed, and nothing secret is logged.
- Infra Brain 2, 6, 591, 593: no secret, token, or migration is in the change.
