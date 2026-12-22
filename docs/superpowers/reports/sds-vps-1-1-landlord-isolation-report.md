Outcome: done

# Landlord: one client's launch can't stop the landlord for others

Each fault was confirmed at `bf7b4b9` by a failing test before its fix. None was already gone.

## Built
- **Ignore patterns** (`ignore_pattern.py`, new; `ignored.py`): matching takes time linear in the pattern and the path. A pattern that can't be read is couldn't check, with a reason that never quotes the file.
- **Share** (`created.py`): counts only containers whose label and name both pass `launches.is_the_landlords`, the one check the reaper uses too. A limit's label that isn't a whole number is couldn't check for that client alone.
- **Read-out** (`launch_read.py`): caps on total bytes, entries, and time. An entry is counted by its declared size before its content is read, and time is checked at every read of the stream.
- **Reaper** (`reaper.py`, `left_images.py`): goes on past a container or network it can't remove, a record it can't read, and a taken lock. Each is logged by name and tried again on the next pass.
- **Journal** (`journal.py`): the file is flushed before the rename, and its folder after it.
- **Docker fake**: refuses to remove a network with a container attached.

New tests are in `tests/landlord/isolation/`. The share, read-out, pattern, and reaper tests show client-b answered, or its launch reaped, while client-a's launch misbehaves.

## Checks
- `make check`: no single run in the worktree ended green, because other workers loaded the machine. Two runs were stopped by a signal from outside. The last passed every check but `types`, where pyright ran past its 120 s limit, and one test of 20,660, `test_the_clean_tree_is_passed`, for the same reason. Rerun alone on the same commit, both passed, and that test is a whole green `make check` over a copy of the tree. CI runs it again on the PR.
- The pattern matcher against real `git check-ignore`, on random patterns: about 190,000 cases differed only for an escaped slash, since fixed. About 30,000 cases after the fix: 2 differ, both `**\/**`.
- A read-out of 100,000 files (244 MiB) took 5.5 s, and 24.5 s on a busy machine.
- `/code-review` (medium): 5 findings. Three fixed (parent folder flush, tar entries kept in memory, time inside skipped content); two are under My calls. `code-standards risk`: `normal`.

## Concerns
- **Before the next landlord deploy, set three new variables in Coolify:** `SDS_LANDLORD_READ_MIB`, `SDS_LANDLORD_READ_ENTRIES`, and `SDS_LANDLORD_READ_SECONDS`. The compose file requires every setting, so it won't start without them. The runbook's table has the values.
- `create_asks.py` takes the lock all creates share before the client's own lock, so one client's slow start can hold up every client's creates. Left alone as outside this handoff; swapping the two locks looks like the fix.
- A damaged file in the journal's `created/` folder still makes every client's asks couldn't check.
- An expired launch with a damaged record is logged every pass but never removed, and counts against its own client's share until the Warden repairs it.
- The standards section has nothing on flushing to disk or on resource caps.

## My calls
- **Caps:** defaults 2048 MiB, 250,000 entries, 120 s; the code's most 8192 MiB, 1,000,000, 600 s. Room for a member with its packages installed.
- **Fixed bounds, not settings:** 4096 characters in a pattern, 20,000 patterns, and 8 MiB of `.gitignore` files in one read-out.
- **Unreadable patterns** are couldn't check, as the handoff says, though git skips some of them (an unclosed `[`, `[z-a]`). A `.gitignore` in an ignored folder is never read, so it can't cause this.
- **A folder flush that fails after the rename** is reported as not written, though the new record is in place. That errs toward couldn't check, never toward done.
- **`left_images.py`** also skips a taken lock: it runs on the reaper's thread, so waiting there stops the time limit for everyone.
- **Small edits outside the listed files:** `migrations.py` and `launch_network.py` (names moved to `launches.py` for the shared check), `settings.py`, `__main__.py`, and the dev kit and runbook for the settings.
- **`docker.py`** needed no change.

## Rules followed
- **5, 6, 34, 37:** not touched; no stage, check at Verify, or model budget changes.
- **11, 28:** not touched; the instance's record isn't written here.
- **18:** the share and the reaper act only on containers the landlord made, by label and name.
- **21:** a pass never waits on one client's lock and tries again what it left. Tests: `isolation/test_rule_21.py`.
- **23:** no secret is logged. An unexpected error is logged by type alone, and a reason never quotes a `.gitignore`.
- **30:** labels, patterns, and the tar's declared sizes are checked before use.
- **35:** the Warden's stop is unchanged.
- **Build qualities:** one shared container check (1); every new failure is couldn't check (2); pattern reading is its own file (3); tests for each behaviour (5); moved names left no copy (6); docstrings and runbook updated (7).

## Standards followed
- **Code Brain 3:** new log lines use the landlord's JSON log on stdout.
- **Code Brain 4:** each caught exception is logged and says why it's caught.
- **Code Brain 5:** no secret, header, or body is logged.
- **Infra Brain 591-593 and BWS:** no token or secret was added.
- **`STANDARDS.md` and `CLAUDE.md`:** followed, with no new suppression comments. `settings.py` was near 300 lines and is now past it.
