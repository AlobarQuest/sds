Outcome: done

# Report: a stuck entry's text names no single cause (p2-s4-stuck-said)

PR: https://github.com/AlobarQuest/sds/pull/156 (not merged). Branch `hq/p2-s4-stuck-said`, merged with
`origin/main` `82ecc70` (already up to date before each push).

## What I built

1. **`Stuck.said`** (`src/sds/orchestrator/entries.py`) now returns
   `stuck at <stage>; why is in the record, in the reply to the call <call_name>`. For example:
   "stuck at Release; why is in the record, in the reply to the call merge". It names no cause, so
   it is true for a GitHub refusal (D-127), a landlord refusal (D-143), and a moved head (D-147).
   Its docstring now reads: "The stage and the call, and nothing any reply said: the reply holds why."
   The alarm (`instance/alarm.py`) and the conveyor's steps read `said` unchanged.
2. **`record/conformance.py`**: the label now reads "a retry that names neither a stuck entry nor a
   reply at Release in its place". The label's meaning changed, because it used to name only stuck
   entries. So I renamed the case from `_a_retry_naming_no_stuck_entry_is_refused` to
   `_a_retry_naming_nothing_in_its_place_is_refused`. I chose the shorter name because the longer one
   went past the line limit. The case's body and behavior are unchanged.
3. **Docstrings**: `tests/orchestrator/stuck/test_rule_28.py` (lines 1 to 4) and
   `tests/record/test_retried.py` (lines 1 to 2) now say that a retry is refused when it names
   neither a stuck entry nor a Release reply in its place (HQ decisions D-127, D-144, D-145).

Tests that pinned a changed text were updated to the new text, and no others:
- `tests/orchestrator/stuck/test_the_entry.py::test_it_says_the_stage_and_the_call_and_not_the_reply`
- `tests/instance/stuck/test_the_alarm.py::test_its_alert_names_the_work_the_stage_and_the_call`
- `tests/record/test_conformance.py`: three expected substrings in the broken-record table
  (`SkipsTheRetriedCheck`, `TakesAStuckEntryOfTheNameAnywhere`, `RepeatsTheRetriedCallName`) now
  match the new label's tail.

I left the refusal text "it names no stuck entry" in the fake `TakesARetryOnlyOfAStuckEntry`
(`tests/record/test_conformance.py:194`) alone. It is a fake record's own refusal and not the
label, and it describes that fake accurately.

## Proof

- CI run **48762403232** (PR #156, head `b8c5d6a`): `success`.
  - `tests: passed (11105 tests collected, 11105 passed: …)`. The collected count equals the
    11,105 at `82ecc70`.
  - `recorded failures: 0 failed`
  - `words: passed (848 files)`
  - `exception text: passed (839 files of Python)`
  - `all checks: passed`
- The run on the head that holds this report is in the PR's checks. That commit adds only this file.
- Local `make check` (`SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_515`):
  - lint, format, types, recorded failures (0), areas, words, secrets, secret files, pins, and
    exception text all passed.
  - tests showed `11105 tests collected`. The tests check failed only on
    `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. Its nested run hits this
    host's PostgreSQL refusal of the roles the record tests create (`fe_sendauth: no password
    supplied`). Run directly, `tests/record` gives the same connection errors on this host. This is
    the host limit already recorded in `p2-s4-release-head-moved-stuck-report.md`. CI's PostgreSQL
    accepts those roles, and every test passed there.
- `code-standards risk --repo .`: `normal`, so no vendor review was needed.
- `/code-review` (low): no findings.
- `ruff check` and `ruff format --check`: clean.

## Files changed

- `src/sds/orchestrator/entries.py`
- `src/sds/record/conformance.py`
- `tests/orchestrator/stuck/test_the_entry.py`
- `tests/instance/stuck/test_the_alarm.py`
- `tests/record/test_conformance.py`
- `tests/orchestrator/stuck/test_rule_28.py`
- `tests/record/test_retried.py`
- `docs/superpowers/reports/p2-s4-stuck-said-report.md` (this report)

## Self-review

- `said` is built only from `self.stage.value` and `self.call_name`, so no reply's words can reach
  it. `test_its_alert_copies_none_of_the_replys_words_or_the_steps` still passes.
- No behavior changed apart from the text of `Stuck.said`. The conformance case's body is the same.
  The rename touches only its definition and its entry in `POINTS`.
- No other test pinned the old text (`git grep` for "GitHub refused the merge at" and "its reason is
  in" under `src` and `tests` found only the two tests I updated).

## Concerns

- **"stuck at Release" appears twice in the alarm's message**: "work-a is stuck at Release: stuck at
  Release; why is in the record, in the reply to the call merge". The handoff asks `said` to say the
  stage, and the alarm's prefix stays. Any `said` that names the stage repeats it after that prefix,
  so I couldn't avoid the repeat within `said` alone. I kept the handoff's example text. Removing the
  repeat needs a change in `instance/alarm.py`, for example a message made from the prefix plus
  "why is in the record, in the reply to the call <call>". That file is outside this handoff's scope.
- The local PostgreSQL tests can't pass on this host, as described under Proof. The handoff's "no
  password is needed" holds only for `devon`.
- The docstring for the test `test_rule_28_a_retry_naming_no_stuck_entry_is_refused_and_nothing_is_added`
  and its name still say "no stuck entry". The test exercises a retry in another round with no stuck
  entry or reply there. Its name wasn't in scope, so I left it.

## Rules followed

- **5** (the flow runs one way): no flow change. Only text changed.
- **6** (every stage accounted for): unaffected. The stuck entry is still recorded at Release.
- **21** (work never waits silently): the stuck alarm still fires. Its text now states the stage and
  the call without a possibly wrong cause.
- **30** (outside input checked before use): no reply's text reaches `said`. It is built from the
  entry's own checked fields.
- **9, 10, 27, 36** (rollback, acceptances, exact candidate, held rollbacks): not touched by this text
  change.
- **11** (the record names who acted): unchanged. `Stuck` stays an instance's entry and `Retried`
  stays the Warden's.
- **28** (the record only adds): unchanged. The conformance case still proves a retry with nothing in
  its place is refused and adds nothing. Its label now says so.
- **18** (no instance holds the hosting credential): not touched.
- **23** (a secret never appears in a log or the record): `said` holds no reply text, so a landlord's
  or GitHub's words can't leak through the alarm.
- **35** (the Warden's stop outranks everything): not touched.

## Build qualities

1. One home per fact: the reason stays only in the reply. `said` points to it and copies none of it.
2. "Couldn't check" isn't "fine": the alarm's couldn't-check path is unchanged. The text no longer
   claims a cause the record didn't establish.
3. One part, one job: the change sits in one property and one label.
4. Stated contract, checked: the conformance label now states the contract that the check enforces.
5. Tests prove behavior and run: the updated tests pin the new text, and CI ran all 11,105 tests.
6. Nothing dead stays: no code was left behind. The old name is gone everywhere outside the
   historical reports.
7. A document says what the code does: `said`'s docstring, the conformance label, and the two test
   docstrings now match the code.
8. A standard checked by a machine: the words and exception text checks passed.

## Standards followed

- **Code Brain 5** (no secrets echoed): `said`, the label, and the refusals hold no reply text and no
  secret.
- **Code Brain 4** (never swallow an exception): no handler was added or changed.
- **Code Brain 3** (structured logs): no log line was added.
- **linting-formatting**: Ruff check and format are clean.
- **ci-gate**: `make check` passed in CI (run 48762403232).
- **testing-strategy**: only the tests that pin a changed text were updated. No test was skipped,
  marked, or added to recorded failures.
