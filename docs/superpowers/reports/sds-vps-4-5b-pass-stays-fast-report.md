Outcome: done

# A pass stays fast as the record grows

## What was built

- **A pass reads a work again only when an entry was added to it.** The runner keeps works in memory
  (`src/sds/record/works_in_memory.py`). One query a list gives each work's last entry (`last_entries.py`), and only
  works whose last entry changed are read. A work at its end isn't stepped until something is added to it.
- **Each scan over every work asks for a gist** (`WorkList.gists`): what it needs of one work, worked out from that
  work's entries alone, never from the time or a setting. The rotation, backup, restart, exposure, held-update,
  "was it deployed", and "beside a" scans all use it. `GISTS` in `instance/outside.py` lists them, and a test
  compares the two.
- **A finished work keeps only its gists in memory,** about 11 MB for 5,000 works. An open work keeps its entries too.
- **After a start, the first pass reads every work once, in bulk,** and raises any launch left on a finished work.
- No migration, no stored summary, and nothing new in the record. `CLAUDE.md` has one new line, on gists.

## Checks

- `make check`: `all checks: passed`, with 24,163 tests passed and 0 failed.
- With 5,000 finished works and 3 open ones on PostgreSQL 18: the first pass took 2.4 s and read each finished work
  once. Each later pass took about 0.2 s and read no finished work; its three lists read one entry of each work. The
  limits are 30 s, 3 s, and 3 entries of each work for a list. The test takes about 5 s with its load.
- The same measure at `main` before the change read each finished work 7 times a pass, about 10 s.
- `tests/instance/run/many_works/` has a test for each item that must not break: a hold and its lift, a late entry, an
  unreadable work, a launch left (after a restart too), the stop, and a deleted work. Four deliberate breaks of the
  code were each caught.
- `/code-review` found 4 things; 3 are fixed, and the fourth is the first concern below.
- The risk check says `high-risk` (files about secrets), so the vendor review ran: Claude and Codex finished, agy is off
  by configuration. It kept 2 findings, both fixed: a work deleted and begun again with as many entries at the same
  time looked unchanged (a test now reproduces it), and one edited test no longer counted repeats. The vendor review
  didn't run again after those fixes.

## Concerns

- If the list itself fails for a moment, that pass looks at each work alone, so one bad work can't stop the rest. Such
  a pass is as slow as the number of works makes it.
- A list still visits one entry of every work inside PostgreSQL. It grows with the number of works, slowly.
- **The record-backup lane, at five years' length:** its one work has about 1,800 entries. It takes 30 ms to read when
  it grows, once a night, and under 1 ms from memory otherwise. It needs nothing now.
- Tests with a stand-in for the record needed `gists` too, so a few fixtures in other areas changed. One test that
  relied on the order of a list now compares sorted pairs, with the same count.

## My calls

- `beside_a_rollback` reads finished works too: a held work the Warden closed still holds its member's releases.
- A last entry is its number and the transaction that added it (PostgreSQL's `xmin`), which tells a work begun again
  under a deleted one's name. The number alone can't, and no column was needed.
- The memory is the runner's alone. Pages, commands, and the Warden's tools read the record as before.
- The memory is checked against the record at every use, so an entry added in the middle of a pass is seen.
- A work whose gist raises is given as unreadable, by name, and the other works still go on.

## Rules followed

- 5, 6: no stage or line changes. A work at its end has its last line, or an end that needs none.
- 21: stopped or unfinished work is stepped as before, and an unreadable work is raised every pass.
- 25: no act changes, nor what an act names.
- 30: an entry is checked as it's read, before a gist or the memory holds it.
- 9, 36: a hold on a finished work still holds its update until a person lifts it. Tests cover both.
- 11, 28: the memory only reads. Who acted is still in each entry, and nothing edits or removes a row.
- 19, 26: no new access: the same connection and the same table.
- 23: gists hold names and times of secrets' rotations, never a value, and nothing new is logged.
- 14, 15, 33: the same code in every instance, no new setting, step, or dependency.
- 35: the stop is asked everywhere it was. A test covers it.

## Standards followed

- Code Brain 3: no log is written to a file; no new log line.
- Code Brain 4: no error is swallowed. An unreadable work is given to the caller and raised.
- Code Brain 5: nothing of an entry's body is logged.
- Infra Brain 6: no migration.
- `STANDARDS.md` and `CLAUDE.md`: followed, with no new suppression. I found no disagreement with the rules.
