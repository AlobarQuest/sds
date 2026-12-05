Outcome: done

# Report: a version that already holds an answer can't be answered (step 5, sds #81 follow-up 2)

Worker W-446, branch `hq/p2-s5-already-answered`, from `origin/main` at `6078fe8` (merged again before the final push; `main`
hadn't moved).

## What I built

- `CantAnswer` in `src/sds/decide/answering.py` has a new member, `ANSWERED = "the version already holds an answer"`.
- `refusal_to_answer_version` gives `ANSWERED` only when every earlier check passes: the version is the one
  `version_to_answer` finds, and `refusal_to_answer` gives None. It also needs `entries` to hold an `Answered` with the
  version's work, round, and number. The answer counts with or without standing. So stopped, cancelled, finished,
  not-at-Decide, decided, and not-asked work keep their own case.
- The private helper `_holds_an_answer` finds the answer. It stays in `answering.py`.
- I rewrote `refusal_to_answer_version`'s docstring. Its last sentence stated the old behavior; it now says a version that
  `entries` hold an answer to, with or without standing, can't be answered again, because the record refuses a different
  one under its key.
- No other file in `src/` changed. `refusal_to_answer`, `standing_of`, `version_to_answer`, `add_an_answer.py`, and
  `stage.py` are as they were. The wire gives `"ANSWERED"` through `record_reply._refusal_name`, with no code change.

## Tests (written first, seen failing)

`tests/record/reading/test_an_answered_version.py` (8 tests, through `read_the_record` on PostgreSQL):

- A version answered at Decide, with no Decide line yet, reads as `ANSWERED`, for an approval and for a refusal.
- An answer kept before Decide's call (work that came in because something happened) reads as `ANSWERED` once Decide
  asks.
- An answer to version 1 leaves version 2 of the same round with no refusal (`[ANSWERED, None]`).
- An answer in round 1 leaves version 1 of round 2 with no refusal (`[NOT_AT_DECIDE, None]`). I moved the work to Decide in
  round 2 by hand, because the flow never brings a work back to Decide (rule 5).
- Stopped, cancelled, and decided work with an answer keep `STOPPED`, `CANCELLED`, and `DECIDED`.

`tests/instance/web/client_paths/reading/test_an_answered_version_on_the_wire.py` (1 test): through `GET /record`, an
answered version comes out with `may_answer` false and `refusal` `"ANSWERED"`.

Before the code change, the 4 `ANSWERED` tests and the wire test failed (`AttributeError: ... no attribute 'ANSWERED'`, and
`refusal` None on the wire). The round, stopped, cancelled, and decided tests passed before and after. They guard the
order of the checks.

No existing test or assertion changed. No conftest changed: the existing fixtures (`read`, `make_flow`, `record`) and
helpers (`asked_for`, `something_happened`, `called`, `proposed`, `requested`, `WHO_ANSWERED`) covered every case.

## Checks run

- `make check` with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_446` (my own database, local PostgreSQL), after
  the lint fix at `4418cf0`, with this report committed: 6,847 collected, 6,847 passed. The count before this
  piece was 6,838; this piece adds 9 (8 + 1).
- Area run before `make check`: `pytest tests/record/reading tests/instance/web/client_paths/reading tests/decide`: 238
  passed.
- `code-standards risk --repo .`: `normal`, so `vendor-review` didn't run.
- `/code-review` (medium) on `origin/main...HEAD`: no blocking finding. It found one nit, covered under concerns.

Final `make check` lines:

Local, with the report committed on top of `4418cf0`, exit 0:

```
lint: passed (498 Python files)
format: passed (498 Python files)
types: passed (498 Python files)
tests: passed (6847 tests collected, 6847 passed: ...)
recorded failures: 0 failed
areas: passed (499 files of code)
words: passed (507 files)
secret files: passed (3 patterns of secret files)
all checks: passed
```

CI on the PR, run 47538799315 on `aaeb20d`, job `make check` passed in 6m38s. Its lines:

```
lint: passed (498 Python files)
format: passed (498 Python files)
types: passed (498 Python files)
tests: passed (6847 tests collected, 6847 passed: ...)
recorded failures: 0 failed
areas: passed (499 files of code)
words: passed (507 files)
secret files: passed (3 patterns of secret files)
all checks: passed
```

The commit after `aaeb20d` changes only this report, to add these lines. PR: https://github.com/AlobarQuest/sds/pull/84 (not merged).

## Files changed

- `src/sds/decide/answering.py`
- `tests/record/reading/test_an_answered_version.py` (new)
- `tests/instance/web/client_paths/reading/test_an_answered_version_on_the_wire.py` (new)
- `docs/superpowers/reports/p2-s5-already-answered-report.md` (this report)

## Self-review

- The new check sits after `refusal_to_answer` returns None, so a place refusal always wins over `ANSWERED` (choice 3).
- The helper matches on work, round, and number, not on `Answered.key`. Both identify the same answer, because an
  `Answered` is always at Decide and its name is its number. Matching on the version's own fields reads without building a
  key.
- I made one small choice: the record-level test file has a local `answered` helper that builds the entry by hand, as
  `tests/decide/test_the_door_something_happened.py` does. The add-an-answer path never stores an answer that the new
  cases need, such as one kept before Decide's call.

## Concerns

- The code review's nit: for an answer kept before Decide's call, the read gives `ANSWERED`, but an answer sent through
  the add-an-answer path is refused as `NOT_ASKED`, because `standing_of` judges the kept answer by the entries before it.
  This split is what handoff choices 2 and 4 ask for (the read says `ANSWERED` either way; `standing_of` and
  `add_an_answer.py` don't change). So I left it. The client sees a version they can't answer either way, but the two
  paths name different reasons. The module docstring's "one kept before that call has no effect" is still true of Decide's
  judgment, so I didn't change it. HQ may want a later piece to make the path name the same reason.
- None of the standards are left unmet, and the change touches no concern the Standards section doesn't cover.

## Rules followed

- **1** (no change without a decision): unaffected. The read stops offering an answer the record would refuse; it doesn't
  decide anything.
- **2** (SDS acts alone only where something covers it): doesn't apply; the read takes no act.
- **7** (only the client approves): kept. The change only reports that the client's own answer is already there.
- **8** (house rules): doesn't apply.
- **31** (an approval is proven, and says what kind): unaffected; no answer is added or changed.
- **5** (the flow runs one way): kept. The round-2 test builds that state by hand, to prove an earlier round's answer
  doesn't count; the flow itself doesn't go back.
- **6** (every stage is accounted for): unaffected.
- **21** (work never waits silently; a retry is safe): kept. `standing_of` is unchanged, so a resent same answer still
  finds the kept one; the add-an-answer tests pass unchanged.
- **30** (what arrives from outside is checked): unaffected; the read takes no input from outside that it didn't before.
- **11** (the record names who acted): unaffected.
- **28** (SDS only adds to the record): kept; the read writes nothing.
- **23** (a secret never appears): kept; no secret involved, no log line added.
- **24** (an exposed secret is dealt with): doesn't apply.
- **35** (the Warden's stop outranks everything): kept. Stopped work reads as `STOPPED`, not `ANSWERED`, which a test
  proves.

## Build qualities

1. One home: the member's name is the only wire value, through the existing `_refusal_name`; no closed list of names.
2. Couldn't check: a version whose door can't be read still gives `CouldntRead` before the new check runs.
3. One job: the helper answers one question and is private to `answering.py`.
4. Stated contract: `refusal_to_answer_version`'s docstring states the new answer; the wire test checks the contract.
5. Tests prove behavior and run: 9 new tests, seen failing first, all run under `make check`.
6. Nothing dead stays: nothing is left unused.
7. Documents say what the code does: the docstring sentence stating the old behavior is rewritten; no other `src/`
   docstring stated it.
8. A standard checked by a machine: lint, format, types, words, and areas ran under `make check`.

## Standards followed

- **Code Brain 4** (never swallow an exception; a refusal is an answer by name): the new case is a named `CantAnswer`
  member, and nothing is caught.
- **Code Brain 5** (never log secrets): no log line added.
- **Code Brain 3** (structured JSON logs): no log line added.
- **Code Brain 8** (no internals to a caller): only the member's name, `"ANSWERED"`, reaches the wire.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: Ruff lint and format pass, `make check` passes, and the
  tests are behavior tests through the read and the route.
