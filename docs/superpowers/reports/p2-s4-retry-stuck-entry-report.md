Outcome: done

# Report: the Warden's retry of stuck work, first piece: the entry and Release after it (p2-s4-retry-stuck-entry, W-480)

Branch `hq/p2-s4-retry-stuck-entry`, from `3884e9b`. `origin/main` was still at `3884e9b` when I merged
it before the push, so the merge brought in nothing.

## What I built

- **The entry, `Retried`** (`src/sds/orchestrator/entries.py`, choice 1). It's by the Warden alone
  (`by_whom = {WARDEN}`). It's refused at any stage but Release ("the Warden retries only at
  Release") and without a call name ("a retry names the call of the stuck entry it retries"). It
  holds `call_name`, the call name of the `Stuck` it retries, and its key's name is that call name,
  so one retry answers one stuck entry and a repeat is a repeat. It holds no text of its own. Its
  docstring says it isn't a failed round, so the round and rule 37's count don't move.
- **The record's refusal** (choice 2).
  - `src/sds/record/retried_check.py`, `refusal_of_retried`: refused when no `Stuck` of its call
    name is at its work, stage, and round. The refusal is `NAMES_NO_STUCK` and repeats neither the
    entry nor its call name.
  - `src/sds/record/errors.py`: `RefusedRetriedError`.
  - `PostgresRecord.add` and the test record's `add` (`tests/orchestrator/conftest.py`, its own
    `check_retried` method, so broken records can override it) both run it after the repeat check.
  - The record's contract (`src/sds/orchestrator/record.py` docstring) says so.
  - Conformance (`src/sds/record/conformance.py`): a new point,
    `_a_retry_naming_no_stuck_entry_is_refused`. It keeps a call, a reply, and a `Stuck` of the same
    call name in round 1, then adds the `Retried` in round 2, so a record that matches on the name
    alone is caught. It checks the refusal's kind, that it doesn't repeat the call name, and that
    nothing is kept.
  - `src/sds/record/bodies.py`: `Retried: Kind(_no_body, _retried)`; its call name is the row's
    name. `src/sds/record/samples.py`: `every_kind` holds a `Retried` after the `Stuck` it names.
  - No migration: the `kind` column is text.
- **Where the work stands** (choice 3, `src/sds/orchestrator/place.py`).
  - `retried_here(entries, stage, round)` gives the Warden's retries at a stage and round. It's the
    one home of the count: `Place.stuck` reads their call names, and Release takes the length.
  - `Place.stuck` is the last `Stuck` here whose call name no `Retried` here names. The conveyor's
    `_waits_for_the_warden` is unchanged, and stops answering `STUCK` once the work is retried.
  - `_last_here`, used only by the old `stuck`, is removed (build quality 6).
- **Release after a retry** (choices 4 and 5, `src/sds/release/stage.py`). `_call_name(given)` gives
  `PUT` when the round holds no retry, and `f"{PUT}, after the Warden's retry {k}"` otherwise. `run`
  passes it to `this_round.tries`, so each retry has up to `TRIES` tries of its own. Nothing else in
  `run` changed. After a retry: GitHub's own refusal gives a new `Stuck` on the new name; the branch
  moved gives the failed line and the work goes round again; done and already there raise
  `NotBuiltError` with `AFTER_THE_MERGE`.
- **Docstrings** (choice 6): `release/stage.py`'s module docstring (one sentence on the retry's call
  name), `Stuck`'s docstring (one sentence: the retry answers it), `Place`'s `stuck` paragraph, and
  `wardens_paths.py`'s sentence, which says the retry is in the record and Release, and its route
  isn't built yet.

## Tests and checks run

