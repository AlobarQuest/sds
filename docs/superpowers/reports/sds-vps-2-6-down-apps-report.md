Outcome: done

# A down app is always reported, and one bad entry affects only its own member

Both behaviours were confirmed missing on `main` (2626dc6) first: six tests of them failed there, three for the report and one each for another member's restart, backup, and update.

## Built
- **Always reported** (`restart_lane.py`): an app that fails every try raises the new critical alert "A member's app is down", which says what SDS does about it. It's raised with house rule 4 off, zero attempts, a restart open, the limit reached, or the record unreadable. The key counts the restarts that brought the app back, so each time down is one alert.
- **One meaning of "acting"** (`orchestrator/under_way.py`): asked for, not settled, and within the asking stage's time limit, counted from the ask. The lane and `beside_a_restart.py` both use it.
- **The conveyor:** work waits only for acting work, and acting work never waits there, so two works can't wait on each other. A deploy past its bound, or one the Warden retries, waits for a restart that began meanwhile. A rollback's deploy waits until an acting restart has read the app.
- **One unreadable work** (`work_list.py`): the record gives a work's opening entry alone, which says whose it is. The three lanes, the waits at Release, and held updates hold back that member only, and the lanes' reports name the work. When nobody can say whose it is, the lanes go on and report it; held updates and releases stay held for everyone.

## Checks
- **`make check` on the final code, merged with `main`: `all checks: failed: tests`.** 23272 of 23273 tests passed, and every other check passed. The one failure was `test_the_clean_tree_is_passed`, which runs `make check` again on a copy; there, one case in `tests/record/test_rule_29.py` answered "the database is in use".
- That case's test and code are `main`'s, unchanged here, and its file then passed three times out of three. `test_make_check.py` and `test_secret_files_check.py` then passed alone, 213 of 213, and that includes the same `make check` on a copy of the whole final tree.
- Three earlier full runs failed too. The first found two tests my change had to update: `tests/record/reading/test_rule_28.py` and the end-to-end update; both pass now. The other failures were in `test_make_check.py` (a 600-second limit, Pyright past its limit or ended with no report) and one timing ratio in `test_secret_files_check.py`. They came and went on a busy shared machine; I didn't prove load was the cause of each.
- `/code-review`: six findings. Two fixed; three are under Concerns, and one under My calls. `code-standards risk`: `normal`, on the first version.

## Concerns
- **Under the Warden's stop the lane doesn't run, as before,** so an app that goes down then is reported once the stop is lifted. I left it, since it changes what the stop holds.
- **Two rotations of one secret are possible in one case:** the open rotation's own first entry can't be read, so the lane goes on, as the handoff says for work that may be anyone's.
- SDS never tells alert-hub that an alert is over, for this or any other alert. A second outage that no restart ended is sent again on the same key; whether alert-hub notifies afresh is alert-hub's.
- `identity_and_secrets/put_back.py` and `intake/exposure.py` still read every work and stop at one that can't be read. The first isn't mine; the second is outside the handoff.
- House rule 4's text still says "down by design, plan, or decision". It's the model's, so I left it.
- The standards section doesn't cover alert keys.
- `tests/record/test_rule_29.py` can find its database still in use, and the timing ratio in `test_secret_files_check.py` can land just over its limit. Both are `main`'s and can fail a change that didn't touch them.

## My calls
- A deploy acts from its work's first ask at Release, not only from the deploy's own ask: nothing would stop a restart in the middle of a migration otherwise.
- A deploy settles at Release's line; a rollback settles when the app is back and the work is held.
- A restart no longer waits for the default branch to follow a rollback, since it starts the commit the app is pinned to. Other releases still do, for longer than the bound.
- Closed or cancelled work acts only while its ask has no reply.
- An unreadable work of the member holds back its restart, backup, and releases whatever its kind, but not its rollback, which brings the app back.
- Only an entry that can't be read counts as one bad work. A database that doesn't answer is still couldn't check for everyone.
- `restart_lane.py` now reads the health of members with house rule 4 off, and with zero attempts.
- Files outside the list: `runner.py`, `runner_alerts.py`, `alert_keys.py`, `wiring.py`, `outside.py`, `acting.py`, and one small helper each in `release/restart.py` and `watch_and_report/revert.py`.

## Rules followed
- 4: a restart still enters at Intake as a fact; a report alone starts no work.
- 5, 6: no stage, order, or line changed.
- 9: a rollback is still asked as before; it waits only for a restart's ask to land.
- 11, 28: the same actors add the same entries; no new kind of entry or field.
- 21: every wait is bounded and under a stage's limit, and no unreadable work is skipped silently.
- 23: alerts and logs name works, members, and apps, and an error only by its type.
- 24: rotation still starts by itself; one unreadable rotation holds back its own secret.
- 25: a restart still acts on the one app its version names.
- 30: a health reply that isn't one of the three answers is never "down".
- 35: the stop still holds the lane, with a test.
- 36: a hold is never taken as lifted because a work can't be read.

## Standards followed
- Code Brain 3: the one new log line is structured, on stdout.
- Code Brain 4: each caught exception is logged or reported, with a comment saying why.
- Code Brain 5: no secret, reply, or row's text is logged.
- Infra Brain 591-593: no token anywhere.
- `STANDARDS.md`: one home for each fact, small modules, no new suppressions.
