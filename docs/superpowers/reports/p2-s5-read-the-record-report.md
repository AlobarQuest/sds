Outcome: done

# Report: p2-s5-read-the-record

Worker W-443, branch `hq/p2-s5-read-the-record`, from `origin/main` at `cbfa5ba`.

## What I built

The instance's path for reading one client's works out of the record. It's a function, with no
route and no caller.

- `src/sds/record/read_the_record.py`: `read_the_record(record, members)`. `members` is the
  client's `Portfolio`, or `Unread`, read through `intake.members.members_in`, the same as
  `add_a_request`. The read gives out one of two things:
  - **The client's works**: a tuple of `ShownWork` and `UnreadWork`. A `ShownWork` holds the
    work's name, its member (`MemberName`, from its first entry through `place.first_entry`),
    every entry whole in the order added, where it stands (`where_it_stands`, `None` before the
    flow), and one `ShownVersion` for each `Proposed`. A `ShownVersion` holds the number,
    `ProposalVersion.content()`, `fingerprint(version)` of the stored version, and `refusal`:
    `None` (the client may answer it now), a `CantAnswer`, or `CouldntRead`.
  - **`Unread` with a reason**, for the whole read. That happens when the portfolio can't be
    read, the works can't be listed, a work is about a member that isn't in the portfolio, or a
    work's name holds a secret's shape. The reason gives only the case and the count.
- An `UnreadWork` holds the work's name, the case (`Unreadable.ENTRIES` or
  `Unreadable.FIRST_ENTRY`), and the name of the error raised, if one was. It never holds an
  entry.
- `src/sds/record/work_list.py`: the `WorkList` protocol, with `works()` and `entries(work)`.
- `src/sds/record/postgres_record.py`: `PostgresWorkList`, which meets `WorkList` and only reads.
  `works()` selects every distinct work name, and `entries` uses the existing `entries_of`.
- `src/sds/decide/answering.py`: one helper, `refusal_to_answer_version(place, entries, version)`.
  It composes `version_to_answer` and `refusal_to_answer`, so their rules have no second copy.
