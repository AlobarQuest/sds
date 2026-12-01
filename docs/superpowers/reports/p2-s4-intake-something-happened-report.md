Outcome: done

# Report: Intake's "something happened" door stores a reported fact (D-102)

Worker W-384. Branch `hq/p2-s4-intake-something-happened`, from `origin/main` at `2cf45a4`. Before the
push I merged `origin/main` at `3cdfde5` (W-383's Bitwarden store, #27); nothing conflicted. PR: https://github.com/AlobarQuest/sds/pull/28 (open, not merged).

## What I built

- **The door** (`src/sds/intake/something_happened.py`): `something_happened(record, members,
  reported) -> IntakeAnswer`, stated as the `SomethingHappened` protocol. A `ReportedFact` holds the
  member (`MemberName`), the fact's name, what happened, the `Actor` who reported it, and when. The
  door checks it, builds one `Reported` entry, and adds it through `MemberRecord.add`, which is the
  only call it makes on the record. It stores the fact and decides nothing else.
- **Three answers** (`src/sds/intake/answers.py`): `Taken.STORED`, `Taken.REFUSED` with a
  `Refusal` by name, or `Taken.COULDNT_CHECK` with a reason. Neither `Taken` nor `IntakeAnswer` can
  be read as true or false. The refusals are `NOT_WHOLE`, `CANT_BE_KEPT`, `A_SECRET`,
  `NOT_A_MEMBER`, and `A_CONFLICT`.
- **The checks, in order:**
  1. The fact is a `ReportedFact`. Each field has its exact type (`type(x) is`), each text isn't
     blank, the actor's kind is an `ActorKind`, and the time passes `check_time`. Anything else is
     refused `NOT_WHOLE`, naming the field and never its value.
  2. The record's own screen (`sds.record.secret_screen.screen`) runs on the entry. A secret's shape
     is refused `A_SECRET`, and the reason names only the shapes' kinds. A zone the record can't
     keep is refused `CANT_BE_KEPT`. `sds.checks.secret_shapes` stays the one list of shapes.
  3. A NUL, or half of a surrogate pair, in a text column of the row (client, member, name,
     actor's name) is refused `CANT_BE_KEPT`. So is a text in the record's key (client, member,
     name) over 512 UTF-8 bytes; the key's columns are read from the record's own unique
     constraint. PostgreSQL refuses each of these, so past the door each retry would be couldn't
     check. `test_the_record_itself_cant_keep_a_nul_in_a_name` and
     `test_a_long_random_fact_name_is_refused_before_the_database_refuses_it` show it.
  4. The client's members: a `Portfolio` read whole, or `coverage.Unread`. Unread, or of any other
     shape, gives couldn't check. A member not in the list is refused `NOT_A_MEMBER`.
  5. `record.add`: a conflict (`ConflictError`) is refused `A_CONFLICT`, and the record's own
     `SecretInEntryError` and `CantBeKeptError` are refused `A_SECRET` and `CANT_BE_KEPT`
     (`test_what_the_record_refuses_is_refused_by_name`, on a record that raises each). Any other
     error the record raises, such as `NotAddedError` for a database that doesn't answer, gives
     couldn't check naming the error's type and never its text. Only an `add` that returns gives stored.
- **Retries** (rule 21): the same fact sent again, at any time, is stored again and adds nothing,
  because the record takes it as a repeat.
- **The conformance check** (`src/sds/intake/conformance.py`, build quality 4):
  `check_something_happened(door, record, client) -> Result`. It has eight points, each run on a
  member of its own through the record's `check_points`, and each confirms what the record holds
  afterward. The points are: a fact is stored; a repeat is stored once; a conflict is refused as a
  conflict; another member is refused; unread members give couldn't check; a record that gives no
  answer gives couldn't check; a wrong field is refused; and a secret's shape is refused and not
  repeated.
- **The area's statement** (`src/sds/intake/__init__.py`): "Gives out" says only what this piece
  builds.

## Tests and checks

- `tests/intake/`: 85 tests in total. They're split across `test_rule_11.py`, `test_rule_23.py`,
  `test_rule_28.py`, and `test_rule_30.py`; `test_conformance.py`, which covers the door in memory
  and on PostgreSQL, and nine broken doors; and `test_something_happened.py`, which covers the three
  answers, repeats, conflicts, unread members, and an unreachable PostgreSQL record, each on both
  records.
- The rule tests were committed before the code: `4b90c98` holds the tests only, and `a8131fd` adds
  the door.
- Collected tests: 3136 before and 3213 after on `2cf45a4`. After merging `3cdfde5`, it's 3205
  before (main's own count) and 3290 after. Every new test is in `tests/intake/`.
- `make check`, locally, on the merged tree: `all checks: passed` (3290 collected, 3289 passed,
  and rule 2's one listed test recorded as failed). The `words` and `secrets` checks both passed.
  Locally I used a throwaway PostgreSQL 16 server under `/tmp`, with the database
  `sds_test_hq_w_384`.
- CI: `make check` passed on run 46713999181, at `32807ba` (the last code change), in 12m32s. It
  ended `all checks: passed`, with `words` and `secrets` passed and 3290 tests collected. The tests
  check took 11m55s, from 18:23:15 to 18:35:10 UTC. An earlier run (46708585916, before the
  key-length check) took 8m32s for the tests check. Only this report changed after `32807ba`.
- The recorded-failures list is unchanged: it keeps rule 2's one listed test only.
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium): three findings, all nits.
  - The door could raise, not answer, when a time zone raises. Fixed in `736be17`:
    any zone that raises is refused, and a fact that stops being readable gives couldn't check.
    Both paths are tested.
  - A secret's shape is refused before the members are read. That's on purpose, and the rule 23
    test pins it: no reason names an arriving value, so an unlisted member with a secret can't
    leak.
  - `Unread.reason` is shown in the answer. That's on purpose: `Unread`'s contract says its reason
    holds no secret, and `coverage.what_covers` shows it the same way.

### Mutations

Each mutation was applied to `src/sds/intake/something_happened.py`, `tests/intake` was run, and the
file was restored from a copy.

| Mutation | Result |
|---|---|
| A repeat answered refused (a conflict when the member has any entry) | 10 failed |
| An unread member list answered stored | 9 failed |
| A secret's shape repeated in the answer | 10 failed |
| A blank fact name reaching the record (blank check removed) | 8 failed |

The counts are from the final code, after the key-length check was added.

## Files changed

- `src/sds/intake/__init__.py`: the area's statement.
- `src/sds/intake/answers.py`, `src/sds/intake/something_happened.py`,
  `src/sds/intake/conformance.py`: new.
- `tests/intake/conftest.py`, `test_rule_11.py`, `test_rule_23.py`, `test_rule_28.py`,
  `test_rule_30.py`, `test_conformance.py`, `test_something_happened.py`: new.
- This report.

Nothing outside `src/sds/intake/` and `tests/intake/` changed, except this report.

## Self-review

- **The record's test setup.** `tests/intake/conftest.py` imports `InMemoryMemberRecord`, `server`,
  and `database` from `tests/record/conftest.py` without editing it. `server` and `database` are
  re-registered there, through `__all__`, so the intake tests get a PostgreSQL record. The intake
  tests' session makes its own roles and database, with names of their own, and drops them after.
- **Small choices the model leaves open:**
  - A fact refused for what it holds is refused whatever the members list says, because a refusal
    is final and a retry can't change it.
  - What arrives is stored as it is, with no stripping of whitespace.
  - The member arrives as `MemberName`, the record's own key. The client's members arrive as a
    `Portfolio`, which already holds one client's members only.
  - A refusal's reason never names an arriving value. Only a secret refusal adds the shapes'
    kinds.
  - The door takes `members` and `reported` typed as `object`, as `coverage.Known` does, because
    they arrive from outside and the door checks them.
- **A length limit on the key's texts only.** PostgreSQL refuses a key past its index's limit
  (about 2,700 bytes): a 3,000-character random fact name got couldn't check on every retry. So the
  door caps each of the key's texts (client, member, fact name) at 512 UTF-8 bytes, version 1's
  limit for a reference. That's a small choice of mine, named `KEY_TEXT_BYTES`. What happened, and
  the actor's name, have no limit, because the database keeps a long one.
- **No logging.** The door adds no log lines, so Code Brain 3 doesn't apply.

## Version 1's detail rules

- **52** (ADR-0021: a fact that happened is kept append-only, with no lifecycle; a decision lives
  elsewhere). **Kept.** The door stores the fact and decides nothing. The fact has no state to
  change, and a correction is a new entry (`test_rule_28_*`). The rule's split of the signal
  ledgers, and its alert homes (amendments 1 to 4: alert-hub, outcome alarms, and the server's own
  errors), belong to other pieces. I read `0021:9-244` and `0026:43-210` at orchestrator
  `origin/main`.
- **58** (ADR-0026 and OA-117: a fact that recurs takes a new key each run, so that a re-runnable
  reporter doesn't stop on a conflict; a later fact never rewrites an earlier one; an outside
  reporter writes through one path only). **Kept** in part:
  - The key is the member, the kind, and the fact's name. A fact that recurs takes a new name
    (`test_the_next_nights_fact_is_a_new_entry`). ADR-0021 amendment 1 gives the reason: a reporter
    without a key for each run stops on a conflict.
  - ADR-0026 amendment 2: a fact is never invalidated, and there's no supersession. Kept as rule
    28: a correction is a new entry, and the first stays.
  - A different fact under a stored name is refused as a conflict and changes nothing
    (`test_rule_28_a_different_fact_under_a_stored_name_changes_nothing`).
  - The door has one path into the record, `add` (`test_rule_28_the_door_calls_nothing_on_the_record_but_add`).
  - **Dropped:** joining a fact to a change-manager record, and keeping a correlation id. Starting
    work from a fact is left out on purpose.
- **345** (RP-96: a backup run sends one best-effort fact, as a reporter role, from its exit trap).
  **Dropped.** It assumes one estate, a bearer for the reporter on the client's host, and the HTTP
  route, all left out of this piece. What carries over is that resending is safe: a retry gives
  stored and adds nothing. I read RP-96 from its row in `findings/architecture-decisions.md` and
  `findings/invariants.md`, not from vps-backup's `CLAUDE.md`, which the handoff doesn't give me.

Version 1's `ObservationSource.last_seen_at` (ORC-066), its closed list of reporters (ORC-065), its
idempotency key, its enumerated types, statuses, and severities, its URL check, and its digest check
are all dropped. Each describes what a fact means or who may send it, not whether what arrives is
whole. Its timezone check, its non-blank checks, its refusal of a changed fact under the same key,
and its refusal of a secret's shape are kept, as rules 30, 21, 28, and 23.

## Concerns

- **No HTTP route** (version 1's ORC-064, `POST /api/v1/observations`). The model gives the instance
  three paths, all for Change Manager, and doesn't say how a reporter outside the instance is
  proven. Until it does, only code in the instance can report a fact.
- **The record doesn't refuse a NUL or half of a surrogate pair** in a text column itself: PostgreSQL
  does, and the record answers `NotAddedError`, which reads as "try again". The door refuses these
  by name first, from the record's own row (`MEMBER_ROWS.row_of`). The home for this check is the
  record, which I wasn't to change. A later record piece could refuse them as `CantBeKeptError`, and
  the door's check would then go. The same holds for the 512-byte cap on the key's texts: the
  record's index sets the real limit, and the record is where that limit belongs.
- **Rule 4's test** (`tests/orchestrator/test_rule_4.py`) is unchanged. The door stores a fact and
  starts no work, so it doesn't touch the one front door for work.
- **Standards the handoff doesn't cover:** none found.

## Rules followed

- **4 (one front door):** A reported fact enters only through this door in Intake's area, and the
  door starts no work. Rule 4's test is in `tests/orchestrator/` and is unchanged, as the handoff
  says.
- **5 (the flow runs one way):** Doesn't apply. The door moves no work between stages.
- **6 (every stage is accounted for):** Doesn't apply. The door adds no stage line, because a fact
  isn't a piece of work.
- **11 (the record names who acted):** Every stored entry names its `Actor`, of any of the five
  kinds, and a fact with no actor is refused (`tests/intake/test_rule_11.py`). The same fact from
  another actor is a conflict, so a second reporter can't take it over.
- **21 (a retry is always safe):** The same fact sent twice, or later, gives stored both times and
  one entry (`test_a_fact_sent_again_is_stored_again_and_adds_nothing`, on both records, and the
  conformance point `_a_repeat_is_stored_once`). Time limits and alerts don't apply to a synchronous
  door.
- **23 (a secret never appears in the record or a log):** Every secret sample in every field is
  refused `A_SECRET`. The test checks that the value is in neither the answer's `repr` nor the
  captured logs, and that the record was never called (`tests/intake/test_rule_23.py`). A record
  error's text is never repeated. The samples are built when the test runs, from
  `sds.record.secret_samples`.
- **24 (an exposed secret is dealt with at once):** Not built here. Its test is step 6's (the plan's
  step 3 table), and the choices in its setting aren't settled. A fact that holds a secret's shape
  is refused and not stored; the door doesn't rotate it, tell the client, or apply a setting.
- **28 (SDS only adds to the record):** The door calls only `add` on the record, and a test reads
  its source to show it. A conflict, and every refusal, leave the record as it was. A correction is
  a new entry, and the first stays (`tests/intake/test_rule_28.py`).
- **30 (everything from outside is checked before it's used):** Each field's exact type, blanks,
  the time's zone, what the record can't keep, and the members list are each checked before the
  record is called (`tests/intake/test_rule_30.py`, with a spy record that shows no call).
- **35 (the Warden's stop):** Doesn't apply. The door acts on no lane; storing a fact isn't acting
  on a member.
- **Build qualities:**
  1. The secret shapes, the screen, the time check, `Unread`, `Portfolio`, and the key all come
     from their one home.
  2. The door has three answers, and couldn't check is never stored.
  3. Each file has one job and is under 190 lines.
  4. The `SomethingHappened` contract has its conformance check.
  5. The tests run in `make check`, on PostgreSQL too.
  6. Nothing dead stays.
  7. The area's statement says what the code does.
  8. No new standard is added.

## Standards followed

- **Code Brain 4 (BLOCK, never swallow silently):** Each catch turns the error into couldn't check,
  or into a refusal by name, and says so in a comment, as `coverage.what_covers` does. A record
  failure is never stored.
- **Code Brain 5 (BLOCK, never log secrets):** The door logs nothing. No reason repeats an arriving
  value, and the rule 23 test checks both the answer and the captured logs.
- **Code Brain 3 (BLOCK, structured JSON logs):** Doesn't apply: the door adds no logging.
- **Roads `secrets-handling` and `db-access`:** The roads have no rules. No credential is used, and
  the test values are built at run time. The tests use only this run's own PostgreSQL database, on
  a throwaway server under `/tmp`.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff and Pyright are clean, and
  `make check` is the gate. Each rule's test was written and committed before its code, and the
  mutations show the tests catch the four named faults.
