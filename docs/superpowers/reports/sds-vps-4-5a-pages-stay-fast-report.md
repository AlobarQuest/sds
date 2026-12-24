Outcome: done

# Change Manager's pages stay fast as the record grows

## What was built

- **The list is a summary, in pages of 50, newest first,** by when each work's first entry was added. It gives only
  what the list shows: name, member, and whom the work waits for.
- **Works that wait for a person come first, in a list of their own, on every page,** however old they are.
- **A work's page, an answer, an acceptance, a mark, and an onboarding each read only what they name.** The instance
  has two more reads for that, for the client and for the Warden: one work, and one onboarding.
- **The Warden's view** works the same way, with a page for each work and each onboarding.
- **The queries are in `src/sds/record/work_pages.py`:** one statement that uses the table's keys. No migration.
- **Operators' pages:** `release-of-sds.md` has a read-only query that lists each rotation that hasn't finished, so
  the way back doesn't need Change Manager's pages. `exposed-secret.md` says where a stuck rotation is listed.

**While only one image is new,** the pages say that the works couldn't be read (503), and nothing can be answered.
They never show a wrong list. It ends when both images are the new release. The credential check works throughout.

## Checks

- `make check`: `all checks: passed`, with 23,992 tests passed and 0 failed.
- With 5,000 finished works on real PostgreSQL, the list took 0.08 to 0.13 s, and one work's read about 1 ms. The test
  allows 3 s and 8 entries read of each work's 17, and takes well under a minute with its load.
- CI's first run failed on that limit, then 4: PostgreSQL 16 reads 5 where 18 reads 3. Only the limit changed.
- CI's second run failed on one test this doesn't touch, `test_a_lines_readers_take_time_that_grows_with_its_length` in
  `tests/checks/test_secret_files_check.py`: a ratio of two times was 32.3, and its limit is 31.6. It passed in the same
  run's other pass over the tests. It's unchanged here. A third run came with this line.
- One local `make check` failed when the type checker was killed and a nested check ran out of time on a busy machine.
  The next one, on the same commit, passed.
- `/code-review` found 3 things. Fixed: a stopped work with a later cancel or close stays among those that wait. The
  other two are under concerns: a last page that lists no work, and where a marked credential is listed.
- The risk check says `high-risk`, so the vendor review ran: Claude and Codex finished, agy is off by configuration. It
  kept 2 findings, neither reproduced by a test: the way back needed pages that can't be read mid-release, and a
  deletion between two pages can hide a work. The query on the release page answers both for a release, and a test runs
  it. The vendor review didn't run again after that change.

## Concerns

- That timing test can fail CI for any change. It needs a look of its own.
- The names' query still visits a few rows of every work inside PostgreSQL: about 1 s at 50,000 works. Going lower
  needs a schema change.
- Every page of the list reads each waiting work whole, with no limit, and each member's onboarding record.
- If the Warden deletes a work while someone goes through the pages, one work can move to a page already seen.
- The record's own backups and marked notices take a place on a page, so the last page can list no work, and says so.
  Once marked, an old exposed credential is listed only on the page its age gives.
- The runner's pass is the second piece, and isn't changed here.

## My calls

- Page size is a named limit, 50, not a setting: nothing about a client changes it.
- Page numbers, not cursors: simple links. A new work can move one work to the next page between two clicks.
- A waiting work is also in its place by age. The Warden's list also shows what waits for the Warden.
- The database picks the works that may wait by their entries' kinds, and the code judges each from its entries. It
  can pick too many, never too few.
- A work of another client, or a name with a secret's shape, makes a read that meets it couldn't check. A page checks
  the works it reads, not the whole record.
- An unreadable work is listed by name; its own page, or an answer to it, is a 503. A page number that isn't valid is a
  400, and one past the last page a 404. Unmarked exposed credentials are on every page.
- One unit test went with the function it tested; PostgreSQL tests the same order. Small edits to `outside.py`,
  `wiring.py`, `onboardings.py`, and other areas' tests join the new reads.

## Rules followed

- 5, 6, 9, 36, 14, 15, 33, 35: nothing here moves, releases, or rolls back work, or changes a lane, an act, the stop,
  how an instance is made, or what's pinned. Held work is only listed. Every client has the same code and limit.
- 21: work that waits is on every page of the list, stopped and stuck work included.
- 30: the token is checked before the query is looked at. Page numbers, names, and each reply are checked first.
- 11: a read names no one in the record; an answer is still by the person the login names.
- 28: the reads only select. Tests show that the record is unchanged.
- 19: Change Manager calls the instance, as before. No member's app gains a path.
- 23: no secret goes in an address, a log line, or a reply. Work names aren't logged.
- 26: Change Manager may send only the six reads and the answer. Each person's token opens only their own reads.

## Standards followed

- Code Brain 3: log lines are structured, to stdout, through the existing logger.
- Code Brain 4: each caught exception says why it isn't swallowed, and gives couldn't check.
- Code Brain 5: logs hold paths, counts, and error types: no token, body, or work's name.
- Infra Brain 6: no migration, and nothing runs at image build.
- `STANDARDS.md` and `CLAUDE.md`: no suppression comment, and no disagreement with a rule found.
