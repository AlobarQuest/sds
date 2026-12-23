Outcome: done

# Each time an app goes down notifies the Warden

This branch holds all of #341 (`7c50e7e1`) and `main` with #340, and this change. #341's own report is `sds-vps-2-6-down-apps-report.md`.

## Built
- **The lane** (`restart_lane.py`) gives an `AppBack` at the first look that finds an app up, after it was down or after the instance starts. Couldn't check gives none.
- **The runner** sends that as a resolved alert on the key the app's firing alert used, so the next time the app goes down is a new alert. An app that stays down is still one alert.
- **The count of restarts is gone from the key**, so each app has one. The lane still uses the count: when a restart brought the app back and it's down again before the lane's next look, it gives an `AppBack` before the `AppDown`.
- **The alert book** (`alert_book.py`) takes resolved alerts. One that isn't taken is tried in every pass until it is. Firing and resolved alerts on one key reach alert-hub in the order they were raised, so an app that goes down again before its resolve arrived still notifies, and an outage that ended before its alert arrived is still told.

## Checks
- **The tests** in `tests/instance/run/down_apps/` run the lane and the runner, with the sender's real body, over a made-up alert-hub that keeps which alerts are open. They cover each case in the handoff, and four more: a restart between two looks, a second outage before the resolve arrived, and one or two outages that ended before their alerts arrived.
- **The second-outage tests fail on `7c50e7e1`**, with house rule 4 on and off, and with the instance restarted between. In all, 9 of the 12 fail there. The other 3 hold there too: still down, couldn't check, and a restart between two looks.
- **`make check` on the final code: `all checks: passed`.** 23347 of 23347 tests passed, in four parts side by side. Only these results were added to this report after it.
- `/code-review`, low: one finding, fixed, with a test that failed before the fix. After several outages with alert-hub unreachable, a waiting alert could be sent twice and out of order.
- `code-standards risk`: `normal`.

## Concerns
- **One extra notification is possible after the instance starts:** when an app is down at the lane's first look, and a restart brought it back at any time before, the alert is resolved and raised again. The instance can't tell a new outage from the old one then, and twice is better than never.
- **One outage can still be missed:** if the instance ends with a resolve not taken, or while an app is down, and the app comes back and goes down again before the next instance's first look, and no restart did it, nothing shows that it came back. The alert is still open.
- How alert-hub treats a resolved alert is taken from what `sender.py` records of its source. I couldn't read that source here.
- An app whose footprint stops saying it deploys while its alert is open isn't resolved, since the lane no longer reads its health.
- The standards section doesn't cover alert keys or resolving an alert.
- The handoff and the prompt name different report files. This is the prompt's.

## My calls
- Each instance start sends one resolved alert for each app that's up. alert-hub ignores it when nothing is open.
- The order of sends is kept in the alert book, outside the files listed, since it already holds what alert-hub hasn't taken.
- `FIRING` and `RESOLVED` are named once, in `alert_hub/alert.py`.

## Rules followed
- 4, 5, 6: a restart still enters at Intake as a fact; no stage, order, or line changed.
- 9, 36: rollbacks and holds are untouched.
- 11, 28: nothing new goes in the record; what the lane and the book remember is in memory.
- 21: each outage notifies, and a resolve can be sent again without harm.
- 23, 24: the new message names the app and the member only; exposed credentials are untouched.
- 25: a resolve names one member's app, on its own key.
- 30: only a health reply that passed counts as back; alert-hub's reply is checked by the sender as before.
- 35: the stop still holds the lane, and sending an alert still isn't acting.

## Standards followed
- Code Brain 3: no new kind of log line; all are structured, on stdout.
- Code Brain 4: no new caught exception; a send that fails is logged and tried again.
- Code Brain 5: no secret, token, or request body is logged.
- Code Brain road `notifications`: the resolve goes through alert-hub.
- Infra Brain 591-593: no token anywhere.
- `STANDARDS.md`: one home for each fact, and no new suppressions.

Outcome: done
