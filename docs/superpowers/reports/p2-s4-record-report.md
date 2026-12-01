Outcome: done

# Report: the record

Worker: W-361. Handoff: `p2-s4-record`. PR: [AlobarQuest/sds pull request 5](https://github.com/AlobarQuest/sds/pull/5), not merged.

- **CI on the merge with `main` (`e689c13`):** [run 46570605261](https://github.com/AlobarQuest/sds/actions/runs/46570605261), on `69c8279`, ends `all checks: passed`: 2,370 tests collected and 2,370 passed, and `words: passed (171 files)`. The job took 14 minutes 26 seconds.
- **`make check` locally, on the same tree:** `all checks: passed`, 2,370 tests collected and passed, on the report's commit, in 13 minutes 13 seconds
- **Tests collected:** 861 at `47fffb2`, where I branched. 2,370 on the merge with `e689c13`. The 348 that this piece adds are all in `tests/record/`.
- **Stop point reached once:** the words check merged while I worked, and Alembic requires the word "revision". HQ answered (A): I merged `main` and added two entries to `src/sds/checks/word_exceptions.toml`, and nothing else in `src/sds/checks/` or `tests/checks/`.

## What I built

Everything is in `src/sds/record/` and `tests/record/`, on PostgreSQL 16, with SQLAlchemy 2.1.9, Alembic 1.20.1, and psycopg 3.3.9 pinned exactly.

| Point | Where | What it does |
|---|---|---|
| 1. Baseline schema | `schema/versions/0001_baseline.py`, `table.py` | One migration. One table, `record.entries`: work, number (the order), kind, stage, round, name, the actor's kind and name, `at`, its zone, and a JSON body for what each kind holds besides. No other table, and no empty column |
| 2. The `Record` | `postgres_record.py`, `rows.py`, `bodies.py`, `call_bodies.py`, `fields.py`, `times.py` | Each kind comes back equal, with its type, its `at`, and its zone. An entry that wouldn't come back whole is refused before it's stored (`CantBeKeptError`). A row that can't be read whole raises `UnreadableEntryError` and is never left out. A kind that isn't one of the six, including a subclass of one, is refused both ways |
| 3. One path | `PostgresRecord.add` | The one function that adds. It takes the work's lock, reads what's there, asks `entries.is_repeat`, and inserts. `at` isn't part of a repeat, because `Entry`'s equality leaves it out |
| 4. One act | `0001_baseline.py` (`lock_work`, `give_number`), `engine.py` | A transaction lock for each work. The path takes it before it reads. A trigger takes it again and gives the number, for any insert, so the order is the order in which the entries can be read. `READ COMMITTED` is set on the engine, whatever the server's default |
| 5. The reply check | `reply_check.py` | Adding a `Replied` finds its `Called` (same stage, round, and call), builds an `Asked` from it, and runs `calls.reply_problem`. No `Called`, a problem, or a reply that doesn't say what its call stands in for raises `RefusedReplyError`, without the reply's contents. `src/sds/orchestrator/record.py`'s docstring says so; it's the only change there |
| 6. Nothing edits | `0001_baseline.py` (`refuse_change`), `access.py` | A statement trigger refuses update, delete, and truncate for every role, the owner included, and it's `ENABLE ALWAYS`, so `session_replication_role` can't pass over it. `let_read_and_add(connection, role)` gives the running part `USAGE` on the schema, and `SELECT` and `INSERT` on the table, and nothing else |
| 7. Actor and kind | `0001_baseline.py` | `NOT NULL` on both, a check that the kind is one of the five, and a check that the name isn't blank. A test holds the database's list to `ActorKind` |
| 8. Rule 29's check | `migration_check.py`, `copies.py`, `migrate.py` | `check_migrations(copy, versions)` reads every entry, applies the migrations, reads again, and answers through `sds.checks`. How it's held to a copy is in "The copy" |
| 9. The contract's check | `conformance.py` | `check_record(record, work)` checks eight points and answers through `sds.checks` |
| 10. The conveyor | `tests/record/test_the_conveyor_on_the_record.py` | The real orchestrator on the real record, from Intake to finished |

The record's `__init__.py` statement says what it takes in and gives out. No other area's statement changed.

### The copy

`check_migrations` refuses, as couldn't check, any database that isn't all three of the following:

1. **Marked.** `mark_as_copy` puts a comment on the database itself. PostgreSQL doesn't carry a database's comment to a database made from it as a template, and a dump of what's inside doesn't hold it, so a copy of a copy isn't marked.
2. **Not in use.** Nothing else is connected.
3. **Not in service.** No role but the owner has any privilege on the record's tables. A record in service always grants its running part `SELECT` and `INSERT`, so an idle record in service is refused, even if someone marks it. Whoever makes a copy leaves out those grants (`pg_restore --no-privileges`, or a `REVOKE`), then marks it.

The check then reads the entries and applies the migrations in one transaction, holding each of the record's tables in `EXCLUSIVE` mode with `NOWAIT`, so nothing else adds while it runs. It reads again after the commit.

### Choices I made where the model leaves it open

1. **One table for every kind,** with a JSON body. Six tables would make each kind a migration, and nothing reads a kind's fields in SQL.
2. **`json`, not `jsonb`.** `jsonb` refuses a NUL character, and Python text can hold one, as can a lone surrogate. A model's reply is kept whatever text it holds (`test_a_reply_holds_any_text`). A name column (work, actor, call) can't hold one, and the database refuses it by name.
3. **The zone is its own column:** an offset such as `-05:00`, or a zone's name such as `America/New_York`. Any other kind of zone, a time that the clock skips, and an offset in microseconds below a second are refused, because they wouldn't come back the same.
4. **A refusal is checked twice on the way in.** The row is read back in memory before it's inserted, and compared by type, by equality, and by its time and zone. So nothing is stored that would read back as something else.
5. **The database gives the number,** under the same lock. A direct insert by the running part's role, past the path, still goes last.
6. **A reply has to say what its call stands in for.** The model says the record names a step done by hand. A reply that says otherwise is refused.
7. **The error names the work, the kind, the stage, and the round,** and the database's code and constraint name. It never repeats a value. `hide_parameters=True` is set on the engine, and an address that can't be read gives one fixed message.
8. **Grants are run after each migration** (`let_read_and_add`), because the role's name is the instance's and can't be in a migration.
9. **The migration check takes the old reader.** A release that stores entries another way gives the way it read them before, as `read_before`. The default reads with today's code. A copy with nothing to apply, or no entries, is couldn't check. An entry added by a migration fails, as one that's lost does.
10. **The baseline's downgrade** drops the schema when the record is empty, and refuses when it holds an entry.
11. **No `env.py` logging, no `alembic.ini`, and no template.** Configuration is built in `migrate.py`. `env.py` takes the connection from `Config.attributes`. Nothing migrates on import (`test_importing_the_record_migrates_nothing_and_sets_up_no_logging`).

## The rule tests, and what each leaves

The commit `249f7e8` holds the rule tests before any code. The handoff asked for each rule's test before its code; the later tests that guard the same rules came with the code that they test, in the same commits.

| Rule | What the tests here hold | What's left, and for which area |
|---|---|---|
| 11 | The database refuses a row with no actor, a blank name, or a kind outside the five, as the owner and as the running part. Its list is held to `ActorKind`. Who acted comes back. Only `postgres_record.py` in `src/sds/` inserts | Proving who an actor is: identity and secrets. A rule 11 test that the instance writes as its own name: the instance |
| 21 (a repeat) | A repeat adds nothing, later, after a restart, and at once from two connections. The first time stays. A different entry at a key is a conflict | The alert: the alert path. Calling a module twice without harm: each module |
| 26 (the running part's role) | It holds `SELECT` and `INSERT` on `record.entries` and nothing else. It can't update, delete, truncate, merge, lock rows, alter, drop, disable or replace a trigger, create a rule or a table, change replication, become the owner, or change `alembic_version`. A temporary table of its own doesn't stand in for the record | Which role the instance runs as, and checking at start that it isn't the owner: the instance |
| 28 | The database refuses every change and removal as the running part, the owner, and the server's own user, and in a session that passes over triggers. Every table in `record` has the trigger. A correction is a new entry. A record offers only `entries` and `add` | The Warden's way to delete (see the following section) |
| 29 | `check_migrations` passes migrations that keep every entry, and fails ones that drop, change (the body, the actor, the time, the zone, the round, the kind, or the work), reorder, add, or make an entry unreadable. A copy that can't be read, has nothing to apply, or holds no entries is couldn't check. It refuses an unmarked database, a copy of a copy, one in use, and a record in service, and changes nothing in them | Running the check at a release, on a copy of each instance's record: a release of SDS |

No rule test is skipped, marked, or failing. None is on the list of recorded failures.

## The Warden's way to delete (rule 28)

It isn't built, and nothing here makes it impossible. With what's built, it works as follows:

- The Warden signs in as the record's owner, which no running part uses.
- In one transaction, they run `ALTER TABLE record.entries DISABLE TRIGGER refuse_change`, the `DELETE`, and `ENABLE ALWAYS TRIGGER refuse_change`. `ALTER TABLE` holds a lock that keeps every add out until the transaction ends.

How it reads afterward:

- The order stays: numbers can have gaps, and nothing reads them as a count.
- A step that added a deleted entry adds it again, because a repeat isn't found.
- A `Replied` whose `Called` was deleted still reads back. A new one is refused.

A later migration can give the Warden a role of their own that the trigger lets through. That's a choice for the Warden.

## Version 1

| Row or finding | What I took, and the answer |
|---|---|
| ORC-060 | One place makes an engine, in UTC (`engine.py`). The transaction clock isn't carried: times are passed in |
| ORC-062 | The lesson: the row names the stage, and a type is checked on the way in. The evidence store isn't built; it's Verify's (map question 19 puts its table in the record) |
| ORC-063 | The Alembic setup and the triggers that refuse edits, rewritten. They cover the whole record (all its tables), and `TRUNCATE` and `session_replication_role` too, which version 1's row triggers didn't |
| ORC-068 | One work, one identity, and its entries, with the kind of actor (rule 11). Nothing is updated in place |
| ORCH-011 | Not ruled out here. A type that doesn't match a criterion is Verify's (rule 16). The record holds an entry's kind exactly and refuses an unknown one, which Verify's evidence check can build on |
| ARCH-012 | Ruled out by the model, not by this piece: one instance for each client, so one record for each. Nothing here keys on a client. Keeping two instances' databases apart on one server is the instance's |

| Detail rule | Answer |
|---|---|
| 1 (the write-once envelope) | Belongs to Decide and Propose, with the proposal tables. The record's part, that nothing written is changed, is kept as a test (rule 28) |
| 24 (a recognized pattern recorded as "not required") | Belongs to Decide. The model's rule 31 stands (map question 16): a machine's approval is recorded as a machine's. No approval table is built here |
| 115 (Coolify's health check off so the migration can run first; verify the served schema) | Dropped here, with the reason: no image, deploy, or health check is part of the record. The ordering lesson belongs to a release of SDS and the instance. Rule 29's check covers what happens to the data |

## Proofs

### Mutations

I made 37 mutations, each in place and put back from the saved text. **Every one made a test fail.** The eight that the handoff names:

| Mutation | Failing tests | First |
|---|---|---|
| The trigger is dropped | 42 | `test_rule_26_the_running_part_is_refused[DROP TRIGGER …]` and every owner refusal in `test_rule_28.py` |
| The role can delete | 3 | `test_rule_26_the_running_part_reads_and_adds_and_holds_nothing_else` |
| `add` reads and writes without a lock | 4 | `test_the_same_entry_twice_at_once_gives_one` |
| A conflict is taken as a repeat | 7 | `test_different_entries_at_one_key_at_once_give_one_and_one_conflict` |
| The reply check is skipped | 33 | `test_the_real_record_meets_the_contract` |
| An unknown kind is left out when read | 4 | `test_a_row_that_cannot_be_read_whole_raises_and_is_not_left_out` |
| `at` loses its zone | 142 | the conformance check, `test_an_entry_comes_back_as_it_was_added` |
| The migration check accepts a lost entry | 2 | `test_rule_29_a_migration_that_loses_or_changes_an_entry_is_failed[drops the last]` |

The other 29 included the following:

- **Triggers:** they leave out `TRUNCATE`, or a session can pass over them.
- **Locks and isolation:** the trigger takes no lock, or the server's isolation is kept.
- **The reply check:** it leaves out what a reply stood in for, or it takes a reply to no call.
- **Kinds and rows:** a subclass of a kind is taken; the guard on the way in is dropped; a read leaves fields over; the entries come in another order.
- **The migration check:** it compares without the time; it runs on anything; it runs on a copy in use or a record in service; it passes with nothing to apply; it passes an unreadable entry; or it doesn't hold the copy.
- **The schema:** it has a sixth kind of actor, a missing or blank actor, or a downgrade that loses entries.
- **Errors and leaks:** the database's error, a statement's values, or the address is shown.
- **The search path:** the trigger names its table without the schema.
- **The conformance check:** it compares without the time.

### The conformance check

It passes the real record twice, and an in-memory record that meets the contract. It fails 24 broken records on the point each one breaks. That count is 20 named ones, and one for each of four kinds that a record leaves out. The points are:

- the zone, the time, or the actor changes;
- the newest comes first;
- other work is given, something is given for no work, or one entry too many;
- the record forgets;
- a repeat is kept, or a later time replaces the first;
- a conflict is taken as a repeat, the newest is kept, or a conflict is kept and raised;
- the reply check is skipped, a reply to no call or from a wrong actor is taken, a refusal repeats the reply, or a refused reply is kept;
- an unknown kind is taken or passed over.

Four records that raise something else are couldn't check, and the error's text isn't repeated.

### At once, on real connections

Each test holds a connection open, either holding the work's lock or with an insert that isn't committed. It waits until `pg_stat_activity` shows the adds waiting on a lock. No test sleeps for a time and hopes. The tests cover the following:

- the same entry twice;
- two entries at one key;
- an order that a later commit can't change;
- an insert that's taken back;
- a repeat of an entry that isn't committed;
- another work, which doesn't wait;
- an insert past the path, which goes last;
- a server whose default is `REPEATABLE READ`.

### The conveyor on the real record

- **To finished:** work goes from Intake to finished with nothing failing, and with a round that fails at Make, at Verify, or at both. Each run includes a person, a model, a module, and a person standing in for a module that isn't built.
- **Over its budget:** work that passes its budget stops, and stays stopped.
- **Repeated steps:** after every step, the step runs again as if its entries weren't there, an hour later, and adds nothing.
- **A crash after each add:** a process that stops after every committed add ends with the same record as one that doesn't.

### Pyright and ADR-0004

Migrations and `env.py` are type-checked, and the Pyright exclude isn't widened. The directory is `src/sds/record/schema/`. They reach Alembic's operations through `cast(Operations, import_module("alembic.op"))` and `cast(EnvironmentContext, import_module("alembic.context"))`, which Pyright reads as the classes, so each call is checked.

I couldn't reproduce ADR-0004's flip on these versions: `from alembic import op` resolved in each of five runs, across a reinstall and an import. The 20 runs on the final code gave `0 errors` each time; every fourth reinstalled Alembic, and every fifth ran the migration tests between. A wrong argument to `op.execute` and an unknown operation are reported, which shows the calls are checked.

### Other checks

- **`/code-review`** raised five minor findings:
  - **Fixed:** an idle record in service could be marked as a copy. A copy now lets in only its owner.
  - **Stated:** the grants must run after each migration (choice 8); an address has to start with `postgresql://`; each add reads the whole work.
  - **Covered:** the actor kinds are a literal in the migration, and a test holds them to `ActorKind`.
- **`code-standards risk`:** high-risk, because the diff changes CI. So I ran `vendor-review`.
- **`vendor-review`,** twice. Claude and Codex ran; agy: off by configuration.
  - First run (Codex): the copy wasn't held between the check and the migration. Fixed: one transaction with a `NOWAIT` lock. `test_rule_29_nothing_else_changes_the_copy_while_it_is_checked` reproduced it.
  - Second run (Codex): it said PostgreSQL 16's `initdb` has no `-c`. It's cited, not reproduced: `initdb --help` lists `-c, --set NAME=VALUE`, and CI's database started with it.
  - Both runs (Claude): the wait for a work's lock has no limit. It's open; see concern 2.

## Files changed

- `src/sds/record/`: `__init__.py`, `access.py`, `bodies.py`, `call_bodies.py`, `conformance.py`, `copies.py`, `engine.py`, `errors.py`, `fields.py`, `migrate.py`, `migration_check.py`, `postgres_record.py`, `reply_check.py`, `rows.py`, `samples.py`, `table.py`, `times.py`, `schema/env.py`, and `schema/versions/0001_baseline.py`.
- `tests/record/`: `conftest.py` and 13 test files.
- `src/sds/orchestrator/record.py`: the docstring only.
- `src/sds/checks/word_exceptions.toml`: two entries, as HQ answered.
- `pyproject.toml` and `uv.lock`: the three pins.
- `.github/workflows/check.yml`: the PostgreSQL 16 service, pinned by digest, and the test database's address. `permissions`, the job's name, and the pinned actions are unchanged.
- This report.

## What a developer needs to know about the database (for `README.md`)

- **The variable.** The tests need PostgreSQL 16 and `SDS_TEST_DATABASE`, the address of a database whose name is `sds_test` or starts with `sds_test_`, for example `postgresql://you@localhost:5432/sds_test_you`. There's no default. With it unset, every record test errors and `tests` gives couldn't check. An address with options, or with no host, is refused.
- **The signed-in user** needs to make roles and databases. Each run makes its own: `<database>_<8 hex>_owner`, `_running`, and databases with the same prefix. It drops them at the end. A run that's stopped hard leaves them; drop only names with your prefix.
- **Sign-in.** New roles have no password, so the server has to let them in on that host (`trust`, as Homebrew's local server and CI's service do).
- **Speed.** CI's service runs with `fsync=off` and `full_page_writes=off`, which is safe only because the data is thrown away. Locally, the record's tests take 6 to 10 seconds.

## Self-review

- **Size.** The largest modules are `conformance.py` at about 150 lines and `bodies.py` at about 130. Each part does one job.
- **`samples.py` is in `src/`,** because the conformance check adds those entries. The tests use the same set, and a test holds it to every kind that the orchestrator has.
- **Each add reads the whole work's history.** It's simple, and `is_repeat` and the reply check need it. A work with thousands of entries makes each add slower, and one unreadable row stops adds for its work. That's deliberate: it's never guessed.

## Concerns

1. **`tests/orchestrator`'s in-memory record doesn't run the reply check,** which the contract's docstring now says a record does. Its file is the orchestrator's, so I didn't change it. `tests/record/test_conformance.py` has a meeting in-memory record, which could replace it.
2. **The wait for a work's lock has no limit.** A session left open holding it stops adds for that work until it ends. The work still shows as past its stage's limit, because reads take no lock. A `lock_timeout` needs a value, which is a setting (the instance's).
3. **The running part's role can insert a row past the path,** which skips the reply check and the repeat check. The database still refuses a wrong actor, gives the number, and refuses edits. Closing that needs a function that runs as the owner, with `INSERT` taken from the role. I didn't build it, because the handoff says the role can read and add.
4. **The time limit on the tests.** The tests check stops at 1,200 seconds. My earlier CI runs took about 15 minutes, before `main`'s faster proofs (#9); one passed the limit while PostgreSQL wrote every change to disk. On the merge with `main`, the tests check took 13 minutes 43 seconds in CI, of its 20. The record's tests take 6 to 10 seconds in each copy that runs them. Each area that adds tests narrows the room that's left, and that's for the checks' owner.
5. **Words not in the glossary** are used in code in their ordinary sense: "entry", "row", "copy", "mark", "number", "zone", "body", and "conformance". If the Warden wants any of them in the glossary, it's a rename only.
6. **The model changed while I worked** (sds-hq `c8628a37`, G-125): for work a directive or a house rule covers, SDS's check at Verify is the acceptance, and it's a machine's. The record holds whatever kind of `Accepted` the orchestrator has. `Accepted` still takes only a person at the client, and that's the orchestrator's.
7. **No standard covers** data modeling, idempotency, data retention, or input validation (all unpaved), or audit logging for an app.

This repository's `CLAUDE.md` doesn't disagree with any rule in the handoff.

## Rules followed

| Rule | Answer |
|---|---|
| 5 | The record keeps the order entries were added, so where work stands is read the same way each time. Nothing here moves work |
| 6 | Every stage's line is an entry of its own kind, kept whole. The conveyor test shows a line for every stage |
| 11, 21, 26, 28, 29 | See the rule tests table |
| 30 | What arrives is checked before use: an entry's kind, its fields' exact types, and a reply against its call, on the path. A row read back is checked the same way |
| 19 | Doesn't apply: nothing here reaches a member's app |
| 23 | No secret is used or stored. No error, log, or result repeats an address, a statement's values, or what an entry holds. Each is tested with a marker. The secret screen goes on the one path, in `PostgresRecord.add`, after the kind check and before the lock. It belongs with the security module (ORC-037 and ORC-200), and has no rule 23 test here |
| 3, 14, 15, 17, 33 | The versions are pinned exactly, and CI's image by digest. The rest is the instance's or a release's. A migration never runs on import, so an instance doesn't change its own data at start |
| 35 | Doesn't apply: the record doesn't act. The conveyor test runs with the stop clear |

| Build quality | Answer |
|---|---|
| 1 | One home each: the kinds (`bodies.KINDS`), what a repeat is (`entries.is_repeat`), what a reply's problem is (`calls.reply_problem`), the actor kinds (`ActorKind`, held by a test), and the table (the migration, held to `table.py` by a test) |
| 2 | Both checks give three answers. A copy that can't be read, a record that raises, no entries, or nothing to apply is couldn't check |
| 3 | 19 modules, each with one job |
| 4 | `Record` is checked by `check_record`. The migrations are checked by `check_migrations` |
| 5 | 348 tests, all run in `make check`, on a real PostgreSQL |
| 6 | No unused code. Ruff and Pyright report none |
| 7 | The area's statement, and the contract's docstring, match the code |
| 8 | `make check`, and CI |

## Standards followed

| Standard | Answer |
|---|---|
| Code Brain 4 | Each catch raises a named error, or gives couldn't check through `run_check`, with the reason inline. `from None` is used where the original message can hold an entry's contents or an address. The original type and code are kept in the message. Nothing is swallowed |
| Code Brain 5 | No address, statement value, or entry content appears in any error. Each is tested with a marker, through the whole chain |
| Code Brain 3 | No logging is added. Alembic's own logging isn't set up (no `fileConfig`), as a test shows |
| Code Brain 6 | No `print` |
| Code Brain 7 | Each error names the work, the kind, the stage, and the round |
| Code Brain 68 | The reply check, the copy check, and the migration check are each a cascade, and each unmatched case is refused by name |
| `db-access` (code-standards ADR-0004) | The migrations are type-checked without the exclude and without `type: ignore`; 20 runs gave one answer |
| Infra Brain 3 | CI's PostgreSQL image is pinned by digest (16.16) |
| Infra Brain 6 | No image is built, and no import migrates |
| Workspace invariant 17 | Upgrade, downgrade, and a downgrade that refuses are tested on PostgreSQL |
| `secrets-config`, Infra Brain 2, 591, 592, 593 | No secret, `.env` file, or token. CI's database uses `trust` on `127.0.0.1` inside the job, with no password in the file |
| Infra Brain 211 | The PR is against `main` |
| `linting-formatting`, `ci-gate`, `testing-strategy` | Ruff, Pyright, and pytest through `make check`, which CI runs |
| Code Brain 8, 9, 10, 11, 238; Infra Brain 1, 4, 5, 212, 1032 | Don't apply, as the handoff says |
