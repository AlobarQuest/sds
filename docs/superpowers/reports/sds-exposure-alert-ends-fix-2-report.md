Outcome: done

# An alert closes when its condition ends, and stays open while SDS hasn't looked

This covers the whole PR: how alerts end, and fix rounds 1 and 2. It replaces the tables of the two earlier reports.

## What it does now
- **An exposed secret's alert** is resolved once its rotation finished with the new value in use, read from the record. A rotation that ended any other way leaves it open.
- **Every other condition** is resolved by `AlertBook.now_open`, once a whole look no longer finds it. Couldn't check resolves nothing. An npm dependency that can't be checked holds its own alerts; one that can't be named holds its member's.
- **Update off (new):** the member isn't looked at, so none of its npm alerts resolve until Update is on and a look finds the dependency fine.
- **A missed backup (new):** the test showed it did resolve with no database ready. It now stays open until the last good backup is recent enough. Other backup alerts of a member with no missed night still end.

## Every key, and how its alert ends

| Key | Ends |
|---|---|
| `exposed_rotation_key` | Resolved, from the record; left open when the rotation ended any other way |
| `down_key` | Resolved by the app being back |
| Work: past its limit, refused, stopped, came to the Warden, stuck, waiting for the client, held | Resolved by the book; held, once the hold ends |
| `pass_key`, `reporter_key`, `stop_key`, `alarm_key`, `read_key`, `step_key` | Resolved by the book |
| `restart_key` | Resolved by the book once the app is read and its restarts are within their limit; its couldn't check once what couldn't be read is read |
| `backup_key` | Resolved by the book; a missed night only once a backup is good |
| `rotation_key`, `client_age_key` | Resolved by the book once the age is read |
| `report_key`, `vulnerability_key` | Resolved by the book once a look, with Update on, checks that dependency and finds it fine |
| `record_backup_key`, `credential_key` | Resolved by the book, once a backup is stored, or the check passes |
| `exposure_key` | Its couldn't check is resolved by the book |
| Work: expired, a launch left; `telling_key`, `ServerErrorAlerts`, `lock_key` | A person closes it |
| `path_key` | Never fires |

## What is read before a subject counts as looked at
- npm lane, the list: the npm members and the client's members.
- npm lane, a member: every dependency the registry can be asked about, with the stop clear throughout. **Fixed:** Update off, and a stop set and cleared within one run.
- Backup lane, the list: the members and the record of work. A member: its footprint's databases, and its backups. **Fixed:** a missed night with no database ready.
- Restart lane, the list: the members. **Fixed:** work that may be anyone's, once unread, is read again before its alert ends.
- Restart lane, a member: its app's health, and when it's down, its work and restarts. **Fixed:** an app last known to be down that the footprint no longer names, and unread work once the app is back.
- Exposed credentials' lane: every notice. Exposed rotations' lane: every rotation; each work's own report says it's over.
- Runner, a report's own subject (`_looked_whole`): a secret's age read; the credential's check passed; the record's backup stored; the rotation over.
- Runner, a lane that reported anything: the lane ran and read its lists, so its own raise is over. A None report that couldn't check stops this.
- Runner, a work: `stands` from the record; `said` after a step that ran, or an expiry read from the record; `step` after a step that didn't raise; `read` after its entries; `alarm` after the alarm's answer. The stop: after each ask. A pass: after it finished.

## Checks
- New tests at the alert's end: `known_vulnerabilities/test_update_off.py` (another member's alerts resolve in the same pass) and `not_looked_at/`. The tests of each gap failed before its fix.
- Changed to the new behavior: `test_with_update_off_no_dependency_is_read_or_reported` asserted that a member with Update off was looked at. No other test is changed or weakened by this round.
- `make check`, on this code merged with `main`: `all checks: failed: tests`. 25,048 tests collected, 25,047 passed; every other check passed. The one that failed, `test_the_clean_tree_is_passed`, runs the whole check again inside itself, and reached its 600-second limit on this shared machine. Run alone on the same tree, it passed in 330 seconds. The run before, on the tree before the merge, had the same one failure. So no single local run passed whole; CI's is the whole answer. Only this report changed after.
- `/code-review` (low): no findings. The risk check: `normal`.
- Not run: a real alert-hub.

## Concerns
- `test_the_clean_tree_is_passed` has little room under its limit when other work shares the machine.
- With Update off, a couldn't check of the member's npm reads also stays open, one on whether Update is on included, until a look with Update on, or a person closes it.
- A member that retires its databases or its app after a missed night, or while its app is down, keeps that alert until a person closes it.
- After a restart the book knows nothing, so a condition that ended before the first look stays open for a person, but for an app's and an exposure's.
- `docs/operations/exposed-secret.md` isn't mine to change; it could say that the alert resolves itself. No standard given covers alerts. No rule disagrees with CLAUDE.md.

## Calls
- A missed backup holds by the lane's own memory of the members it raised, so a member that never missed a night still has its other alerts end.
- A backup already under way that ends good resolves the missed night even with no database ready: the record shows it.
- While unread work is reported again for the restart lane, that lane's other alerts for the same subject wait, as they did before.

## Rules followed
- 4, 5, 6, 9, 12, 14, 15, 19, 26, 33, 36: don't apply. No work enters, moves, or is released, and no access, setting, or pin changes.
- 11, 28: nothing new is added to the record (nor under 29).
- 21: what isn't known stays raised, and a resolve is tried until it's taken.
- 23: an alert names the secret and the work, never a value.
- 24: the exposure is told of until the new value is in use.
- 30: a read that raises is couldn't check, named by its type.
- 35: a stop ends the npm run it's met in, also if it clears before the run ends.
- Build qualities 1 and 2: one place resolves, and what wasn't looked at never does.

## Standards followed
- Code Brain 3, 4, 5: logs stay JSON on stdout; no exception is newly swallowed; nothing secret is logged.
- Infra Brain 2, 6, 591, 593: no secret, token, or migration is in the change.