Each test was written before its code, and each new file failed on `3884e9b`: every one imports
`Retried` or `RefusedRetriedError`, which didn't exist (`ImportError: cannot import name 'Retried'
from 'sds.orchestrator.entries'`). Rule 11's count assertion (17 to 18) failed there too.

New and changed tests:

- `tests/orchestrator/stuck/test_the_retry.py`: refused at every other stage, refused with a blank
  or missing call name, its key, retried work isn't stuck, Release runs again in round 1, a later
  `Stuck` makes it stuck again, a retry answers only the `Stuck` it names, a repeat adds nothing.
- `tests/orchestrator/stuck/test_rule_11.py`: `test_rule_11_only_the_warden_retries_stuck_work`,
  `test_rule_11_every_other_actor_is_refused_a_retry` (each of the four other kinds),
  `test_rule_11_the_retry_names_the_warden`.
- `tests/orchestrator/stuck/test_rule_28.py`:
  `test_rule_28_a_retry_naming_no_stuck_entry_is_refused_and_nothing_is_added`,
  `test_rule_28_the_same_retry_again_adds_nothing`.
- `tests/orchestrator/test_rule_11.py`: the kind count, 17 to 18, the one pre-authorized change.
- `tests/record/test_retried.py`, on both records (in memory and PostgreSQL): its row comes back
  whole, its row's name is the call name with no body, a row at another stage can't be read, it's
  added after the `Stuck` it names, it's refused by name with nothing added when only a reply, a
  `Stuck` under another call name, a `Stuck` in another round, a `Stuck` of another work, or nothing
  is kept, the refusal doesn't repeat the call name, a repeat is a repeat.
- `tests/record/test_conformance.py`: four broken records, each failed on the new point:
  `SkipsTheRetriedCheck`, `TakesAStuckEntryOfTheNameAnywhere`, `RepeatsTheRetriedCallName`,
  `KeepsARefusedRetry`. `test_the_real_record_meets_the_contract` runs the point on `PostgresRecord`.
- `tests/release/retried/` (new, its own `conftest.py` with a station that answers by call name,
  since the shared `Releasing.station` raises on a name that isn't a try of `PUT`):
  - `test_the_conveyor.py`: the call after retry 1 is named `"<PUT>, after the Warden's retry 1"`
    and the module is asked again; the retry is in round 1 with no new move; GitHub's own refusal
    again gives a new `Stuck` on that name; a second retry's call is `"..., retry 2"`; a retry's
    couldn't check is asked again as `"..., retry 1, try 2"`; a branch-moved reply gives the failed
    line and the move to Make in round 2; done and already there raise `NotBuiltError` with
    `AFTER_THE_MERGE`, adding nothing.
  - `test_rule_35.py`: `test_rule_35_the_stop_holds_retried_work`, for a stop and for an unreadable
    switch: three steps, each `HELD`, nothing added, the module not asked again.
  - `test_rule_37.py`: `test_rule_37_a_retry_leaves_the_round_and_the_models_count`: after a retry
    and a second refusal, the work is at Release in round 1, `model_calls` and `cost` are unchanged,
    and Make was visited once.

Mutations, each made on the committed code and reverted with `git checkout`:

| Mutation | Caught by |
|---|---|
| (a) `Place.stuck` ignores `Retried` (the call-name filter made `True`) | 9 tests, including `tests/orchestrator/stuck/test_the_retry.py::test_retried_work_isnt_stuck` and `tests/release/retried/test_the_conveyor.py::test_release_asks_the_write_again_under_the_retrys_name` |
| (b) Release's call after a retry keeps the name `PUT` | 7 tests, including `tests/release/retried/test_the_conveyor.py::test_release_asks_the_write_again_under_the_retrys_name` and `::test_a_second_retry_has_a_name_of_its_own` |
| (c) the record takes a `Retried` that names no `Stuck` (`refusal_of_retried` returns None) | `tests/orchestrator/stuck/test_rule_28.py::test_rule_28_a_retry_naming_no_stuck_entry_is_refused_and_nothing_is_added`, every refusal case in `tests/record/test_retried.py` on both records, and `tests/record/test_conformance.py::test_the_real_record_meets_the_contract` |

Checks:

- `code-standards risk --repo .`: `normal`, so no vendor review was run.
- `/code-review` (medium) on `3884e9b..HEAD`: four nits, no bugs. What I did with each is under
  Self-review and Concerns.
- `make check`, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_480` on the local server: 9,122 tests collected, 9,121 passed. The one failure was
  `tests/checks/test_make_check.py::test_a_copy_leaves_out_only_the_proofs`, because this report was
  untracked during the run (I wrote it while the run went). Every other check passed: lint, format,
  types, recorded failures (0 failed), areas, words, secrets, secret files, pins.
