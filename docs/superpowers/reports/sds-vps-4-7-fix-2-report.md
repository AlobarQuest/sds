Outcome: done

# Each telling of an exposed credential is an alert of its own

## What was built

- For an exposed credential SDS can't rotate, each telling to the Warden is an alert of its own, so alert-hub
  notifies the Warden each time. The first telling's key is the notice's. Each one after it ends in the
  raised-again segment, from the telling's own number in the record (`alert_keys.telling_key`).
- A telling tried again, because its send failed or because it was sent and not kept, has the same key.
- The interval, who is told, the record's entries, and the couldn't-check alert's key are as they were. There's no
  new field, kind of entry, or value in the record.
- The runner's memory of alerts (`alert_book.py`) needed no change: the lane sends a telling past it, and a test
  holds that no telling is in it. A telling not taken is kept nowhere, so the lane's next run sends it.
- `exposed-secret.md` says that the Warden closes each telling's alert. `release-of-sds.md` says how to find each
  rotation's secret and state before going back, which ones haven't finished, and what to do about a stuck one.

## Checks

- `make check`: `all checks: passed`, exit 0, on the code as pushed: 23747 tests, 44 rules with tests, 0 recorded
  failures, 2179 Python files typed. Only this section of the report was filled in after it.
- The new tests, in `tests/instance/run/exposure_tellings/`, were run before the code: each that rests on the new
  keys failed, and all pass with it.
- `/code-review`, low: no finding. The risk check: `normal`, so no vendor review.

## Concerns

- SDS resolves no telling's alert, so after the mark the Warden still closes each one by hand. The page says so.
- A stuck rotation can be ended only by a retry or a close, and no page or command sends either yet. So one stuck
  rotation of the record's password blocks the way back. Both pages point to this.

## My calls

- `raise_exposure` raises `ValueError` for a report with no number: only a telling has one, and the lane sends no other.
- The way back also names the two cases where a rotation has ended though `finished` stays `false`, and counts a work
  that couldn't be read as not finished, since `beside_a_rotation.py` does both.
- `alert.py`'s docstring now names exposures beside held changes as what uses the raised-again segment.
- The one test that asserted a single key now asserts the two keys.

## Rules followed

- 1, 2, 7, 8, 31: a telling approves and changes nothing; no approval or directive is touched.
- 4, 5, 6: a notice stays outside the flow, as before; no stage is touched.
- 9, 10, 16, 27, 34, 36, 37: no change to Make, Verify, Release, rollback, or a model's budget.
- 11, 28: the instance is still named as who told, and the record is only added to.
- 12, 14, 15, 18, 19, 26, 33: no change to secrets held, settings, access, or what's pinned.
- 21: a retry of a telling has the same key; tests cover a failed send, one not kept, and a restart.
- 23: an alert names the secret by the store's name, never its value.
- 24: the Warden is told at once and at each interval, each time by an alert that notifies; tested for a client's
  secret and each of `WARDENS_SECRETS`.
- 25: no module's act changes.
- 30: the sender still checks each key before it's sent.
- 35: a telling still acts on nothing, so it's told under the stop, as before.

## Standards followed

- Code Brain 3: logs go through the same structured logger to stdout.
- Code Brain 4: no exception is newly caught.
- Code Brain 5: no secret, token, or body is logged.
- Infra Brain 591-593: no token is in any file here.
- Infra Brain 1032: an exposure is raised until it's marked rotated. Its registry doesn't apply to SDS.
- Code standards: one home for the key, no suppression comments.
