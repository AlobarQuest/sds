Outcome: done

# Report: a refusal ends the work (D-119)

Worker W-420. Branch `hq/p2-s4-decide-refusal`, PR AlobarQuest/sds#59 (open, not merged). The branch has
`origin/main` (`ede0d02` and the later test-time merge) merged in.

## What I built

- `DecideStage.run`, given the client's refusal of the stored proposal version, gives back
  `Outcome.NOTHING_NEEDED` with the line `the client refused proposal version {n} ({fingerprint})`. The
  fingerprint is the one computed from the stored version, which the answer's fingerprint has already
  matched; it's computed once and used for both. The line has no facts, so there's no `APPROVED_BY`, and
  it never holds the answer's reason.
- The conveyor's existing path does the rest, unchanged: `next_move._forward` gives
  `MoveTo(Watch and report, accounts_for=AFTER_DECIDE)`, `_account_for` adds "nothing was needed, because
  Decide needed nothing" at Make, Verify, Release, and Watch and report, and the next step finishes the
  work. No stage after Decide runs.
- `RefusalNotSettledError` is deleted. The module docstring of `src/sds/decide/stage.py` and the "Gives
  out" of `src/sds/decide/__init__.py` say what a refusal gives out. The stage docstring keeps D-118's
  "isn't settled" for work that came in because something happened.
- `SomethingHappenedNotSettledError` and its test are unchanged.

## Tests and checks run

- **Tests first.** Commit `bbfb380` held the tests alone. All 10 new or changed refusal tests failed, each
  with `RefusalNotSettledError` raised through `StageRaisedError`; the other 43 in
  `tests/orchestrator/decide/` passed. Commit `bf01f17` made all 53 pass.
- **Tests added or changed** (all in `tests/orchestrator/decide/`):
  - `test_the_stage.py::test_a_refusal_is_a_nothing_was_needed_line_that_names_the_fingerprint` (called
    first, or answered before the first run): one Decide line, `NOTHING_NEEDED`, the exact text with the
    `sha256:` fingerprint written out, no facts, no reason, no new person call, Make not run. It replaces
    `test_a_refusal_raises_its_error_and_adds_nothing`.
  - `test_rule_1.py::test_rule_1_a_refusal_never_reaches_make`: the work finishes; Decide's only line is
    `NOTHING_NEEDED` (no done line); no line in the record has `APPROVED_BY`; Make is never moved to and
    its stage is never given anything.
  - `test_rule_6.py::test_rule_6_refused_work_has_a_nothing_was_needed_line_at_decide_and_every_later_stage`:
    one line for each stage; Decide's names the refusal; Make, Verify, Release, and Watch and report each
    hold `_account_for`'s exact text.
  - `test_rule_21.py::test_rule_21_each_step_after_a_refusal_run_again_later_adds_nothing` (two ways in):
    the record is cut before each step after the answer, the work is run again later, and the record
    comes back the same. The last cut is the finished work, so running it again adds nothing.
  - `test_rule_23.py` (new file): the line, with the stored version's real computed fingerprint, is kept by
    the in-memory record, which calls the real `sds.record.secret_screen.screen` (the same function
    `PostgresRecord.add` calls), and `screen(line)` is also called on it directly. A reason made when the
    test runs (`secrets.token_hex`) appears in the repr of no entry except the `Answered` that holds it.
  - `test_a_refusal.py` (new file): after the refusal, the steps are `RAN, MOVED, FINISHED, FINISHED`; the
    person, model, and module stations get no new call; no `Called` entry is added; no `Accepted` or
    `AcceptedByCheck` entry exists; no stage after Decide is given anything.
- **The approval is unchanged:** `test_rule_6_the_done_line_at_decide_names_the_client`, `test_rule_31.py`,
  and the done-line tests in `test_the_stage.py` pass unchanged.
- **Mutations**, each tried on the committed code and restored with `git checkout -- src/sds/decide/stage.py`:
  1. The refusal treated as an approval (the refusal branch skipped, so it returns `DONE` with
     `APPROVED_BY`): 10 tests failed (every refusal test listed in the preceding list).
  2. The reason put in the line (`...({computed}): {answer.reason}`): 3 tests failed:
     `test_rule_23_no_entry_but_the_answer_holds_the_answers_reason` and both cases of
     `test_a_refusal_is_a_nothing_was_needed_line_that_names_the_fingerprint`.
