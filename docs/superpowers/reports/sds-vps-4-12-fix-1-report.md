Outcome: done

# The readiness report and drafted footprint, with Migrations following npm's files

This holds the whole change: `sds-readiness`, described in `sds-vps-4-12-readiness-report-report.md`, and these.

## What was built

- **Migrations** isn't passed for an app with a migration command whose kind SDS can't serve. A missing or unusable lock file fails it, with the reason and what to do. One that couldn't be checked, such as a link out of the clone, makes it couldn't check. An Update that fails for another reason leaves it alone. The answer is the one the report's first lines are made from; no read was added.
- **`--address`** is refused in plain words when a part is over 63 characters or the whole is over 253, before anything is read.
- **A Dockerfile's `EXPOSE` line** is read in time that grows with its length alone.

## Checks

- `make check`, with `main` merged in: `all checks: passed`, exit 0, with the tests in four parts side by side; 24,223 tests collected, 24,223 passed, 0 recorded failures. The run before it, one test at a time, had one failure: `test_the_clean_tree_is_passed`, which runs the whole suite again, was stopped at its 600-second limit. Nothing but this line changed between the two or after.
- 9 new test cases, 7 of which failed before the code: the three lock files, workspaces, an Update that fails for another reason, a long part, a long host, the longest part allowed, and a line with 100,000 spaces.
- `/code-review` (medium): two findings, neither fixed: the first concern and the third call below. The risk check: `normal`.
- Not run: a real app's repository or a real address.

## Concerns

- **`sds-onboard`'s own check has the same gap.** `_migrations` in `readiness_checks.py` looks at the footprint alone, so it can pass Migrations for an app with no usable lock file. Not fixed: it isn't the same few lines. Update's items there mix the lock file with single dependencies, and a fix changes which features the client is shown.
- **`sds-onboard` has the same gap for a long host.** The footprint takes a part over 63 characters, and the HTTPS redirect's reader then raises `UnicodeError`. The outbound guard's `HOST` shape is the one place that would settle it for every caller; it's outside this work's files.
- No repository rule disagreed with a rule in the handoff.

## Calls

- Workspaces fail Migrations too: the report already says that such an app's updates and migrations can't be served.
- An app with no migration command keeps its answer: it has no migrations for a lock file to stop.
- When the manifest doesn't say whether there are migrations, Migrations stays couldn't check, even with no lock file. The report's first lines and Update name the lock file.
- The length limits are in `readiness_report.py`, where the address is first checked.

## Build qualities

1. One home: Migrations uses the answer about the app's kind that the report already had.
2. Couldn't check is never fine: an unread lock file is couldn't check, and no feature passes on it.
3. One job each: the clone, what's found, the draft, the checklist, and the command are separate files.
4. Contract: the draft is read back by `sds-onboard`'s own readers in the tests.
5. Tests: each behavior and its failure paths have one, and all ran.
6. Nothing dead: nothing was left unused.
7. Documents: `onboarding-readiness.md` says when Migrations doesn't pass.
8. Machine checks: `make check` covers it all.

## The repository's CLAUDE.md

- Code is in `src/sds/<area>/`, and tests in `tests/<area>/`; rule tests are named for their rule.
- Checks' answers are compared with `is`; no code reads an exception's text; nothing is suppressed.
- The words check passes. One exception was added, for a field the model names.
- Nothing new goes on the record, and there's no migration.

## Rules followed

- 4, 5, 6: no work enters or moves; this runs before there's an instance.
- 11, 28: nothing is recorded. The footprint made for the checks is never stored.
- 14, 15: the draft is the file the one onboarding process takes; no instance differs.
- 19: SDS reads the app's address; the app is given nothing of an instance's.
- 21: each request has a time limit, a long line no longer holds the command up, and a second run does no harm.
- 23: settings and secrets are given by name only, and a refused address is never repeated.
- 24: a settings file in the clone is named, with what to do. No credential is changed.
- 25: it reads the folder and address it's given, and writes two named files. It deletes nothing.
- 26: it holds no credential.
- 30: the app's files and the address, its length included, are checked before use.
- 33: the sample image is pinned by digest and the action by commit.
- 35: it acts on nothing, so there's nothing for the stop to hold.

## Standards followed

- Code Brain 3: the log is one JSON line on stdout; the two files are output for a person.
- Code Brain 4: each caught error becomes a refusal or couldn't check, with a comment saying so.
- Code Brain 5: no log line repeats an address, a path given, or an app's text.
- Infra Brain 2: no secret is committed; the sample `.dockerignore` leaves env files out.
- Infra Brain 3: no image has a `:latest` tag.
- Infra Brain 6: the sample Dockerfile runs no migration.
- Infra Brain 211: the branch is the clone's own default; the PR is to `main`.
- `STANDARDS.md`: small files with one job each, tests of behavior, and no suppression comment.

Outcome: done
