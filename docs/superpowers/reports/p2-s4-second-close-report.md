Outcome: done

# Report: p2-s4-second-close (W-523)

PR: AlobarQuest/sds#167, branch `hq/p2-s4-second-close`, merged with `origin/main` at `aa3fa74`.

## What I built

This is the second piece of D-153: the Warden's second close of work that is closed or cancelled
and that SDS stopped, without lifting the stop, at Watch and report.

1. **The second close is allowed, and only for that work.** `place.stop_on_ended_work(place)` is
   the one home of the predicate. It gives the stop that shows on work closed or cancelled, at
   Watch and report, in the round where the work stands. `retrying.stop_to_lift` now uses it, and
   so do `closing.refusal_to_close` and the close act's `made`. Every other refusal in
   `closing.py` stays, with its text. Only the Warden closes, as built.
2. **A named second `Closed`**, revised per HQ's answer A. `Closed` gains
   `ends_stop: int | None`: None for a first close, and the number of the stop a second close
   ends. Its name is `second_close_name(n)`: `"second"` for stop 1 and `"second <n>"` for stop n
   from 2, using `stop_name`'s numbering. That is how `Retried` names the stop it lifts.
   `stop_a_close_ends(name)` reads a row's name. `""` is a first close, so every stored row reads
   unchanged (rule 28). `second` and `second <n>` with n from 2 are second closes. Any other name
   (`second 0`, `second 1`, `second x`, `second 02`, …) raises, and the row is unreadable. There's
   no migration and no new entry kind. `Closed.second` is a property. A second close must be at
   Watch and report and must hold an account.
3. **Its entry is Watch and report's account.** `watch_and_report.branches.branches_left(given)`
   doesn't raise. It gives each round branch that has no kept reply to its latest delete try that
   is the module's own, can be read, acted on and deleted what its answer says, and says
   `DELETED` or `ALREADY_GONE`. So these all count as left: `LEFT`, couldn't check, never asked,
   no reply, a person's reply, a reply that can't be read, and a reply whose acted on or deleted
   differs. `stage_account.account_of_the_second_close` builds the fixed text from it: "Watch and
   report left the round branch X", joined with "; ", or "Watch and report left no round branch".
   Branch names are SDS's own `round_branch` names. The strict read is now one helper,
   `_read_answer`, shared by the stage's raising `_read` and the non-raising helper.
4. **The conveyor ends the work without running the stage.** `Place.closed_again` holds the
   second close that counts: the first second close whose `ends_stop` names the stop on ended
   work where the work stood. That place is read from the entries before the close, at the
   close's own stage and round. With it set:
   - `ends_at_once` is true, and the conveyor's step is `CLOSED` (`_ended_as`), also after a
     cancel.
   - `stopped` is None and `limits.past` gives None, so no stop alert and no past-limit alert
     stays raised.
   - `place.closed` stays the first close, and `place.cancelled` the cancel. `_ended` never takes
     a second close as the first end.
5. **After the second close**, a retry and a third close are refused with `CLOSED`'s text. Only
   retries before the second close lift a stop (`lifting_retries` and `where_it_stands` read
   lifts from the entries before `closed_again`). So a retry kept after it has no effect, doesn't
   restart the clock, and its act's repeat check doesn't call it stored.
6. **The close act's repeat check.** `close_the_work._Close.unstored` gives "already done" for a
   second close only when `place.closed_again` is that entry, which means it names the stop it
   would end. A second take is refused as closed and adds nothing.
7. **Samples, conformance, screen, and follow-ups.**
   - Samples: `samples._stopped_after_the_end` adds stop 3 and the second close that ends it.
   - Conformance: a new point, `_a_first_and_a_second_close_at_one_place_are_kept`, and its broken
     record `KeysACloseWithoutItsName`.
   - Secret screen: it now covers a second close's account.
   - #164's follow-ups: `RefusedRetriedError`'s docstring is fixed, and a comment in
     `_limit_counts_from` says ordinary retries are at Release and lifting ones at Watch and
     report.
   - Docstrings follow the new behavior in `closing.py`, `close_the_work.py`, `conveyor.py`,
     `retrying.py`, `retry_the_work.py`, `entries.py`'s `Closed`, `stage_account.py`, `place.py`,
     `limits.py`, and `orchestrator/__init__.py`.

### The question and HQ's answer

`/code-review` (high) found a defect in item 2 as first written. With one fixed name, a work could
hold only one second-close row, because the round never changes at Watch and report. A second close
that lost a race to a lifting retry was kept with no effect. Every later second close then collided
with it, and the act answered couldn't check for good. I asked, and HQ chose A: name the second
close by the stop it ends (`p2-s4-second-close-question-answered.md`). The race now has its own
test, which the fix passes.

## Tests and checks run