- **Collected tests:** 5117 before (on `ede0d02`), 5124 after (7 added: rule 6 +1, rule 21 +2, rule 23 +2,
  `test_a_refusal.py` +2; the stage and rule 1 refusal tests kept their counts). After the merge of
  `origin/main` the full run is 5124 too.
- **`make check`** (locally, on the final commit `0ea528b`, with `SDS_TEST_DATABASE` naming my database
  `sds_test_hq_w_420`, which I created): `all checks: passed`. Lint, format, types, and tests passed;
  `recorded failures: 0 failed`; `areas` passed (353 files); `words` passed (361 files); `secrets` passed
  (426 files, 781 versions of files, 90 commits); `secret files` passed. An earlier run failed `lint` on two
  docstring lines of 101 characters, which I shortened.
- **`code-standards risk`:** `normal`, so `vendor-review` wasn't run.
- **`/code-review`** (medium, `origin/main...HEAD`): two nits.
  1. The stage test built its expected line with the same f-string as the stage. Fixed in `0ea528b`: the
     expected line writes out `sha256:{hex}`. `Fingerprint.__str__` gives that form on purpose.
  2. The rule 23 screen test "asserts nothing about what `screen` returns". No change: `screen` returns
     `None` and raises on a secret's shape, so the test's proof is that it doesn't raise and that the line
     is in the record, which the real screen gated.

## CI

The `make check` job on `0ea528b` (run 47330243504) passed: `all checks: passed`, with 5124 tests collected
and 5124 passed, `recorded failures: 0 failed`, `words: passed (361 files)`, and `secrets: passed (426 files,
and 782 versions of files and 92 commits)`. The tests check took about 5 minutes 58 seconds in CI: `types`
reported at 12:01:06 UTC and `tests` at 12:07:04 UTC. The whole job ran from 12:00:30 to 12:07:10 UTC.
The commit that adds this report runs CI again; it changes only this file.

## Files changed

- `src/sds/decide/stage.py`: the refusal outcome; `RefusalNotSettledError` removed; module docstring.
- `src/sds/decide/__init__.py`: the "Gives out" docstring.
- `tests/orchestrator/decide/test_the_stage.py`: the refusal test's assertions; the module docstring.
- `tests/orchestrator/decide/test_rule_1.py`: the refusal test's assertions.
- `tests/orchestrator/decide/test_rule_6.py`: one test added; the module docstring.
- `tests/orchestrator/decide/test_rule_21.py`: one test added; the module docstring.
- `tests/orchestrator/decide/test_rule_23.py`: new.
- `tests/orchestrator/decide/test_a_refusal.py`: new.
- `docs/superpowers/reports/p2-s4-decide-refusal-report.md`: this report.

## Self-review

- The stage change is six lines: compute the fingerprint once, return the outcome. No new `Outcome`,
  entry kind, fact kind, `StepKind`, `next_move` branch, migration, or dependency.
- I grepped `src`, `tests`, `docs`, `README.md`, `PROJECT.md`, and `CLAUDE.md` for `D-119`, `isn't
  settled`, and `not settled`. Outside the two owned docstrings, no text says a refusal isn't settled. Old
  build reports (for example `p2-s3-skeleton-report.md`) say it of their time; they're history, and I left
  them.
- The answer is still matched to the stored version's fingerprint before the refusal is read, so a refusal
  of another fingerprint still raises `NotTheStoredVersionError`.

## Small choices I made

- The line's text: `the client refused proposal version {n} ({fingerprint})`, the handoff's example, with
  the fingerprint in `Fingerprint`'s own `sha256:<hex>` form.
- Where the new tests live: the conveyor proofs that are rule proofs are in `test_rule_6.py`,
  `test_rule_21.py`, and a new `test_rule_23.py`, as rule tests named `test_rule_<n>_...`. The stations and
  acceptance proof is in a new `test_a_refusal.py`, because it proves D-119's outcome rather than one rule.
  See the first concern for the files this touches beyond those the handoff names.
- `conftest.py` is unchanged; each new test uses the existing `flow` and `deciding` fixtures.

## Concerns

- **Files touched beyond the handoff's list.** The handoff names the refusal assertions in
  `test_the_stage.py` and `test_rule_1.py`, and new tests under `tests/orchestrator/decide/`. Beyond those:
  - `test_rule_6.py` and `test_rule_21.py` each gained one test function, its imports, and a longer module
    docstring. The repository names a rule test `test_rule_<n>.py::test_rule_<n>_...`, so a rule 6 or rule
    21 proof in this directory has to go in those existing files. No existing assertion in them changed.
  - In `test_the_stage.py` the refusal test is renamed (it no longer raises), and the module docstring
    now names the refusal line. Both go past "these assertions only".
  If HQ wants these elsewhere, the tests move without any change to the stage.
