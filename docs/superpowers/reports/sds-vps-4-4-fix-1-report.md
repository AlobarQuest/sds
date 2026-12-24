Outcome: done

# Every known vulnerability SDS doesn't fix is told with its seriousness

## What was built

This change holds all of the first round, in `sds-vps-4-4-indirect-vulnerabilities-report.md`, and this round.

First round:

- Every dependency a member's lock file installs is read and asked about in npm's advisory data, in batches, nested
  copies and aliases included. A linked one is skipped by name.
- A vulnerable dependency the member doesn't name itself starts no work. The Warden gets the warning
  `A member's dependency has a known vulnerability`, with its name, version, and seriousness.
- A look counts as whole only when npm answered for everything asked, so a failed batch clears no alert.

This round:

- A vulnerable dependency the member names itself, with no published fix, still starts its work, which stops at
  Propose. The Warden now gets the warning too, with its seriousness (`_direct` in `intake/npm_vulnerabilities.py`).
- The warning says why SDS doesn't fix it: `No fixed version is published.`, or `SDS starts no work for it.`
- A published fix whose work starts still gives no such warning.
- The docstrings, the table in `docs/operations/server-run.md`, and the first round's report say the same.

## Checks

- `make check`: `all checks: passed`, exit 0, on the code as pushed: 23850 tests, all passed, 44 rules with tests, 0
  recorded failures, 2190 Python files typed. Only this line of the report was filled in after it.
- The new tests were run before the code: both that go through the runner failed, and so did the reporter's. They pass
  with it. They hold the name, version, and `critical` in the alert, one alert and one work after a second look before
  its time, no alert when a fix is published, and an indirect one told as before.
- `/code-review`, low: no finding. The risk check: `normal`, so no vendor review.
- Nothing was run against the real npm registry; the tests use made-up replies.

## Concerns

- One vulnerability with no fix can give two alerts: the stopped work, and this warning. That's as the handoff says.
- npm documents no limit for the advisory request, so 250 dependencies and 64 KiB a batch are SDS's own.
- The names of all a member's locked dependencies go to the public registry, private ones included, as `npm audit`
  sends them.
- SDS doesn't resolve the warning when the vulnerability is gone; it's only not sent again. The Warden closes it.

## My calls

- `KnownVulnerability` has a new field, `no_fix_published`, so the runner picks the words without reading any text. It's
  in memory only, and not in the record.
- When no fix is published and Intake doesn't store the fact, or the stop comes first, the warning still says that no
  fixed version is published, since that's what was read.
- Four tests expected one report where there are now two. Each now checks the second as well: two of the reporter's,
  house rule 7's with no fix, and the runner's.

## Rules followed

- 4: work still enters only through the "something happened" door.
- 5, 6: no stage is changed, and an alert is no work.
- 11, 28: facts still name the npm registry module, and the record has no new entry, field, or kind.
- 21: a second look before its time sends no second warning and starts no second work. Tested.
- 23, 24: no secret is touched, sent, or logged.
- 25: only a dependency the member names itself starts work.
- 30: seriousness and versions come from the already checked reply; nothing new is read from outside.
- 35: the stop is still asked before each batch, each fix's read, and each fact.

## Standards followed

- Code Brain 3: logs go through the same structured logger to stdout.
- Code Brain 4: the caught read error still becomes couldn't check, with a comment that says so.
- Code Brain 5: no secret, token, or body is logged.
- Notifications road: the key is unchanged: member, dependency, and version, with no time or counter.
- Code standards: no new suppression comment.