- **New tests (98).**
  - `tests/orchestrator/second_close/`:
    - `test_the_second_close.py`: closed work, cancelled work, and work first closed at Watch and
      report (the key collision case) are stored and end with no stage run and no call placed.
      Refused after a lifting retry, with no stop, and for a stop at another stage. A first close
      of stopped work that hadn't ended keeps D-150's behavior.
    - `test_rule_6.py`: the account names a branch left whose head moved, one whose delete
      couldn't check, one never asked, and one whose reply can't be read (read without raising).
      It says none was left when none was, and doesn't name a deleted or already gone branch.
    - `test_rule_21.py`: no stop or past-limit alert stays raised. A retry and a third close are
      refused. A second take does no harm. A close that lost the race to the same close is stored
      as already done. A late retry has no effect and doesn't restart the clock. A retry that lost
      the race to the second close isn't stored. Only a retry before the second close lifts a
      stop. HQ's race: a second close loses to a retry, then stop 2, then the second close of
      stop 2 counts and ends the work.
    - `test_rule_11.py`: the close names the Warden, and a client's login closes nothing.
    - `test_rule_35.py`: with the Warden's stop set, the work is read as closed, the stop isn't
      asked, nothing is added, and no module is asked.
    - `test_rule_23.py`: a secret shape in the work name is refused and not repeated. The account
      holds only SDS's branch name. The record refuses a second close whose account holds a
      secret shape, naming only its kind.
    - `test_the_entries.py`: keys, stage, account, and the `ends_stop` type.
  - `tests/record/second_close/test_rule_28.py`:
    - Rows named `""` read as first closes, with and without an account.
    - A first close is stored as before.
    - `second` and `second 2` round-trip.
    - Nine bad names are refused, `second 0`, `second 1`, `second x`, and `second 02` among them.
    - The database keeps a first close and two second closes at one place.
  - `tests/watch_and_report/test_the_branches_left.py`: the helper's twelve cases.
- **Collected count: 11,537.**
  - 11,434 at `aa3fa74`.
  - 98 new test functions and cases in the files above.
  - 1 new parametrized case in `tests/record/test_conformance.py`
    (`test_a_broken_record_is_failed_on_its_point[KeysACloseWithoutItsName]`).
  - 4 parametrized cases from the two new sample entries: `tests/record/test_rows.py` and
    `tests/record/test_rule_11.py` each parametrize one test over `every_kind`.
- **Locally.**
  - pyright: 0 errors.
  - ruff check and ruff format: clean.
  - The words, areas, secrets, secret files, pins, exception text, and recorded failures checks:
    passed.
  - Every test outside the database ones: passed.
  - The PostgreSQL tests fail on this host with `fe_sendauth: no password supplied`, the host's
    `pg_hba`. That covers `tests/record/` on the database, `tests/record/test_migrations.py`,
    `tests/record/test_rule_29.py`, `tests/record/test_engine.py`,
    `tests/instance/web/test_health.py`, and the database case of
    `tests/record/second_close/test_rule_28.py`.
  - `tests/checks/test_make_check.py` needs a clean tree with those tests passing.
  - CI is the proof for all of these.
- `code-standards risk --repo .`: **normal**, so no vendor review was needed.
- `/code-review` (high): three findings.
  - The important one, the fixed-name race, is fixed per HQ.
  - The slow re-read nit is now bounded: `_closed_again` re-reads the place before each
    second-close row, and with per-stop names there's at most one such row per stop.
  - The readers nit is under concerns.

## Existing tests changed

- `tests/record/test_conformance.py`: one broken record added, `KeysACloseWithoutItsName`, with
  its `BROKEN` entry. Nothing existing was changed.
- `tests/record/test_engine.py::test_what_the_database_says_about_a_row_is_not_repeated` and
  `tests/record/test_rule_28.py::test_rule_28_a_conflict_changes_nothing` and
  `::test_rule_28_a_correction_is_a_new_entry`: each unpacked the samples' one `Stopped`. The
  samples now hold two, since HQ asked for a stop before the second close, so each takes the first
  `Stopped` with `next(...)`. That's a samples-count change, and CI found it (these are PostgreSQL
  tests, which can't run on this host).
- No existing test pinned "closed or cancelled work stopped at Watch and report can't be closed",
  so no other existing assertion changed.

## Files changed

- `src/sds/orchestrator/`: `entries.py`, `place.py`, `closing.py`, `close_the_work.py`,
  `retrying.py`, `retry_the_work.py` (docstring), `stage_account.py`, `conveyor.py`, `limits.py`,
  `__init__.py`.
- `src/sds/watch_and_report/branches.py`.
- `src/sds/record/`: `bodies.py`, `errors.py`, `samples.py`, `conformance.py`.
  `secret_samples.py` needed no change: the screen point uses it as it is.
- Tests as listed above.

`one_act.py` didn't change: the close act overrides `made` and `unstored` in `close_the_work.py`,
as the retry act does.