- The final `make check`, after committing this report: `all checks: passed`, 9,122 tests
  collected and 9,122 passed (base: 9,057, so 65 new). No timing-only failure appeared, so nothing
  was rerun.
- PR #118's CI, run 47784122296: `make check` passed, `all checks: passed`, 9,122 tests collected
  and 9,122 passed.

## Files changed

- `src/sds/orchestrator/entries.py`: `Retried`; one sentence in `Stuck`'s docstring.
- `src/sds/orchestrator/place.py`: `retried_here`, `_stuck`, the `stuck` paragraph; `_last_here`
  removed.
- `src/sds/orchestrator/record.py`: the contract's docstring.
- `src/sds/release/stage.py`: `_call_name`, its use in `run`, one docstring sentence.
- `src/sds/record/retried_check.py` (new), `errors.py`, `postgres_record.py`, `bodies.py`,
  `samples.py`, `conformance.py`.
- `src/sds/instance/web/wardens_paths.py`: the module docstring's sentence.
- `tests/orchestrator/conftest.py`: the test record's `check_retried`.
- `tests/orchestrator/test_rule_11.py`: the count.
- `tests/orchestrator/stuck/`: `conftest.py` (`retried_entry`), `test_rule_11.py`, `test_rule_28.py`,
  `test_the_retry.py` (new).
- `tests/record/`: `test_retried.py` (new), `test_conformance.py`.
- `tests/release/retried/` (new): `conftest.py`, `test_the_conveyor.py`, `test_rule_35.py`,
  `test_rule_37.py`.
- This report.

## Self-review

- **The count's home.** `this_round.py` imports `place.py`, so the count can't live in
  `this_round.py` and serve `where_it_stands`. It lives in `place.py` as `retried_here`, and both
  `Place.stuck` and Release read it.
- **`Place.stuck` filters by call name, not position.** It's the last `Stuck` whose call name no
  `Retried` names, as choice 3 says. The conveyor can't raise a second `Stuck` while one stands, so
  the two readings agree on every record the conveyor makes.
- **The name counts retries, not the retried call** (review nit 3). Choice 4 sets the name from k,
  the number of retries in the round. The record admits a retry only of a `Stuck` that exists, and
  the conveyor raises a new `Stuck` only after the last one is retried, so k grows by one with each
  retry. A stuck entry on a later try (`PUT, try 2`) is retried as `"PUT, after the Warden's retry
  1"`, which is a new call with fresh tries, as intended.
- **The orchestrator's package docstring** (review nit 4) says the Warden may close stuck work. It's
  still true, so I left it; it isn't my file.
- **No dead code:** `_last_here` had one user, and went with it.
- **Words:** `make check`'s words check passed on every new name and docstring.

## Concerns

- **Retried work is past its time limit at once (rule 21).** `limits.past` measures from
  `place.arrived_at`, and a retry adds no `Moved`, so stuck work that waited past Release's limit is
  still past it after the retry, until Release ends. That's an alert, not a stop, but it may be a
  false one. `limits.py` isn't mine; HQ may want the limit measured from the retry.
- **A window where the Warden can't close retried work** (review nit 2). After a retry and before
  Release's call has a reply that gives a new `Stuck`, the work isn't stuck and didn't come to the
  Warden, so `closing.py` refuses to close it. If Release then raises (`NotBuiltError` after a merge
  that landed, which waits on D-134, or `CouldntCheckError` after the last try), the work stands
  with no stuck entry and no way to close it. Choice 3 says that's intended; I raise it for the
  route piece and D-134.
