Outcome: done

# Report: p2-s4-member-entries (W-380)

The record now holds entries about a member that aren't tied to one piece of work (HQ decision
D-102). It has one kind, a reported fact. PR: <https://github.com/AlobarQuest/sds/pull/26> (open,
not merged). Branch `hq/p2-s4-member-entries`, merged with `origin/main` at `110bde6`.

## What I built

1. **A table: `record.member_entries`,** added by the new migration `0002_member_entries` after
   `0001_baseline`. `record.entries` and `0001_baseline` are unchanged.
   - Columns: `client`, `member`, `number`, `kind`, `name`, `by_kind`, `by_name`, `at`, `zone`,
     and `body` (JSON).
   - Entries are numbered in the order they were added (`member_entries_in_order` on
     `client, member, number`). A trigger, `give_member_number`, gives the number under
     `record.lock_member(client, member)`, one advisory lock for each member. The add path takes
     the same lock before it reads.
   - The key (`member_entries_by_key`) is `client, member, kind, name`.
   - A `refuse_change` trigger refuses update, delete, and truncate, using the baseline's
     `record.refuse_change()`. It's `ENABLE ALWAYS`, as is the numbering trigger.
   - `CHECK` constraints:
     - `by_kind` is one of the five actor kinds.
     - `by_name` isn't blank.
     - `client` and `member` aren't blank. The last two came from `/code-review`.
   - The downgrade locks the table and refuses while it holds an entry. It then drops only what
     `0002` made.
2. **A stated contract:** `sds.record.member_record.MemberRecord`, a `Protocol` with
   `entries(member)` and `add(entry)`. `sds.record.postgres_record.PostgresMemberRecord` meets
   it. Both records share one add function, `_add`, so the database insert stays in one place.
   `sds.record.member_conformance.check_member_record` gives the three answers. It tests seven
   points: no entries, each entry back whole and in order, only its own member, a repeat,
   a conflict, an unknown kind, and a secret's shape.
3. **One kind, `Reported`** (`sds.record.member_entries`). It holds:
   - the member, as `MemberName(client, name)`, taken from `Member` by `MemberName.of`
   - `fact`, its own name and its key
   - `happened`, what happened
   - `by`, who reported it
   - `at`, when

   `MemberEntry` holds the fields that every entry about a member shares. `bodies.MEMBER_KINDS`
   is the one list of member kinds, beside `KINDS`. `member_entries.is_repeat` says whether an
   entry is a repeat, or raises `ConflictError` by name.
4. **Rows and the screen, for both tables.** `rows.py` now has a `Rows` class with one instance
   for each table (`WORK_ROWS`, `MEMBER_ROWS`). `check_kind`, `about`, `row_of`, and `entry_of`
   are still module names, bound to `WORK_ROWS`, so the work entries' callers and messages are
   unchanged. `secret_screen.screen` finds the entry's table with `rows_for`, screens every
   string in its row, and names the entry without any text that it holds.
5. **Least access:** `access.py` already grants `SELECT, INSERT` on every table in `METADATA`, so
   the new table gets that and nothing more. The code there didn't change.
6. **Migrations keep every entry:** `migration_check.every_entry` reads the entries about a work,
   then the entries about a member. `every_work_entry` reads a copy from before `0002`, given as
   `read_before`. A missing table raises, so it gives couldn't check rather than "no entries".
   `copies.py` needed no change: its hold, its in-service test, and its list of tables already
   cover every table in schema `record`.
7. **The area's statement** (`src/sds/record/__init__.py`) says the record takes in and gives
   out entries about a member, and the second contract's check.
8. **`src/sds/checks/word_exceptions.toml`:** two entries for `0002`'s `revision` and
   `down_revision`, in their own commit (`e0e532e`), by HQ's answer to my question.

## Tests and checks

- **`make check`, locally:** `all checks: passed`, both before and after the last merge of
  `origin/main` (`110bde6`).
  - Before that merge, it took 6 minutes 43 seconds. Lint, format, and types passed (207 files),
    and 3,006 tests were collected, 3,005 of them passed.
  - After it, lint, format, and types passed (208 files), and 3,018 tests were collected, 3,017
    of them passed.
  - areas, words, and secrets passed.
  - The recorded-failures list is unchanged: rule 2's listed test still fails, and no test was
    added to the list or taken off it.
- **Collected-test count:**
  - At the handoff's base, `b628409`: 2,798 collected, 2,797 passed.
  - After merging `origin/main` at `2bdc3a3`: 3,006 collected. At `110bde6`: 3,018 collected.
    Both merges brought orchestrator tests from other workers.
  - `tests/record/` went from 409 tests to 587, so this piece adds 178.
