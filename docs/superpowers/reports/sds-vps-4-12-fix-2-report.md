Outcome: done

# The app's kind, Update, and Migrations are judged by one answer about the lock file

This PR holds the whole change: `sds-readiness`, described in `sds-vps-4-12-readiness-report-report.md` and `sds-vps-4-12-fix-1-report.md`, and these.

## What was built

- **One answer about the lock file.** The app's kind, Update, and Migrations are judged by the same read of it, with the same dependencies' names. A lock file with no entry for a direct dependency fails all three, with that reason. Update and Migrations say to run npm install and commit the lock file.
- **One dependency SDS can't update** still fails Update alone: its version is of another form in the manifest or in the lock file. An app with no dependencies and a good lock file is served.
- **A long host name is refused by `sds-onboard`** in plain words: over 253 characters, or over 63 in a part between dots. It's refused as the file is read, before anything is asked or recorded. `--address` uses the same check, `host_length.py`.
- **The two earlier reports** describe the behavior as it is now.

## Checks

- The whole check, with `main` merged in: `all checks: passed`, exit 0; 24,545 tests collected, 24,545 passed, 0 recorded failures. It was run by the commands CI uses (`check-part` for each of four parts, `check-others`, `check-combined`), with part 4 after the rest. Only this line changed after it.
- Two runs of `make check` as one command, with four parts at once, failed before that. In both, part 4 was killed when the machine ran out of memory, and the test that runs the whole suite again passed its 600-second limit. The first also found a listed word in a new test, since fixed; in the second, one more test that runs `make check` failed, with its types check unanswered. Both tests passed in the run above.
- 13 new test cases, 10 of which failed before the code: a dependency not locked, no dependencies, a version locked in another form, hosts too long in each of the file's two places, the longest host allowed, a correction with a long host, and the command's own refusal.
- `/code-review` (medium) of this round: no fault in the change. Of four findings, two led to clearer words in a page and a report, one is the last call below, and one is outside this change and was given to HQ. The risk check: `normal`.
- Not run: a real app's repository or a real address.

## Concerns

- No repository rule disagreed with a rule in the handoff, and no concern lacked a standard.

## Calls

- The names asked of the lock file are those Update asks: a dependency whose version SDS can't update isn't among them, since npm may lock it in another form.
- A version locked in another form isn't a lock file SDS can't use: it's about one dependency, so it stays Update's alone.
- The length is checked as the file is read, not where a stored footprint is, so an entry on the record is still read.
- Only a missing entry has the npm install advice of its own. Other reasons a lock file can't be used keep the advice they had.

## Rules followed

- 4, 5, 6: no work enters or moves; both commands run outside the flow.
- 11, 28: nothing new is recorded, and a refused file adds nothing.
- 14, 15: the one onboarding process checks its file the same way in every instance.
- 19: nothing of an instance's is given to an app.
- 21: a refused file changes nothing, so running it again is safe.
- 23: a refusal repeats no host, and no reason repeats a file's text.
- 24: no credential is touched.
- 25: nothing is deleted, and each command acts on what it was given alone.
- 26: no access is added.
- 30: a host's length is checked before use; its tests are in `test_rule_30.py`.
- 33: nothing that's pinned changed.
- 35: neither check acts on anything, so there's nothing for the stop to hold.

## Standards followed

- Code Brain 3: the refusal is one JSON log line on stdout; the checklist is output for a person.
- Code Brain 4: no exception is caught anew.
- Code Brain 5: no log line holds a host, a path given, or an app's text.
- Infra Brain 2: no secret is committed.
- Infra Brain 3, 6: the samples have no `:latest` tag and run no migration at build time.
- Infra Brain 211: the PR is to `main`.
- `STANDARDS.md`: one home for each fact, tests of behavior, and no suppression comment.

Outcome: done
