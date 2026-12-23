Outcome: done
# The landlord's own state is copied off the server and restored: fix round 1

This holds all of #327, whose own report is `sds-vps-2-7-landlord-state-report.md`, and replaces it. `main` is merged in again.

## What I built

- **A secret's file that can't be looked at is logged** (`state_files.py`): the line `a secret's file can't be looked at` gives its path and the error's type, never the error's text. Its path is left out of the copy as before. A file that isn't there stays quiet, and a comment says why.
- **A test for the landlord's own credential** (`test_rule_23.py`): with the `[landlord]` table's `credential` under a record's name, or a hard link to it there, the copy holds neither the file nor its value.
- **Every `except` clause #327 adds, gone through.** Two more did none of the three, both in `state_copy.py`, and each now logs its reason:
  - the health's look at a buckets file it can't read, while a recent good copy still answers: `the landlord's bucket can't be read`;
  - a note of the last copy that can't be read, so the copy is made again: `the landlord's state is copied again`.
- The others hold: each logs, raises, or gives an answer. A file removed while the copy is made is named in `left out of the state's copy`, and no note is "no good copy yet" in the health answer.

## Checks

- `make check`, one whole run with `main` merged in: `all checks: passed`; 22,703 of 22,703 tests. An earlier run was terminated from outside before its tests began, cause unknown, and counts for nothing. After the whole run I changed only this report.
- The state copy's tests: 99 passed. The three tests of the new lines failed before the code changed.
- With the landlord's credential dropped from the excluded set, both cases of its test failed and nothing else did. I put it back, and they passed.
- `/code-review` (low): no findings. `code-standards risk`: `normal`.
- Nothing ran against a real R2, Coolify, or Docker.

## Concerns

- While the buckets file can't be read, its new line is written at each look at the landlord's health, not once.
- #327's own concerns stand, in its report.

## My calls

- The landlord's credential is a second case of the test that covers a client's, since the behavior is one.
- The two extra clauses log where they catch, since a passed result can hold no reason.

## Rules followed

- 5, 6, 9, 36: no stage, release, or rollback changes.
- 11, 28: the client's record isn't touched.
- 12: the landlord's own bucket and credential, never a client's.
- 14, 15: the same code and steps for every server.
- 18, 26: no ask reaches the copy, and nothing has new access.
- 19: no new path from an app.
- 20, 32: no new setting.
- 21: a note that can't be read makes the copy again, and now says so. Tested.
- 23: no secret in a copy or a log line, the landlord's own credential included. Tested.
- 25: what's deleted, and how it's named first, is unchanged.
- 30: the checks on what a restore reads are unchanged.
- 33: no image or dependency added.
- 35: the Warden's stop is unchanged.

## Standards followed

- Code Brain 3: JSON lines to stdout, by the landlord's own log.
- Code Brain 4: each caught exception is logged, raised again, or becomes an answer, with a comment that says why.
- Code Brain 5: the new lines hold a path, an error's type, or the landlord's own reason, never a value.
- Infra Brain 3: no image tag.
- Infra Brain 2, 591-593: no secret or token in a file.
- `STANDARDS.md`: no suppression comments. The repository's `CLAUDE.md` disagrees with no rule.
