Outcome: done

# The landlord's creates and damaged records affect only their own client

## What I built
- **Creates:** a create waits for its own client's lock first, holding nothing. It then takes the lock all creates share, only to look at the name again and record the create. Coolify is asked with that lock given up.
- **Damaged records in `created/`:** a new record's file is named `<client>.<resource>.json`. A damaged one is couldn't check for that client alone, and its name stays held. It's couldn't check for everyone when the file's name gives no client, the record names another client, or two files hold one name.
- **Expired launches:** one whose record is damaged is removed once its container passes the reaper's check. The damaged record is logged and replaced by one that says the launch ended, so it's never started again. A container that only has the landlord's label is left and logged.
- **Read-outs:** paths' names and links' targets count against the cap on bytes, in both reads. Changed paths count against the cap on what's read out.

## Checks
- `make check`, with `main` merged in: `all checks: passed`, 22,788 tests. Only this report changed after it. The run before it on the same commit failed one test, `test_the_clean_tree_is_passed`, whose nested `make check` passed its own 600-second limit while other full checks ran on the host.
- The new tests ran on `main`'s code, with a stand-in for one new function's name: 19 failed, at least one for each of the four items. The rest guard behavior that already held.
- The test that a slow create holds up no other client was added later. It fails when one lock is held across the whole create.
- `code-standards risk`: normal. `/code-review`: 2 findings, both fixed: the shared lock was held while Coolify was asked, and the runbook didn't cover going back a version. It didn't run again on the fixes.
- Docker, Coolify, and GitHub are fakes in every test.

## Concerns
- **Records written before this change** keep their old file names, so a damaged one is still couldn't check for everyone.
- **Going back a version:** an earlier landlord can't read the new file names, and answers couldn't check until they're renamed. `docs/operations/landlord-backups.md` says how.
- **A list edited by hand while a record is damaged** is couldn't check for everyone, since the record may hold what the new list gives. `change_list` refuses it too. Either way the landlord isn't ready until the record is mended.
- A container with only the landlord's label is logged on each pass, every 30 seconds, as one with no readable expiry already was.

## Files outside my list
- `src/sds/landlord/created.py` and `client_list.py`, where the records are read and a client is refused. The handoff names neither as mine or another's.
- `docs/operations/landlord-backups.md`, for the file names. 
- `src/sds/landlord/state_files.py`, named as not mine: `main` gained the nightly copy of the landlord's state, which picks files by name and would have left out records under the new names. It's a change to one check, with that folder's tests.

## My calls
- The client goes in the file's name, as restarts and backups do, since damage to the content leaves the name.
- Old files aren't renamed: a rename could race with a read.
- The shared lock covers only the claim of a name, because a create waiting for it holds its client's lock, which that client's starts and migrations need.
- A name being created is refused to another client at once, instead of after a wait.

## Rules followed
- 5, 6: no stage changes.
- 11: a record still names its client, now in its file's name too.
- 18: a damaged record's name stays held, and its client alone is refused. Tests are in `creates/test_own_client_only.py`, beside `creates/test_rule_18.py`.
- 21: one client's wait, slow create, or damaged record no longer holds up another's work; an expired launch is always tried. Tests are in `isolation/test_rule_21.py` and `creates/test_own_client_only.py`.
- 23: log lines hold names and reasons, never a record's content.
- 25: the reaper removes only what passes its own check, and names it in the log first; `isolation/test_rule_21.py`.
- 28: the record isn't touched; these files are the landlord's own journal.
- 30: a record's file name, shape, and client are checked before use, and a read-out counts names before content.
- 34, 35, 37: not touched.

## Standards followed
- Code Brain 3: new log lines use the landlord's JSON log on stdout.
- Code Brain 4: each caught error is raised again, reported, or logged, with a comment that says why.
- Code Brain 5: nothing logged holds a secret or a body.
- Infra Brain 3, 2, 591-593: no image, secret, or token is added.
- `STANDARDS.md`: no suppression comment is added.

Outcome: done