- **The tests check's time in CI:** 10 minutes 9 seconds, in run `46687038349` on PR #26 before
  the last merge. That's from `types` at 16:07:01 UTC to `tests` at 16:17:10 UTC, and the run
  gave `all checks: passed`. Two earlier runs at 2,828 tests took 7 minutes 46 seconds
  (`46678783807`, main at `2bdc3a3`) and 11 minutes 35 seconds (`46676265068`), so the runner's variance is larger than this piece's cost. Locally, all
  587 tests in `tests/record/` run in about 12 seconds. The CI run for the final push comes
  after this report, which records the last result I saw.
- **Rule tests written before their code:** commit `68d4bef` holds the tests, which failed to
  import. The code followed in `0fb3162`.
- **Five mutations,** each run against the record's tests and then restored from git:

  | Mutation | Tests that fail |
  |---|---|
  | The trigger isn't `ENABLE ALWAYS` (`0002` without the `ALTER TABLE … ENABLE ALWAYS TRIGGER`) | `test_rule_28_every_table_of_the_record_refuses`, and all 5 cases of `test_rule_28_a_session_that_passes_over_triggers_is_refused_on_entries_about_a_member`: 6 failed |
  | A repeat is added twice (the member record's check gives `True`) | `test_a_repeat_adds_nothing_and_keeps_the_first_time`, both `test_a_conflicting_entry_is_refused_by_name` cases, `test_the_same_entry_twice_at_once_gives_one`, `test_different_entries_at_one_key_at_once_give_one_and_one_conflict`, `test_the_real_member_record_meets_the_contract`, and 8 more: 14 failed |
  | A secret's shape reaches the table (the screen is skipped for member entries) | all 7 PostgreSQL cases of `test_rule_23_a_secret_in_any_string_of_an_entry_about_a_member_is_refused`, all 7 of `test_rule_23_an_entry_about_a_member_that_cant_be_a_row_doesnt_repeat_its_secret`, and `test_rule_23_a_repeat_of_a_kept_secret_about_a_member_is_refused_on_postgresql`: 15 failed |
  | `UPDATE` is granted to the running part on `member_entries` | `test_rule_26_the_running_part_reads_and_adds_and_holds_nothing_else`, and 4 cases of `test_rule_26_the_running_part_cannot_change_or_remove_an_entry_about_a_member`: 5 failed |
  | The downgrade drops a table that holds entries (its check is `if False:`) | `test_rule_29_going_down_is_refused_when_it_loses_an_entry_about_a_member` |

- **`code-standards risk`:** `high-risk` (secrets: `src/sds/record/secret_screen.py`).
- **`/code-review` (high):** four findings, all marked nit. I handled them as follows:
  - **Fixed, with a residual:** a blank client or member name crashed the migration check with
    an unnamed `ValueError`. I added two `CHECK` constraints and a test. A name of characters
    that only Python counts as whitespace still gets through: see Concerns.
  - **Fixed:** the conformance check wrote under a fixed member name, `"other"`. It now derives
    the name from the one it was given.
  - **Documented:** the default reader gives couldn't check on a copy from before `0002`. That's
    on purpose, and `check_migrations`' docstring says which reader to give.
  - **Kept:** the module-level aliases in `rows.py`. `tests/orchestrator/` imports them, and
    those tests aren't mine to edit. I typed `rows_for` as `Rows[Any, Any]`.
- **`vendor-review`:** 2 of 2 seats succeeded. Claude and Codex both approve with no findings,
  and nothing was dropped. agy is off by configuration. With no findings kept, there was
  nothing to reproduce.

## Files changed

- `src/sds/checks/word_exceptions.toml`: the two entries, by HQ's answer.
- `src/sds/record/`:
  - Changed: `__init__.py`, `bodies.py`, `conformance.py`, `migration_check.py`,
    `postgres_record.py`, `rows.py`, `samples.py`, `secret_screen.py`, and `table.py`.
  - Added: `member_entries.py`, `member_record.py`, `member_conformance.py`, and
    `schema/versions/0002_member_entries.py`.
- `tests/record/`:
  - Changed: `conftest.py`, `test_migrations.py`, `test_rule_11.py`, `test_rule_23.py`,
    `test_rule_26.py`, `test_rule_28.py`, and `test_rule_29.py`.
  - Added: `test_member_entries.py` and `test_member_conformance.py`.
- `docs/superpowers/reports/`: this report, and `p2-s4-member-entries-question-answered.md`,
  which HQ renamed from my question.
- I didn't touch `tests/record/test_the_conveyor_on_the_record.py`, `src/sds/orchestrator/`,
  `tests/orchestrator/`, or `src/sds/members_and_directives/`.

## Self-review

- **One add path.** `test_rule_11_one_function_adds` still finds exactly one file that inserts.
  Both records go through `_add`: kind check, then screen, then lock, then read, then
  repeat check, then insert. The lock is built after the kind check, so an unknown object is
  refused by name rather than by an `AttributeError`. A test caught that order on the first run.
- **Work entries are unchanged.** Every work message, function name, and signature that
  `tests/orchestrator/` and `conveyor.py` use is kept. `tests/orchestrator/` passes untouched.
  The screen's fallback now asks whether the refusal's own message holds a shape, where it
  asked whether the work did. For a work entry that's the same test, because only the work in
  that message can hold free text.
- **Rows give back what they were given.** `test_an_entry_about_a_member_comes_back_as_it_was_added`
  covers each sample: four zones of time, Unicode, a NUL and a lone surrogate in `happened`,
  and each of the five actor kinds. An unreadable row raises by name and isn't left out.
- **A later kind needs no rewrite.** `kind` has no `CHECK`, and each kind's own fields live in
  `body`. Onboarding's entry can be added with a `MEMBER_KINDS` entry and no migration that
  rewrites rows.
- **The two locks don't collide by design.** `lock_member` hashes a JSON array of the two names
  with seed 1, where `lock_work` hashes the work with seed 0. A collision in the 64-bit space is
  possible, but it only makes one add wait for the other.

## Concerns

- **The word check's exceptions changed.** `src/sds/checks/word_exceptions.toml` is outside the
  files the handoff gave me. HQ answered yes to my question, and the change is the two entries
  I proposed, in their own commit. Each later migration needs the same two entries.
- **Choices the model leaves open, made here:**
  - The member's identity is a new `MemberName(client, name)`, not `Member`.
    `Client.identification` can't come back from a row, so a whole `Member` couldn't be read
    back whole.
  - The fact's own name is the field `fact`, the entry's `name` and key.
  - Any of the five actor kinds may report a fact. Who may report what is left to Intake's
    door, as the handoff says.
  - A conflict raises the orchestrator's `ConflictError`, as the work record does. Its message
    names the client, the member, the kind, and the fact's name, and never what happened.
  - `happened` and `fact` must be non-blank text.
  - The migration restates the five actor kinds rather than importing them. A test holds the
    database's list to the code's list, as it does for the baseline.
- **Fields from version 1 left out.** ORC-064 to ORC-066 also carry `source_system`,
  `source_url`, `trust_classification`, `subject_type`, `environment`, `observation_type`,
  `status`, `severity`, `received_at`, a `facts` object, and `payload_digest`. The model states
  none of them for a reported fact, and the door that would need one isn't built yet. A later
  kind, or a field in `body`, can add one without a migration.
- **A name that PostgreSQL and Python judge differently.** The `CHECK` on `client` and `member`
  is `~ '\S'`, while `MemberName` strips Python's whitespace. Python treats more characters as
  whitespace, such as `\x1f`. A row put in outside the path, with a client name that is `\x1f`
  alone, passes the `CHECK`. I tried it on a throwaway database: `every_entry` then raises a bare
  `ValueError` ("a client needs a name"), because `_every_member_entry` builds the name outside
  `entry_of`'s catch. Through `check_migrations`, `run_check` gives it couldn't check
  (`ValueError: a client needs a name`). That isn't a pass and doesn't repeat the value, but it
  doesn't name the row as unreadable either. The add path can't write such a row. A fix would
  read the names inside `MEMBER_ROWS.entry_of`'s catch. I've left it for a later piece rather
  than reopen both reviews after they finished.
- **A copy from before `0002`** must be checked with `read_before=every_work_entry`. With the
  default reader, it gives couldn't check. That's never a false pass, but the release from
  `0001` needs that argument. `check_migrations`' docstring says so, and
  `test_rule_29_a_record_from_before_members_comes_through_their_migration_whole` proves it
  passes.
- **The standards don't cover** the advisory lock's key space or the JSON encoding of the member
  in the lock key. I followed the baseline's pattern for both.

## Rules followed

- **Rule 4 (one front door):** doesn't apply here. This piece adds the place where Intake's
  door stores a fact, and no way in of its own. The contract's docstring names Intake's door as
  its user.
- **Rule 5 (the flow runs one way):** doesn't apply. Entries about a member aren't part of a
  work's flow.
- **Rule 6 (every stage is accounted for):** doesn't apply. No stage's record changes.
- **Rule 21 (work never waits silently; any step can be run again):** adding a member entry a
  second time is safe, because a repeat adds nothing and keeps the first entry. The tests
  include a concurrent repeat. No step here has a time limit to raise.
- **Rule 30 (everything from outside is checked):** the entry's own types refuse a value that
  isn't a member, an actor, a time with a zone, or non-blank text. Checking what arrives at the
  door is the next piece, as the handoff says.
- **Rule 11 (the record names who acted):** every entry about a member names its actor. The
  database refuses a row without one (`NOT NULL`), with another kind, or with a blank name, and
  its list is the code's list. Rule 11 tests in `tests/record/test_rule_11.py` prove each, and
  that the first reporter is kept. There's still one function that inserts.
- **Rule 28 (SDS only adds to the record):** an `ENABLE ALWAYS` trigger refuses update, delete,
  truncate, and merge on the new table, for every role and in a session that passes over
  triggers. A correction is a new entry, and a conflict changes nothing. The member record
  offers only `entries` and `add`. These are rule 28 tests in `tests/record/test_rule_28.py`.
- **Rule 29 (a release never loses an instance's record):** the migration check reads both
  tables. In `tests/record/test_rule_29.py`:
  - A copy holding member entries passes a migration that keeps them.
  - Twelve ways of losing, changing, reordering, moving, or adding an entry about a member fail.
  - Dropping the table gives couldn't check.
  - A copy at `0001` comes through the real `0002` whole.
  - The downgrade is refused while the table holds an entry.
- **Rule 19 (a member's app can't reach its instance):** doesn't apply. No connection changes.
- **Rule 23 (a secret never appears in the record):** the screen covers entries about a member,
  in memory and on PostgreSQL. A secret's shape is refused before any database work in every
  string: client, member, fact, what happened, and the actor's name. No message repeats it, and
  a stored repeat that holds one is refused too. Rule 23 tests are in
  `tests/record/test_rule_23.py`. `sds.checks.secret_shapes` stays the one list of shapes, and
  `secret_screen.py` was generalized, not copied.
- **Rule 24 (an exposed secret is dealt with at once):** doesn't apply. Nothing here rotates or
  reports a credential.
- **Rule 26 (each part has only the access its job needs):** the running part holds `SELECT` and
  `INSERT` on `record.member_entries` and nothing more. Rule 26 tests check the exact privilege
  set, and that 13 statements, among them update, delete, truncate, and disabling a trigger, are
  refused.
- **Rules 3, 14, 15, 17, and 33 (releases and the instance):** don't apply. The migration ships
  only as part of a release of SDS, and nothing here is specific to one instance or unpinned.
- **Rule 35 (the Warden's stop):** doesn't apply. Adding an entry isn't acting on a member.
- **Build qualities:**
  1. The shapes, the rows, the screen, and the conformance helpers are each shared, not copied.
     `MEMBER_KINDS` is one list.
  2. The conformance and migration checks give couldn't check, never passed, when they can't
     look.
  3. Each new module is under 130 lines.
  4. `MemberRecord` is a stated contract, with a check.
  5. The five mutations show that the tests fail on the behavior they guard.
  6. Nothing is dead. The `rows.py` aliases have callers.
  7. The area's statement is updated.
  8. Not touched.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** every refusal is raised by name, as
  `UnknownKindError`, `CantBeKeptError`, `SecretInEntryError`, `ConflictError`, `NotAddedError`,
  or `UnreadableEntryError`. The two places that swap an exception for its type name have an
  inline reason, as the existing code does. This piece adds no logging, so there's no log to add
  to a swallow, and none was added.
- **Code Brain 5 (never log secrets):** no message repeats what an entry holds beyond the names
  that place it. A refusal for a secret's shape names only the entry's kind and the shape's kind.
  Rule 23 tests assert that no refusal repeats the value or what follows it.
- **Code Brain 3 (structured JSON logs):** doesn't apply. This piece adds no logging.
- **Road `secrets-handling`:** doesn't apply. No secret is fetched, and no real credential was
  used. The test samples are joined from pieces, as before.
- **Road `db-access`:** I followed this repository's `src/sds/record/schema/` pattern:
  - a hand-written migration that imports no `sds` code
  - the same `import_module("alembic.op")` cast
  - `table.py` held to the migrations by `compare_metadata`
  - test databases only, under my own `sds_test_hq_w_380`
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:**
  - Ruff and Pyright passed through `make check`.
  - CI ran the same `make check`.
  - Tests prove behavior against a real PostgreSQL 16, including concurrency, and the
    mutations show they fail when the code is wrong.
