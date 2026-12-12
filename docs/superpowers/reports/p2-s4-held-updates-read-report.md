Outcome: done

# Report: a read of a member's standing holds on dependency updates (D-156 change 1; the hold, piece H3b)

Worker W-537. Branch `hq/p2-s4-held-updates-read`, from `f263010`, with `origin/main` (`cae7eee`, sds #180) merged in.

## What I built

`src/sds/orchestrator/held_updates.py`, a new module. Nothing calls it yet.

- `HeldUpdate`: a frozen dataclass with `work`, `round`, `dependency` and `new`.
- `held_updates_of(work, entries)`: the pure part. It gives one `HeldUpdate` for each round that has a `Held` and no
  `Lifted` at that round, in round order. A close or a cancel doesn't lift a hold. The update is the `(name, new)`
  pair from the `ProposalVersion.dependency` values on the work's `Proposed` entries. If no version names a
  dependency, the work gives nothing.
  - It raises `HoldUnreadError` when a held work's versions name more than one `(name, new)` pair. Versions that
    differ only in the old version count as one update.
  - It also raises `HoldUnreadError` when a held work has no readable first entry (`place.first_entry`).
  - The error has typed fields: `work`, `round` and `why`, which is a `HoldUnread` enum. Its text names only the
    work and the round.
  - Like `where_it_stands`, it refuses entries that belong to another work, with a `ValueError`.
- `ReadsHeldUpdates`: a Protocol with one method, `held_updates(member: MemberName)`, shaped like
  `ReadsVersionLimits`. H3c joins it at Propose.
- `HeldUpdatesOnTheRecord(work_list)`: meets the Protocol from a `WorkList`.
  - It reads every work's entries, so any entry that can't be read raises. It never catches an error.
  - It skips a work whose first entry names another member (client and name).
  - For every other work, it calls `held_updates_of`. That includes a work that names no member: a held one can't
    be ruled out, so it raises.
  - It gives the results sorted by work, then round, so two reads give the same answer.
  - It adds and changes nothing. No method was added to `Record` or `WorkList`.
- The module docstring says what goes in and what comes out. It says nothing calls the module yet (H3c joins it at
  Propose), and that "the same new version" isn't matched here (D-159).

The tests are in `tests/orchestrator/held_updates/`: a `conftest.py`, five rule-test files (`test_rule_11`, `21`, `28`,
`30`, `36`), `test_held_updates_of.py` for the pure part, and `test_held_updates_on_the_record.py` for the member part.
- Works are built by hand, entry by entry, from `sds.record.samples` actors and versions. The dependency's name and
  versions are made up.
- The member-part tests run twice, through a `work_list` fixture: once on an in-memory double (`InMemoryRecord` plus
  `works()`), and once on `PostgresWorkList` in a fresh database for each test. A fresh database matters because the
  read lists every work in the record.
- The PostgreSQL fixtures `server`, `new_database` and `insert` are imported from `tests/record/conftest.py`, as
  `tests/intake/conftest.py` does. No fixture name shadows another.

## Tests and checks run

- **Rule tests first.** I wrote every test before the module. Against the base, all seven test files failed to
  collect with `ModuleNotFoundError: No module named 'sds.orchestrator.held_updates'`, so every rule test failed
  before the code existed. Two `test_rule_11` constructor cases (`Held` or `Lifted` by the wrong actor raises) test
  the entries' existing behavior. They failed at the base only because their file imports the new module.
- **`tests/orchestrator/held_updates`, unchanged config:** 48 passed and 19 errored. Every error is the host's
  `fe_sendauth: no password supplied`: the record's own roles (`owner`, `running`) can't log in over TCP here. The 19
  are:
  - `test_held_updates_on_the_record.py`: all 11 `[on PostgreSQL]` cases.
  - `test_rule_11.py`: `test_rule_11_a_stored_hold_by_another_makes_the_read_raise` and
    `test_rule_11_a_stored_lift_by_another_makes_the_read_raise`.
  - `test_rule_21.py`: `test_rule_21_a_work_whose_entries_cant_be_read_makes_the_read_raise` and
    `test_rule_21_reading_twice_gives_the_same_answer[on PostgreSQL]`.
  - `test_rule_28.py`: `test_rule_28_the_read_adds_and_changes_no_row`,
    `test_rule_28_a_read_that_raises_adds_and_changes_no_row`, and
    `test_rule_28_the_read_leaves_every_works_entries_as_they_were[on PostgreSQL]`.
  - `test_rule_36.py`: `test_rule_36_the_members_read_gives_closed_and_cancelled_held_work[on PostgreSQL]`.

  CI is the proof for these.
- **The same tests, all roles as `devon`:** 67 of 67 passed. To show the PostgreSQL cases work before CI does, I ran
  them with a throwaway pytest plugin in a `/tmp` directory. It patches `Database.address`, for that run only, to
  connect every role as `devon`. The plugin wasn't committed and has been deleted.
- **`tests/record` and `tests/orchestrator`, all roles as `devon`:** 123 failures, and the same 123 on the base
  (`f263010`, run in a temporary detached worktree that I then removed). The two lists of test ids are identical, and
  none is in `held_updates`. These are role and permission tests that behave differently as a superuser. No fixture
  setup error came up.
- **`make check`** (final run on the committed tree, with `SDS_TEST_DATABASE` set): lint, format, types, words,
  areas, secrets, secret files, pins, exception text and recorded failures all passed. `tests` failed. The only
  failures are the host's `fe_sendauth` errors, on this branch's PostgreSQL tests and the existing record tests that
  log in as their own roles. `tests/checks/test_make_check.py::test_the_clean_tree_is_passed` also fails, as a consequence: it runs `make
check`, whose tests step meets the same errors. So locally the run ended `all checks: failed: tests`. A full pytest
run gave 1105 failures and errors. I checked samples outside this change (`test_migrations`, `test_health`); they show
the same `fe_sendauth` error. The 19 in `held_updates` are the PostgreSQL cases listed above. CI is the proof.
- **Collected count:** 12462 at `f263010`. After the merge of `origin/main`, the base is 12477 (sds #180 added 15).
  With this change it's 12544: +67, all of them new tests here. No test is skipped or marked.
- **`code-standards risk`:** `normal`, so `vendor-review` wasn't needed.
- **`/code-review` (medium):** it gave 3 nits.
  - Fixed: another member's held work with two updates made every member's read raise, though its member is known.
    The read now skips a work whose first entry names another member. A work with no member still raises. A test
    proves the fix: `test_another_members_work_with_two_updates_doesnt_make_the_read_raise`.
  - Not changed: holds and lifts are paired by round, not by order in the record. A `Lifted` is the Warden's alone,
    and `lift_the_hold` adds one only where a `Held` stands. Judging order is the record's job, not this read's.
  - Not changed: the `round` parameter names, which follow the codebase's convention (`Entry.round`).

## Files changed

- `src/sds/orchestrator/held_updates.py` (new)
- `tests/orchestrator/held_updates/conftest.py` (new)
- `tests/orchestrator/held_updates/test_held_updates_of.py` (new)
- `tests/orchestrator/held_updates/test_held_updates_on_the_record.py` (new)
- `tests/orchestrator/held_updates/test_rule_11.py`, `test_rule_21.py`, `test_rule_28.py`, `test_rule_30.py`,
  `test_rule_36.py` (new)
- `docs/superpowers/reports/p2-s4-held-updates-read-report.md` (this report)

No other file changed. There is no import cycle: the module imports `sds.orchestrator.entries`,
`sds.orchestrator.place`, `sds.record.member_entries` and `sds.record.work_list`, as `conveyor.py` already does from
`sds.record`.

## Self-review

- Pairs are compared on `(name, new)` only, so versions that differ only in the old version give one update. The
  handoff says "more than one different dependency or new version". A test pins this.
- A held work's first-entry check runs before the dependency check. So held work with no member raises even when its
  versions name no dependency: the handoff says "a work held with no readable first entry raises".
- `_member_of` runs twice for a work that may be the member's: once to filter, and once inside `held_updates_of`. The
  pure function needs it on its own, and the cost is one pass over entries already in memory.
- The read lists every work in the record and reads each one. The handoff excludes a query by member and a new
  index, so its cost grows with the whole record. That's for H3c or later to weigh.

## Concerns

- Locally, the PostgreSQL tests can't log in as the record's roles (the host's `pg_hba`). I proved them with a
  temporary patch that runs every role as `devon`. The proof of the role grants is CI.
- The rule 11 test proves the read relies on the record's own entries in two ways. Building a `Held` or `Lifted` by
  the wrong actor raises. A stored row of either by the wrong actor makes the read raise `UnreadableEntryError`. The
  read itself checks no actor.
- No disagreement with `CLAUDE.md`. No concern falls outside the handoff's Standards section.

## Rules followed

- **5 (the flow runs one way):** the read moves no work and joins nothing to the conveyor.
- **6 (every stage is accounted for):** doesn't apply. The read writes no line and no stage runs it yet.
- **21 (work never waits silently; a retry is safe):** a work the read can't see makes it raise, never "not held".
  That covers an unreadable entry, two updates, and held work with no member. Reading twice gives the same, sorted
  answer. `test_rule_21.py` proves this.
- **30 (what arrives from outside is checked):** the dependency's name and versions arrived from a registry or a
  report. They were checked when the `Proposed` entry was made (`Dependency`). No error repeats them; errors name
  only the work and the round. `test_rule_30.py` proves this.
- **9 (a change that breaks the app can be rolled back):** doesn't apply directly. The read serves the hold that
  follows a rollback.
- **36 (a rolled-back change is held):** a hold stands until a `Lifted` at its own round. A lift of one round doesn't
  lift another round. Closed and cancelled held work still give their update. `test_rule_36.py` proves this.
- **11 (the record names who acted):** only a `Held` by the instance and a `Lifted` by the Warden exist. The read
  relies on the record's own entries, and an entry by any other actor can't be read, so the read raises.
  `test_rule_11.py` proves this.
- **28 (SDS only adds to the record):** the read adds and changes no row, including when it raises. Its class offers
  only `held_updates`. `test_rule_28.py` proves this.
- **23 (a secret never appears in a log or the record):** no error text repeats an entry's body, and no log line was
  added.
- **35 (the Warden's stop outranks everything):** doesn't apply. The read takes no act.

## Build qualities

1. **Every fact has one home:** the member is read through `place.first_entry`, and the version limit's Protocol
   shape is reused. Nothing is copied.
2. **Couldn't check is never fine:** every case where the read can't tell raises. None gives "no holds".
3. **One part does one job:** a pure function for one work, and a small class for the member. The module is 116
   lines.
4. **Parts talk through a stated contract:** `ReadsHeldUpdates` is the contract. A test calls the class through it.
5. **Tests prove behavior, and they run:** 67 tests, none skipped or marked.
6. **Nothing dead stays:** the module is new and fully used by its tests. H3c joins it.
7. **A document says what the code does:** the module and the Protocol docstrings say what the read takes, gives and
   raises, and what it leaves to H3c and D-159.
8. **A standard that matters is checked by a machine:** `make check`'s lint, types, words and exception text checks
   ran on the change.

## Standards followed

- **Code Brain 5 (BLOCK; never echo secrets or bodies):** no error text holds an entry's body or a dependency's
  values.
- **Code Brain 4 (BLOCK; never silently swallow an exception):** nothing is caught. Unreadable entries and unreadable
  holds raise.
- **Code Brain 3 (BLOCK; structured JSON logs):** no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and pyright pass. The `make
  check` gate ran. Behavior tests cover the pure part on its own and the member part on both work lists.
