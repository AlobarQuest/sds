Outcome: done

# Known vulnerabilities in indirect dependencies are reported

## What was built

- Every dependency a member's lock file installs is read, nested copies and aliases included, each name and version
  once (`modules/github/installed.py`). A linked one is skipped by name, and an entry with no usable version is named.
- npm's advisory data is asked in batches of at most 250 dependencies and 64 KiB. A batch that fails makes each of its
  dependencies couldn't check; one bad entry in a reply does so for its own dependency alone.
- Seriousness is the advisory's `severity`, the field npm's documentation names for this reply. A value other than
  `info`, `low`, `moderate`, `high`, or `critical`, or none, is told as unknown.
- A direct dependency with a fix starts work as before. Any vulnerable one that no work starts for is the warning
  `A member's dependency has a known vulnerability`, keyed by member, dependency, and version.
- A look counts as whole only when npm answered for everything asked, so a failed batch clears no alert.
- `docs/operations/server-run.md` has a section on all this. What readiness reads is unchanged.

## Checks

- `make check`: `all checks: passed`, exit 0, on the code as pushed: 23849 tests, all passed, 44 rules with tests, 0
  recorded failures, 2190 Python files typed. Only this line of the report was filled in after it.
- Two tests written against `main` failed there: a nested dependency wasn't read, and one linked dependency left the
  whole member unread. The rest of the new tests were first run with the new code in place, not before it.
- `/code-review`, low: no finding. The risk check: `normal`, so no vendor review.
- Nothing was run against the real npm registry; the tests use made-up replies.

## Concerns

- npm documents no limit for the advisory request, so 250 and 64 KiB are SDS's own.
- The names of all a member's locked dependencies now go to the public registry, private ones included, as `npm audit`
  sends them. Before, only the direct ones went.
- A first look at a member with many vulnerable dependencies raises that many alerts, one for each name and version.
- An alert isn't resolved in alert-hub when the vulnerability is gone; it's only not sent again. The Warden closes it.
- Scratch files of this work are left under `/var/tmp`, in names that start with `w709`: deleting them was denied.

## My calls

- A direct dependency with no published fix gets no second alert: its work stops at Propose, which is already a
  critical alert. A test holds that.
- A direct one SDS can't move to its fix, or whose fix couldn't be read, is told both ways: why, and the vulnerability.
- Indirect dependencies that couldn't be checked are named in one report for the member, not one alert each.
- A direct dependency installed by an alias is checked under its real name, and is told as not looked at for a newer
  release.
- With several advisories, the most serious known level is told, and that another is unknown.
- `npm_updates.py` was split: `npm_vulnerabilities.py` holds the look, and `npm_reports.py` what's reported.
- Tests that used the single-dependency advisory read were moved to the batch read and the fix's read. One that
  expected a single report for a fix SDS can't make now expects the refusal and the warning.

## Rules followed

- 4: work still enters only through the "something happened" door.
- 5, 6: no stage is changed, and an alert is no work.
- 11, 28: facts still name the npm registry module, and the record is only added to, with no new field or kind.
- 21: a failed read is told and clears nothing; the same vulnerability has the same key and starts its work once. Tested.
- 23: no credential is sent to npm, and reasons are fixed words. 24: no secret is touched.
- 25: only a dependency the member names itself starts work, and a request names only what it asks about. Tested.
- 30: names, versions, and each part of npm's reply are checked before use, and never repeated when bad. Tested.
- 35: the stop is asked before each batch, each fix's read, and each fact.

## Standards followed

- Code Brain 3: logs go through the same structured logger to stdout.
- Code Brain 4: each caught exception becomes couldn't check or a count, with a comment that says so.
- Code Brain 5: no secret, token, or body is logged.
- Notifications road: the key is made of the member, dependency, and version, with no time or counter.
- Code standards: no new suppression comment.