- `src/sds/record/__init__.py`: the docstring names the new input (a client's members) and the
  new output.

## Tests and checks run

- New tests in `tests/record/reading/`, 42 of them, all on PostgreSQL. Each test uses its own
  database (`new_database().in_service()`), because the read lists every work a record holds.
  - `test_read_the_record.py` (25 tests) covers these cases:
    - An empty record.
    - Works in first-entry order, with ties broken by name.
    - A version at Decide that may be answered, with its stored content and its fingerprint.
    - The fingerprint against `fingerprint(stored.version)`.
    - Two versions.
    - "Something happened" work before Decide asks (`NOT_ASKED`) and after.
    - A version before Decide.
    - Finished, stopped, and cancelled works.
    - A door that can't be read (`CouldntRead`).
    - A work that isn't in the flow yet.
    - Two works about other clients' members: the whole read is `Unread` with "2 works", and none
      of their names, members, or text appears.
    - The same member name under another client.
    - Members that are `Unread`, and members that aren't a portfolio.
    - Unreadable rows beside a readable work.
    - A first entry that isn't a request or a reported fact.
    - Unread works sorted after readable ones, by name.
    - Works that can't be listed (SELECT revoked).
    - Versions from a round other than Decide's.
  - `test_rule_23.py` (14 tests) uses every shape in `SECRET_SAMPLES`, built at run time:
    - An entry that holds a secret, put in around the path: the work comes back unread by name,
      and the secret isn't in the result.
    - A work name that holds a secret: the whole read is `Unread`, and the secret isn't in it.
  - `test_rule_28.py` (3 tests):
    - Both tables are the same, row for row, before and after a read that gives works, and after
      one that gives `Unread`.
    - `PostgresWorkList` offers only `works` and `entries`.
- `make check`, locally with `SDS_TEST_DATABASE` naming my database `sds_test_hq_w_443`, on the
  commit that adds this report. The full output is in the following "Final `make check`" section.
- `code-standards risk --repo .` gave `normal`, so I didn't run `vendor-review`.
- `/code-review` at medium gave five findings. The self-review section says what I did with each.

### Final `make check`

On `05c0a85`, locally, `make check` exited 0 and ended with `all checks: passed`. Lint, format,
and types passed (478 Python files), and `tests: passed (6608 tests collected, 6608 passed)`.
That's 6,566 at `cbfa5ba`, plus the 42 new tests. It also gave `recorded failures: 0 failed`,
`areas: passed (479 files of code)`, `words: passed (487 files)`,
`secrets: passed (580 files, and 1081 versions of files and 113 commits)`, and
`secret files: passed`.

CI: run 47521121952 on PR #81, at `4001fac`, gave `success`. The log reads:
`lint: passed (478 Python files)`, `format: passed`, and `types: passed`, then
`tests: passed (6608 tests collected, 6608 passed)` and `recorded failures: 0 failed`, then
`areas: passed (479 files of code)` and `words: passed (487 files)`, and ends with
`all checks: passed`. The commit after `4001fac` changes only this report.

## Files changed

- `src/sds/decide/answering.py` (one helper)
- `src/sds/record/__init__.py` (docstring)
- `src/sds/record/postgres_record.py` (`PostgresWorkList` only)
- `src/sds/record/read_the_record.py` (new)
- `src/sds/record/work_list.py` (new)
- `tests/record/reading/conftest.py`, `test_read_the_record.py`, `test_rule_23.py`,
  `test_rule_28.py` (new)
- This report

## Self-review

`/code-review` gave five findings:

1. **An unread work is given out by name, and its client is unknown.** That's HQ's choice 4, so I
   kept it. See the concerns section.
2. **A version from a round other than Decide's showed `NO_SUCH_VERSION`.** Fixed. The helper now
   gives `NOT_AT_DECIDE` whenever the version given isn't the one Decide's round holds under its
   number. That includes `NO_SUCH_VERSION`, since the version given is a stored one. I added a
   test.
3. **The read isn't one snapshot, and it makes one query for each work.** That follows HQ's choice
   2: each work is read through `entries_of`. Each work is read whole in one query, and a work
   added after the listing isn't shown until the next read. See the concerns section.
4. **`except Exception` was too wide.** Fixed. The `try` covers only reading the record, the
   screen, and `where_it_stands`. Working out the versions and the order runs outside it, so a
   bug there raises.
5. **`_order` searched for the first entry a second time.** Fixed. `_read` returns the first
   entry's `at` with the work.

## Small choices I made

- **The listing is its own class.** `PostgresWorkList` is a read-only class, separate from
  `PostgresRecord`. `tests/record/test_rule_28.py::test_rule_28_a_record_offers_nothing_but_reading_and_adding`
  asserts that `PostgresRecord` offers only `entries` and `add`. Adding `works` to that class
  would have changed an existing assertion, which is a stop point. The separate class keeps that
  assertion, and it can't add a row.
- **The read screens every entry it gives out** (`secret_screen.screen`), and it checks every work
  name with `kinds_in`. The record's own adds already refuse secrets, so this only matters for a
  row put in around the path. It's how rule 23's test holds.
- **The first entry comes from `place.first_entry`**, the one home for it. A work with no such
  entry, or with two, is `FIRST_ENTRY`.
- **Unread works come after the readable ones, by name.** They have no time that can be read.
- **The whole-read `Unread`** is `members_and_directives.coverage.Unread`, which already means
  "read only in part is unread, never a shorter list". I added no type for it.
- **Membership is checked on the pair, client and member,** never on the member's name alone.

## Concerns

- **An unread work is given out by its name, and the read can't tell whose it is.** That follows
  HQ's choice 4. If another client's work had a row that can't be read, its name would be shown.
  The name can't hold a secret's shape, because those are refused as a whole. HQ might prefer such
  works to count toward the whole-read `Unread`.
- **An answer kept before Decide's line still shows as "may answer".** `version_to_answer` and
  `refusal_to_answer` don't look at answers already kept; the `add_an_answer` path does, through
  `standing_of`. Between the client's answer and the conveyor's Decide line, a version shows as
  "may answer". A second, different answer would then be refused as `ANOTHER_ANSWER`. The
  `Answered` entry is among the entries the read gives out. `CantAnswer` has no "already
  answered" case, and adding one would change more of `answering.py` than this piece owns.
- **The read isn't one snapshot.** Each work's entries are one query, but the listing and each
  work are read at different moments.
- **`PostgresWorkList.works()` repeats a query.** It's the same `select distinct work` query as
  `migration_check.every_work_entry` (build quality 1). I don't own `migration_check.py`, so I
  didn't make it use the new method.
- **`PostgresWorkList.entries` repeats `PostgresRecord.entries`.** Both are two lines over
  `entries_of`, which stays the one home for reading a work.
- **Rule 30:** nothing from outside SDS arrives on this path. The portfolio comes from the
  instance's own settings, and it's still checked through `members_in`.

## Rules followed

- **Rule 1** (no change without a decision): not built here. The read decides, approves, and acts
  on nothing.
- **Rule 2** (SDS acts alone only where something covers the act): not built here, for the same
  reason.
- **Rule 5** (the flow runs one way): the read changes no work's place. It reports where the work
  stands and moves nothing.
- **Rule 6** (every stage is accounted for): every entry is given out whole, so every stage's line
  shows. The read adds no line.
- **Rule 7** (only the client approves): not built here. The read shows whether a version may be
  answered and takes no answer.
- **Rule 8** (house rules): not built here.
- **Rule 9** (a change that breaks the app never rolled out): not built here.
- **Rule 11** (the record names who acted): every entry is given out whole, with its actor.
- **Rule 21** (work never waits silently; a retry is safe): the read can be run any number of
  times and changes nothing. It calls no module, so there's nothing to ask again.
- **Rule 23** (a secret never appears): the read screens each entry and each work name it gives
  out, and errors are named by class only. Tested in `tests/record/reading/test_rule_23.py`.
- **Rule 24** (an exposed secret is dealt with at once): not built here. The read rotates nothing.
- **Rule 28** (SDS only adds to the record): the read adds and changes no row, and
  `PostgresWorkList` offers no way to add. Tested in `tests/record/reading/test_rule_28.py`.
- **Rule 30** (what arrives from outside is checked): nothing arrives from outside SDS on this
  path. The portfolio is checked through `members_in`, and a portfolio that can't be read is
  `Unread`.
- **Rule 31** (an approval is proven): not built here. The read computes the fingerprint from the
  stored version, the same as `add_an_answer`, so the page can show what an answer would be tied
  to.
- **Rule 35** (the Warden's stop outranks everything): not built here. A stopped work shows as
  `STOPPED`.
- **Rule 36** (a rolled-back change is held): not built here.

## Build qualities

1. **One home for each fact:** the answer rules stay in `answering.py`, with one helper added.
   The first entry comes from `place.first_entry`, the members from `members_in`, a work's rows
   from `entries_of`, and the fingerprint from `proposal_version.fingerprint`. The repeated
   listing query is under concerns.
2. **Couldn't check is never fine:** a foreign work, a secret-shaped name, members that can't be
   read, and a listing that fails each make the whole read `Unread`. An unreadable work is given
   out as unread, never dropped.
3. **One part, one job:** the protocol, the PostgreSQL class, and the read are separate. The read
   module is about 150 lines.
4. **A stated contract, checked:** `WorkList` is the contract, and `PostgresWorkList` meets it.
   The tests run the read through it, and the rule 28 test checks what it offers.
5. **Tests prove behavior and run:** 42 tests on PostgreSQL, run in `make check`.
6. **Nothing dead stays:** there's no unused code.
7. **A document says what the code does:** the area docstring and the module docstring describe
   the read as built.
8. **A standard checked by machine:** no new standard.

## Standards followed

- **Code Brain 4 (BLOCK), no silent swallow:** each `except` carries an inline reason. Each turns
  the error into a named answer: `Unread`, or `UnreadWork` with the error's class name.
- **Code Brain 5 (BLOCK), no secrets in logs:** the read doesn't log. No answer repeats an error's
  text, an entry of an unread work, or a foreign work's name or member.
- **Code Brain 3 (BLOCK), structured logs:** doesn't apply. The piece adds no logging.
- **Code Brain 7 (WARN), exceptions carry context:** the answers name the work, the case, and the
  error class. They never include an entry's text.
- **`linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff and Pyright pass in
  `make check`. The tests run on the real PostgreSQL record, with no skips or marks, and no
  recorded failures were added.