## Self-review

- `_closed_again` reads the place before each second-close row with `where_it_stands` and asks
  `stop_on_ended_work`. That keeps one home for "the Warden may end this stop" (build quality 1)
  rather than a second copy of the stop rules. The cost is one prefix read per second-close row,
  bounded by the number of stops.
- `_ended_as` in the conveyor and the `closed_again` checks in `closing`/`retrying` are the only
  places that treat a second close specially. `ended` stays the first end.
- No suppression comments were added. The test helper that passes bad `ends_stop` values is typed
  `Any` instead.

## Concerns

- **Readers (HQ will carry this as a follow-up).** `instance/web/record_reply.py:95`
  (`CLOSED: place.closed is not None`) and `change_manager/pages.py:156` read only the first close,
  as the handoff says. After a second close of cancelled work, they show cancelled=true,
  closed=false, and stopped=false, so nothing there shows the Warden's second close. Per the stop
  points, they're unchanged.
- The second close isn't held by the Warden's stop: the conveyor reads the end before it asks the
  stop. That's rule 35 as built for every close, and the test pins it.

## Follow-ups

- Have the web reply and the Change Manager page show `closed_again` (above).

## Rules followed

- **5 (flow runs one way):** the second close ends the work at Watch and report. Nothing moves
  back, and the stage doesn't run again.
- **6 (every stage accounted for):** the second close's `account` is Watch and report's account,
  naming each round branch left or saying none was. The stage gets no second line (`test_rule_6.py`
  asserts `lines() == []`).
- **21 (never waits silently; a retry is safe):** no stop alert or past-limit alert stays raised
  once the work has ended. A second take of the close does no harm. A lost race is either already
  done or refused by name, never stuck as couldn't check: HQ's race test proves the latter fix.
- **25 (a module acts only on what its work names):** the second close places no call. The helper
  only reads replies.
- **30 (outside input checked):** delete replies are read strictly, and a person's reply never
  counts (rule 16). Anything unreadable counts as left. The close's arrival is checked as before.
- **11 (record names who acted):** the second close names the Warden the login checker names, and
  a client's login closes nothing.
- **28 (add only):** no row is rewritten. Old `Closed` rows named `""` read as first closes, and
  the second close is a new row under its own name. No migration.
- **23 (secrets never in the record):** the account holds fixed text and SDS's `round_branch`
  names only. The record's screen refuses a secret shape in it, and refusals name only the kind.
- **35 (Warden's stop outranks everything):** as built, ended work is answered before the stop is
  read, with no act left to hold. The test pins that nothing is added and no module is asked.
- **9, 10, 16, 27, 34, 36, 37, 18:** don't apply. The change touches no Verify check, acceptance,
  Release candidate, Make model or budget, rollback, or hosting credential. Rule 16's "a person's
  word doesn't count" is followed in the helper.

## Build qualities

1. **Every fact has one home:**
   - `stop_on_ended_work` serves the retry, the close, and `closed_again`.
   - `second_close_name`/`stop_a_close_ends` hold the naming, and build on `stop_name`/`stop_number`.
   - `_read_answer` holds the strict delete read.
   - The account texts are constants in `stage_account.py`.
2. **Couldn't check isn't "fine":** a delete that couldn't check, or a reply that can't be read, is
   named as left, never as deleted.
3. **One part, one job:** the helper reads, `stage_account` words it, the act decides, and `Place`
   reads the record.
4. **Stated contract, checked:** the record conformance point checks that a first and a second
   close at one place are both kept, and the broken record proves the point fails.
5. **Tests prove behavior, and they run:** 98 new tests and cases. CI runs the database ones.
6. **Nothing dead:** no code is left unused.
7. **Docs follow the code:** the module and class docstrings are updated, as listed.
8. **Machine-checked:** the record's conformance and screen are extended. No new standard was
   needed.

## Standards followed

- **Code Brain 5 (no secrets logged or echoed):** the account holds fixed text and branch names
  only. Refusals name kinds, never values.
- **Code Brain 4 (never swallow an exception):** `_gone` catches `CouldntCheck` by type and reads
  it as left, under a stated rule with a "Not swallowed" comment. It's never `except: pass`.
  Couldn't check is stated as left.
- **Code Brain 3 (structured logs):** no log lines were added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** ruff and pyright are clean,
  `make check` runs in CI, and there are behavior tests at each level (entry, row, helper, act,
  conveyor).

## Proof

- CI run `48885753115` on PR #167, at `dd7652d`: `make check` passed. It logged
  `tests: passed (11537 tests collected` and `all checks: passed`. The PostgreSQL record tests ran
  there.
- The earlier run `48883795375` failed 4 tests: three record tests that unpacked the samples' one
  `Stopped` (fixed as listed above), and `test_the_clean_tree_is_passed`, which followed from them.
