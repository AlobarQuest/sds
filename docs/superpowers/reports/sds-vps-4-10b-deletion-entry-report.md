Outcome: done

# Deleting a work adds an entry that says so

## What was built

1. **The entry.** `work_deletion.delete_shown` adds one `WorkDeleted` in the deletion's own transaction: by the Warden, `deleted_at`, and `entries`, the number of rows PostgreSQL deleted. It's kept under `works_deleted_work(client)`, with the client from the settings file. It names nothing of the work, its id included. If it can't be added, nothing is deleted.
2. **The guard and the one path.** The guard is off only for the deletion itself, then on and checked, and then the entry goes in. It goes through the record's one path: `postgres_record.add_within` is that path in a transaction that's already open, with the same screen, lock, and checks as `add`.
3. **Test and text.** `test_a_deletion_writes_none_yet` is replaced by `delete_work/test_the_entry.py` and `test_rule_11.py`. The docstrings, `delete-work.md`, and `server-run.md` say what the code does.
4. **The server kit** asks on every run what the running role may do in the record. On a record that's whole it asks for that check alone, which only reads. A right beyond reading and adding stops the run, failed, and `reason` names it. Rights that can't be read are couldn't check. `kit.py --check` is unchanged.
5. **A list page while a work moves:** it stays available already, so nothing was changed. See the evidence below.

## Checks

- `make check`: `all checks: passed`, 24,718 tests collected, 24,718 passed. It ran as CI runs it, in 4 parts and the other checks, then combined. `many_works/` keeps its limits.
- Before that, one whole run ran out of this machine's memory, and Pyright in it found two calls in tests, since corrected. Then part 3 didn't pass twice while other work shared the machine: once the proof that runs the suite in a copy hit its 600 s limit, and once the part hit its own 900 s. On a quiet machine the same code passed in 349 s. The other three parts and the other checks passed the first time, and their results are the ones combined.
- Failing first: 6 of the new deletion tests, 9 of the kit's, and the tests of two review fixes failed before their code. The kit's script also runs against a real PostgreSQL. PostgreSQL is 18 here; CI uses 16.
- The last-release check passes with the entry written. Its existing test still fails a kind that the last release can't read, made in `record/work_deletion.py`.
- `/code-review` found 3 things, all fixed: a database that ends the transaction as the entry is added is couldn't check, the kit's reason says why a check couldn't answer, and a docstring. The risk check says `normal`, so no vendor review ran.
- **Point 5's evidence.** `read_a_page` takes only names from the list, and judges each work by its entries as they are when it's read. A probe, not committed, gave it lists that were out of date for 340 states of a work and for one deleted since. Each was listed as waiting, as not waiting, or as waiting alone, at four settings of the time limits, one with the read's time before the work arrived. All 12 pages (4,092 works listed) were given with no work unread, and Change Manager's own reader took each.

## Concerns

- A work that starts to wait between the list and its read shows as waiting among the page's works, and joins the waiting list at the next read. The page is available and says what's so.
- The Warden's command can delete the deletions' own entries, by their reserved name. That leaves one entry with their count. Nothing refuses it, as before.
- The deletions' name takes a place in the page count, as the backups' name does.
- No standard or rule here disagreed with the repository's `CLAUDE.md`.

## My calls

- The kit asks for the rights alone, and doesn't run the migration command again. That command would migrate a standing record, which is a release's to do, or stop the kit partway through a release, when the record is still one migration behind.
- On a record one release ahead (the way back), the code can't tell what the newer release gave the role. Rights found there are named in `person` for a person to judge, and the run goes on.
- The check runs the pinned image's own code, and the last release has all it uses.
- A second deletion at the very same microsecond with the same count is undone, since its entry would be a repeat and not be added.
- `NotAddedError` has a typed field, `no_answer`, so the command can tell a lost database from a refusal.

## Rules followed

- 11: the entry names the Warden. 28: only the Warden's command deletes, the guard is on again before the entry goes in, and the kit checks that the running role only reads and adds.
- 36: a held work is refused, with no entry. 21: running either command again is safe. 30: the rights check's reply is checked for its form before it's used.
- 23: the owner's password goes on standard input or from its file, and is in no reason or log. 12, 26: the entry is in its client's own record, and extra rights stop the kit.
- 15: a kit run with nothing to change changes nothing. 14: the client's name is a setting. 20: a bad setting still refuses the start. 33: the check runs on the pinned image.
- 1, 2, 5, 6, 7, 8, 9, 19, 24, 31, 32, 35: don't apply: no approval, stage, rollback, network, rotation, setting, or stop changed.
- Build qualities: one path adds entries, each failure is failed or couldn't check, and tests came first.

## Standards followed

- Code Brain 3: JSON lines on stdout. 4: each `except` says why and gives the error on. 5: errors are named by type, never by text.
- Infra Brain 2, 591, 593: no secret or token in the change. 6: nothing migrates at image build.
- `STANDARDS.md`: followed, with no new suppression comment.

Outcome: done
