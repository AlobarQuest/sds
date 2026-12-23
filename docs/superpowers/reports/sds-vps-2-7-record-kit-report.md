Outcome: done
# The server kit lists each client's record, part 3 of 5

## What I built

Each behavior below had its test written first.

- **A run lists the record:** `<client>-record`, Coolify's own uuid, and `record_database` from the settings. A second run changes nothing.
- **The list is written once, in its own step,** `landlord's list`, right after the record's database is made or found. So no list the kit writes lacks the record, and a run stopped partway is safe to repeat.
- **`--check` shows the entry a run puts on the list** (`plan`), and answers passed, failed, or couldn't check for `record on the landlord's list` and for `record's backups`. It asks the running landlord, not the settings file.
- **No bucket:** the run does everything else, then says `<client>-record can't be backed up` and why, as a person's step (exit 4). `--check` says failed.
- **`held_twice` sees the record** against the list, every client's created resources, and other records. `change_list` refuses the clash by its key, and `/health/ready` gives `list` `failed`.
- **A clash that's there anyway refuses only the clients in it:** 503, with both keys in the log line's `reason`. The others' asks go on, creates too.
- `landlord-backups.md` says how a record gets on the list, and what a clash answers.

## Checks

- `make check`: one whole run, `all checks: failed: tests`, with 22,481 of 22,482 tests passed and every other check passed. The one was `test_the_clean_tree_is_passed`, which runs `make check` again in a copy: there, a timing test this change doesn't touch (`test_a_lines_readers_take_time_that_grows_with_its_length`) was 39 times against a limit of 32. It had passed in the outer run, and passed five more times. The failed test, with its own whole `make check`, then passed on this change. CI's result is in the PR's description only.
- Seven deliberate breaks, one for each main behaviour: each fails a test.
- `/code-review`: 6 findings. Four fixed, one was the example file and one the run page, both below. It wasn't run again on the fixes. `code-standards risk`: `normal`.
- The two scripts `--check` runs in the landlord's container were run here as real processes. Nothing ran against a real Coolify, Docker, or R2.

## Concerns

- **`server-run.md` needs these lines** (not mine to change): `--check` also answers for the record's entry and its backups; a run ends with exit 4 until the client has a bucket; and, in the list's section and the health table, "the last good list stays in use, but a client in a clash is refused".
- **`server.example.toml` leaves out `SDS_LANDLORD_R2_HOST` and `SDS_LANDLORD_BACKUP_BUCKETS`** (not mine either). A server set up from it ends every run with exit 4 until they're set and the bucket is placed. Anything that reads exit 0 as "done" has to allow for that.
- `restore.md` was on neither list. I changed two sentences that said the kit takes the record off the list.
- The kit had no plan output, so I read "plan" as what `--check` prints. It can't give the uuid there, which needs Coolify's token, and says so.

## My calls

- A client with no bucket ends a run as a person's step, not as passed: a bucket is a person's to make.
- A clash of any kind refuses only its own clients, not just a record's: one rule, in one place.
- While the last good list has no clash, it stays in use for everyone, as before. With none kept, a list whose only fault is a clash is used without the clients in it.
- A refused client's names and uuids still count as held, so nobody else can take them.
- A record's uuid can't be its own client's app or database either, as part 2 decided. That check moved from `clients.py` to `held_twice.py`, so its words now say "app or database" for a uuid.
- The list is written before the record's image and limits are checked, so a stop there holds up no change to what a client may reach.

## Rules followed

- 5, 6, 9, 36: no stage, release, or rollback changes.
- 11, 28: no entry is written, changed, or removed.
- 12, 18: a name or uuid held twice reaches nothing, and each client's asks stay its own. Tested.
- 14, 15: every client's record is listed by the same step, from settings alone. Tested.
- 19, 26: no new path or access.
- 20, 32: a name that clashes with the record's is refused when the settings are read; a bad list is never kept. Tested.
- 21: a second run changes nothing, and a stopped one goes on. Tested at four points.
- 23: the bucket's credential never leaves the landlord's container; problems name keys, never values. Tested.
- 30: Coolify's uuid, the list, and the landlord's answers are checked before use. Tested.
- 33: no image changed.
- 35: the Warden's stop is unchanged, and a run that ends for a bucket still says it's set. Tested.

## Standards followed

- Code Brain 3: JSON lines to stdout, by the kit's and the landlord's own loggers.
- Code Brain 4: each caught exception becomes an answer with its reason.
- Code Brain 5: no secret, credential, or body in a line.
- Infra Brain 3: no image tag added.
- Infra Brain 2, 591-593: no secret or token added.
- `STANDARDS.md`: no new suppression comments.
- The repository's `CLAUDE.md`: the code and tests sit in their areas, each check gives one of the three answers, compared with `is`, no listed word was added, and `make check` was run whole, with its result above.
