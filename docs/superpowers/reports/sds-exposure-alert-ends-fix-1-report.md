Outcome: done

# An alert closes when its condition ends, and stays open while SDS can't check it

This covers the whole PR: the alerts' endings, and fix round 1, on npm dependencies that can't be checked. It replaces `sds-exposure-alert-ends-report.md`'s table.

## What it does now

- **An exposed secret's alert is resolved** once its rotation finished with the new value in use, read from the record, so a restart changes nothing. A rotation that ended any other way leaves it open.
- **One mechanism for the rest.** `AlertBook.now_open` sends the resolved alert for a condition a whole look no longer finds, until alert-hub takes it.
- **Couldn't check resolves nothing.** A subject with a report that couldn't check isn't looked at whole, and neither is any when the unread work may be anyone's.
- **An npm dependency that can't be checked holds only its own alerts.** That's one with no version, a linked one, an aliased one, and one whose version isn't a version. Each report names them (`NpmReport.unchecked`), and the runner tells the book to leave their alerts as they were. The member's other alerts still resolve. Once a look can check the dependency and it's fine, its alert resolves.
- **An entry that can't be named** holds every npm alert of its member, since it may be any of them. So does a registry that didn't answer, as before.

## Every key, and how its alert ends

| Key | Ends |
|---|---|
| `exposed_rotation_key` | Resolved, from the record; left open when the rotation ended any other way |
| `down_key` | Resolved by the app being back |
| Work: past its limit, refused, stopped, came to the Warden, stuck, waiting for the client | Resolved by the book |
| Work: held | Resolved by the book once the hold ends, each time it was raised |
| Work: expired, a launch left | A person closes it: it happened once |
| `pass_key`, `reporter_key`, `stop_key`, `alarm_key`, `read_key`, `step_key` | Resolved by the book |
| `restart_key`, `backup_key`, `rotation_key`, `client_age_key` | Resolved by the book |
| `report_key`, `vulnerability_key` | Resolved by the book once a look checks that dependency and finds it fine; held while it can't be checked, or while the member has an entry that can't be named |
| `record_backup_key`, `credential_key` | Resolved by the book, once a backup is stored, or the check passes |
| `exposure_key` | Its couldn't check is resolved by the book |
| `telling_key`, `ServerErrorAlerts`, `lock_key` | A person closes it |
| `path_key` | Never fires |

## Checks

- `test_what_cant_be_checked.py` runs from the lock file's read to what alert-hub gets. Before the change all 11 of its tests failed, each on a resolve sent. All pass now: every case for a vulnerability and for a newer release that can't be proposed, held over two looks, with another dependency's alert resolved beside it.
- `make check`, on this code merged with `main`: `all checks: passed`, 24,789 tests collected and 24,789 passed. The full run before it failed on one test, whose spy on `now_open` took a fixed list of arguments. The spy now passes on every argument, and what it asserts is unchanged. Only this report changed after.
- `/code-review` (low): no findings. The risk check: `normal`.
- Not run: a real alert-hub. No test is weakened; two npm tests gained an assertion.

## Concerns

- A member with an entry that can't be named keeps every npm alert open for as long as the entry is there.
- After a restart the book knows nothing. A condition other than an app's or an exposure's that ended before the new process first looked stays open until a person closes it.
- An exposure whose rotation was closed stays open even when a later rotation of the same secret succeeds.
- Turning Update off for a member resolves its npm alerts, those of dependencies that can't be checked included. The same goes for a missed backup when no database of the member's is ready.
- `docs/operations/exposed-secret.md` isn't mine to change. It could say that the alert resolves itself, and that a closed rotation leaves it open.
- No standard given covers alerts. No rule disagrees with the repository's CLAUDE.md.

## Calls

- Held by dependency, not by member: it took little code.
- `src/sds/modules/github/installed.py` changed by one line, though the handoff doesn't list it: an alias with no version is named by what it installs too, since its alert is under that name.
- An alert of a held dependency is held by name, whatever its version: the version now installed isn't known.
- The runner keeps which dependency each npm alert is about in memory only. Nothing new is recorded.
- "In use" means finished, with the module's own done reply to the switch: a reply a person gave doesn't count.
- A held change's earlier alerts stay open while it's held. The lock's alert is left to a person.

## Rules followed

- 4, 5, 6, 9, 12, 14, 15, 19, 26, 33, 36: don't apply. No work enters, moves, or is released, and no access, setting, or pin changes.
- 11, 28: nothing is added to the record, and no kind of entry or field in it is new (29).
- 21: a resolve is tried until it's taken, and what isn't known stays raised.
- 23: an alert names the secret and the work, never a value.
- 24: the exposure is told of until the new value is in use.
- 30: names from the lock file are checked before they're used, and one that isn't npm's is never repeated.
- 35: the alerting lanes run under the stop. A step the stop holds closes nothing.
- Build qualities 1 and 2: one place resolves, and couldn't check never does.

## Standards followed

- Code Brain 3: log lines stay JSON on stdout.
- Code Brain 4, 5: no exception is newly swallowed, and nothing secret is logged.
- Infra Brain 2, 6, 591, 593: no secret, token, or migration is in the change.

Outcome: done