- **A retry after a close or a cancel** (review nit 1). The record takes a `Retried` on work that's
  already closed, since its check reads only the `Stuck`. The close still wins on the conveyor, so
  no work moves, but the record holds both. The handoff gives the route's refusals for retry to the
  next piece, which is where this belongs.
- **Work stuck again many times.** Nothing bounds the number of retries in a round; each is the
  Warden's own act. I see no need for an alert yet, since every retry is a person's choice.
- I wrote the first `make check` log to a file directly under `/tmp` (`/tmp/w480-check-1.log`), not
  in a new `/tmp` directory as the handoff says. Later logs went in a new directory. I deleted that
  one file, which I made.

## Rules followed

- **Rule 5 (the flow runs one way):** a retry runs Release again in the same round; nothing returns
  to Decide. A moved branch after a retry goes round again at Make, as before.
- **Rule 6 (every stage is accounted for):** the retry adds no stage line and skips nothing; Release
  still ends with its own line or a stuck entry.
- **Rule 9 (a change that breaks the app never rolled out):** unchanged; a retry doesn't change what
  Release puts live.
- **Rule 10 (two acceptances):** `_check_accepted` runs first on every Release run, retried or not.
- **Rule 11 (the record names who acted):** `Retried.by_whom` is the Warden alone; the three rule 11
  tests and the kind count (18) prove it.
- **Rule 18 (no instance holds the full hosting credential):** doesn't apply; no credential is read.
- **Rule 21 (work never waits silently; a retry is safe):** each retry has its own `TRIES` tries,
  and the record's checks make a repeated retry a repeat. The time-limit concern is listed.
- **Rule 23 (a secret never appears in the record):** the entry holds no text; the refusal repeats
  neither the entry nor its call name (`test_the_refusal_doesnt_repeat_the_call_name`, the
  conformance point).
- **Rule 25 (a module acts only on what its work names):** the call after a retry is made by the
  same `_put`, with the member alone and nothing to delete.
- **Rule 27 (the exact candidate Verify checked):** unchanged; the candidate and base come from the
  same `_candidate` and `_releasable`.
- **Rule 28 (only adds to the record):** the retry is a new entry; a refused one adds nothing, and a
  repeat adds nothing (rule 28 tests and `tests/record/test_retried.py`, on both records).
- **Rule 30 (everything from outside is checked):** the reply after a retry is read by the same
  strict `_read`.
- **Rule 35 (the Warden's stop outranks everything):** `test_rule_35_the_stop_holds_retried_work`.
- **Rule 36 (a rolled-back change is held):** doesn't apply; nothing is rolled back here.
- **Rule 37 (a model's budget):** `test_rule_37_a_retry_leaves_the_round_and_the_models_count`.

## Build qualities

1. **One home:** the retry count lives in `place.retried_here`; Release and `Place.stuck` read it.
   The refusal's words live in `retried_check.NAMES_NO_STUCK`.
2. **Couldn't check isn't fine:** the conformance point gives couldn't check if the record raises
   something else, through `check_points`.
3. **One part, one job:** the check is its own module beside `stuck_check.py`.
4. **A stated contract, checked:** the record's contract names the refusal, and the conformance point
   checks both records against it.
5. **Tests prove behavior and run:** every test runs in `make check`, and the three mutations are
   each caught.
6. **Nothing dead stays:** `_last_here` is removed.
7. **Documents say what the code does:** the four docstrings the handoff names, and the record's
   contract.
8. **A standard is checked by a machine:** no new standard is added.

## Standards followed

- **Code Brain 4 (never swallow an exception):** `RefusedRetriedError` is raised by name from both
  records; no handler catches it.
- **Code Brain 5 (never log or echo secrets or whole bodies):** the refusal repeats neither the entry
  nor its call name; tests check it on both records and through conformance.
- **Code Brain 3 (structured JSON logs):** no log line is added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff and the type check pass in
  `make check`; tests were written first; no suppression comment is added.
