Outcome: done

# An alert arrives, once for each open condition

## What I built

- **Tried until it arrives.** `AlertBook` (`src/sds/instance/alert_book.py`) stands in front of the runner's sender. An alert alert-hub didn't take, or isn't known to have taken, is tried once in every pass, even when its condition has closed. A server error's alert that wasn't taken joins it. One refused as it's written goes in fixed words on the same key.
- **After a restart** the book is empty and every condition still open is found again and sent.
- **Sent again only after a set time**, the new setting `alert_again_after`: 60 to 86400 seconds, 21600 (6 hours) by default. A new condition, and one that closed and opened again, even within one pass, is sent at once.
- **The stop.** A stop file that's missing, can't be read, or holds anything but `clear` or `stop` raises its own alert, and still stops everything that acts. The client's secrets' ages lane, which only alerts, runs under any stop; every other lane is held.
- **The path to alert-hub** is checked at the first pass, by a resolved alert on a key that never fires, and at each pass until something is taken. `/health/alerts` gives working (200), failing, or couldn't check (503). `/health/live` and `/health/ready` don't change, so the instance still starts and serves.
- **Own keys.** Each lane's failure is keyed and named by its lane. Couldn't check, a refusal, and what the lane itself raises have separate keys. A work the alarm couldn't check is an alert.

## Faults on `main`

Ten new tests failed on `main` first. Two faults had no failing test there: the expired work's alert is already tried again, by #314 (`one_runner/test_rule_21.py`), and two works past their limit already gave two alerts, but no test held it. Both now have tests.

## Checks

- `make check` here: `all checks: passed` (21,888 tests collected, 21,888 passed), before this report was added; the words and secrets checks were run again with it.
- CI: its result is in the PR's description only.
- `code-standards risk`: normal. `/code-review` (medium): six findings, all fixed, five with a test.

## Concerns

- **One-time failures and a restart.** What was sent is held in memory. If alert-hub is down and the process ends too, the alert for something that happened once (a server error, a step that raised once) is lost, and only its log line stays. An npm read that couldn't check is raised again at its next read, up to `npm_read_every` later. Keeping these needs a table, so a migration, which I didn't add.
- **alert-hub tells no one about a repeat.** SDS never sends `resolved`, so to alert-hub a condition sent again, or reopened, is a repeat of an open alert, unless a person closed it there. SDS sends it; whether the Warden is notified again is alert-hub's rule. Sending `resolved` when a condition closes would fix that, and needs HQ's decision.
- **Keys changed** for lanes and some reports, so an alert open under an old key stays open until a person closes it.
- **While a second container waits for the lock**, `/health/alerts` says couldn't check, and a server error's alert it couldn't send waits until it holds the lock.
- **For a later piece:** add `alert_again_after` to `deploy/server/server.example.toml`. The deploy kit has its own copy of the text `stop`; its home is now `wardens_stop.STOP`.

## My calls

- Kept in memory, not in the record or a table: the handoff lets it be outside the record, and sending twice is accepted.
- `src/sds/intake/` isn't mine. Four lanes there (npm, restart, backup, exposure) gained one field, `looked`, since "nothing to report" and "not due" were the same answer, and a closed condition couldn't be told from one not looked at. Their reports don't change.
- The exposed credentials' lane is held under a stop, its alert included, since its telling is an entry in the record. It tells once the stop is lifted.
- Any stop text but `clear` or `stop` is unreadable, so a misspelled `clear` is alerted.
- A runner waiting for the lock sends one alert only, that it can't take it; no one else could. It sends no work's or lane's alert.
- Alert health has its own path, so a hosting check on ready never takes down an instance whose alerts fail.

## Rules followed

- 5, 6, 9, 36: no stage, line, rollback, or hold changes.
- 11, 28: no entry is added for an alert, and none is changed.
- 14, 20, 32: one setting for every instance, checked at the start, in a range the code sets.
- 15, 33: nothing changes in how an instance is created or pinned.
- 19, 26: no new access; the web part gets the book's answer and a way to hand it an alert.
- 21: the piece itself; a repeated send is safe, since the key is the same.
- 23: messages name an error by its type; health gives fixed words.
- 25: only alerts are sent, to alert-hub's one path.
- 30: alert-hub's reply is still checked by its module; the stop file's text is matched exactly.
- 35: nothing new but alerts starts under a stop, and a call or a lane's run already under way finishes; an unreadable one still stops all acting.

## Standards followed

- Code Brain 3: JSON lines on stdout through structlog.
- Code Brain 4: each caught exception is logged or raised on, with its reason in a comment.
- Code Brain 5: no secret, token, or body is logged; a refusal's reason is the sender's scrubbed one.
- Infra Brain 3, 6: no image or migration changes.
- Infra Brain 2, 591-593: no secret in a tracked file; tests use made-up values.
- STANDARDS.md and CLAUDE.md: no suppression comment, and no disagreement with a rule found.