- **Who refused isn't on Decide's line.** The record shows it through the `Answered` entry, which names the
  person, so no new fact was needed and I didn't stop. If a reader later needs it on the line or as a fact,
  that's a new fact kind (choice 3's stop point).
- **Telling the client, and Change Manager's page for refused work,** are left out, as the handoff says.
  Refused work finishes with no alert or message to anyone.
- `SDS_TEST_DATABASE`'s name: the handoff asks for `sds_test_hq_<worker id>` (`sds_test_hq_w_420`), and the
  worker brief's general rule names `orchestrator_test_hq_...` for orchestrator work. This is sds, so I used
  the handoff's name. I left the database in place; it holds only test data.

## Rules followed

- **1 (no change without a decision):** a refusal gives `NOTHING_NEEDED`, never `DONE`; the work never
  reaches Make. `test_rule_1_a_refusal_never_reaches_make` proves it, and mutation 1 fails it.
- **2 (SDS acts alone only where something covers the act):** SDS takes no act on refused work; the
  conveyor finishes it with lines only. Nothing waits that needs an alert.
- **7 (only the client approves the client's work):** a refusal is the client's own answer, kept through
  the "add an answer" path; no approval is recorded for anyone.
- **8 (house rules):** not touched; no house rule applies to a refusal.
- **31 (an approval is proven, and the record says what kind it is):** no approval exists, so no
  `APPROVED_BY` fact is written (tested). The refusal line still names the exact version's fingerprint.
- **5 (the flow runs one way):** the work goes from Decide to Watch and report and finishes; nothing
  returns to Decide. A second version is out of scope; a new request is new work. `test_rule_5.py` is
  unchanged and passes.
- **6 (every stage is accounted for):** Decide's line is "nothing was needed" for work that changes nothing,
  and every later stage gets a line (`test_rule_6_refused_work_has_...`).
- **21 (work never waits silently; a retry is safe):** refused work doesn't wait; it finishes. Each step
  run again, the finished work included, adds nothing (`test_rule_21_each_step_after_a_refusal_...`).
- **30 (everything from outside is checked):** the answer is still checked by the "add an answer" path and
  matched to the stored version's computed fingerprint before the stage reads it.
- **11 (the record names who acted):** the lines are the instance's; the `Answered` entry names the person
  who refused.
- **28 (SDS only adds to the record):** the stage only returns an outcome; the conveyor adds lines. Nothing
  is edited or removed.
- **23 (a secret never appears in the record):** the line holds a version number and a fingerprint only;
  the real screen keeps it; the answer's reason appears in no other entry (`test_rule_23.py`, mutation 2).
- **24 (an exposed secret is dealt with at once):** not touched by this change.
- **35 (the Warden's stop outranks everything):** the conveyor checks the stop before each step as before;
  `test_rule_35.py` in this directory is unchanged and passes.

## Build qualities

1. **One home for each fact:** the fingerprint is computed once in `run` and used for the match and the
   line; the later stages' text stays in `_account_for` alone.
2. **Couldn't check is never fine:** `CouldntCheckError` paths are unchanged.
3. **One part does one job:** the stage only maps the answer to an outcome.
4. **Parts talk through a stated contract:** the outcome goes through `Returned` and the stage contract's
   check, which allows `NOTHING_NEEDED` with no `APPROVED_BY`.
5. **Tests prove behavior, and they run:** seven new tests, two mutations that fail them, and `make check`.
6. **Nothing dead stays:** `RefusalNotSettledError` and its imports are removed.
7. **A document says what the code does:** both docstrings are updated.
8. **A standard that matters is checked by a machine:** `make check` (lint, types, words, secrets) passed.

## Standards followed

- **Code Brain 4 (never swallow an exception):** no exception is caught; the remaining errors still raise
  by name.
- **Code Brain 5 (never log secrets):** the line names the version and its fingerprint only, never the
  reason (tested).
- **Code Brain 3 (structured JSON logs):** not applicable; no logging is added.
- **`linting-formatting`:** Ruff check and format pass.
- **`ci-gate`:** `make check` passes locally and in CI.
- **`testing-strategy`:** tests written first and committed red, behavior tested through the real stage on
  the conveyor, and mutations shown.
