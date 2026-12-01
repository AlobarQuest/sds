Outcome: done

# Report: the proofs survive real recorded failures, and rule 2's test is listed

Branch `hq/p2-s4-rule-tests-listed`, with `main` merged at `c368479` (the record, #5). The PR, #12, is open against
`main` and isn't merged.

## What I built

1. **The proofs survive real entries.** In `tests/checks/test_make_check.py`:
   - `ALREADY` holds the list's real entries, read once from the tree.
   - `write_list` appends to the list, as `write_exception` does. Its text comes from `entry()`, which refuses
     a proof's entry that repeats a real one.
   - Each count a proof asserts is the real entries plus the proof's own. That covers the clean tree's proof, the
     listed proof, the unlisted proof, and the hook proof.
   - The blocked-test proof (`test_a_listed_rule_test_that_isnt_a_clean_failure_blocks`) asserts that only real
     entries are recorded. It doesn't assert a fixed count, because a collection error stops the whole session
     and leaves no recorded failure to count.
   - The "list anywhere else" proof writes only its own entry elsewhere, and no longer empties the real list.
2. **Rule 2's test:**
   `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`. A scripted
   Decide stage calls `what_covers`. The answer is not covered, so the stage asks the client with a `PersonCall`,
   and the client hasn't answered. The test asserts the precondition that `what_covers` says not covered. It then
   asserts that the step waits, the work stays at Decide, and Make is given nothing, which all pass today. Last,
   it asserts that the step is an alert, which fails today: a `WAITING` step's `alert` is false. The test fails in
   its call with `AssertionError: assert False is True`, not at import, collection, or setup. It imports nothing
   from `src/sds/orchestrator/record.py`. It uses the orchestrator's `flow` fixture as it is.
3. **The entry** in `src/sds/checks/recorded_failures.toml`: `step = 4`, `area = "The orchestrator"`.
4. Item 4 didn't apply: no test on `main` proves rule 2 at the orchestrator, and the new test fails.
5. `README.md` is unchanged. It doesn't describe the proofs' counts.

### The choice that decides listing (please confirm)

No source says what Decide gives back for work that nothing covers. I ran the test with each of the three ways it
could, with the current contract:

| Decide gives back | What the orchestrator does today (observed) | The test, as written |
|---|---|---|
| `FAILED` | Refuses the step: "the model doesn't say what follows: Decide failed". `alert` is true, and the work stays at Decide | Fails on `step.kind is StepKind.WAITING` |
| `NOTHING_NEEDED` | Moves the work to Make. Make runs, and the conveyor then refuses: "Make was done and Decide decided nothing" | Fails on `step.kind is StepKind.WAITING`; Make has run |
| `CALL` to the client, with no reply (chosen) | Waits: "approval has no reply yet". `alert` is false, and the work stays at Decide | Fails on `step.alert is True` |

I chose the call to the client. The orchestrator-contract report says a failure at Decide is a refusal ("a client
who refuses is among these"), and rule 2 says "waits", not "is refused". Moving on with nothing decided breaks
rule 1. Asking the client is what rule 1 needs when nothing covers the act. Under that reading, today's
orchestrator waits silently, which is what rule 2 forbids. If HQ reads a refusal as rule 2's wait, the test would
return `FAILED` and assert a refused step in place of a waiting one. It would then pass today and come off the list
under item 4.

## Tests and checks run

- **Before the fix**, with the real entry in the list and the old proofs: 14 of the 68 proofs failed, not three.
  The failures were the clean tree's proof, both listed-proof cases, the unlisted proof, five of the blocked-test
  cases, the filter, setting, and variable proofs, the hook proof, and the "list anywhere else" proof. The run
  ended `14 failed, 54 passed in 716.14s`. Overwriting the list dropped the real entry, so rule 2's test failed as
  unlisted in every cut-down copy.
- **After the fix**: the first full run of `test_make_check.py` was `1 failed, 67 passed`. The failure was the
  collection-error case. After I changed that proof's count assertion, the listed and blocked proofs ran
  `11 passed`.
- **`make check` on `222d84c`** (before the merge and the review fixes) ended `all checks: passed`:

  ```text
  tests: passed (2023 tests collected, 2022 passed: ...)
  recorded failures: 1 failed
    tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
  ```

- **`make check` on the merged tree**: its result is under "Final check".
- **The entry taken off the list**, in a scratch copy made with `git archive` (the copy left out
  `tests/checks/test_make_check.py` to save 12 minutes): `tests: failed ... test_rule_2_work_nothing_covers_waits_and_raises_an_alert failed`,
  `recorded failures: 0 failed`, `all checks: failed: tests`, and `make: *** [check] Error 1`.
- **The test made to pass, still listed**, in a second scratch copy:
  `... passed; take it off src/sds/checks/recorded_failures.toml`, `all checks: failed: tests`, and
  `make: *** [check] Error 1`. Then, in the same copy with the entry taken off: `tests: passed (1955 tests
  collected, 1955 passed ...)`, `recorded failures: 0 failed`, and `all checks: passed`.
- The two scratch copies, `/tmp/w368-off.1Iz6` and `/tmp/w368-passes.la7Q`, are still there: the command that
  removes them was denied.
- **Collected tests**: 2,022 before and 2,023 after on the pre-merge base `e689c13`. After merging `c368479`:
  2,370 without the new test, and 2,371 with it.
- `code-standards risk --repo .`: `normal`, so `vendor-review` didn't run.
- `/code-review` (medium): five findings. The disposition of each is under "Self-review".

### Final check

On the merged tree, with the record's tests given a local PostgreSQL test database (`SDS_TEST_DATABASE` naming
`sds_test_hq_w_368`, created for the run and dropped afterward), `make check` exited 0:

```text
lint: passed (163 Python files)
format: passed (163 Python files)
types: passed (163 Python files)
tests: passed (2371 tests collected, 2370 passed: ...)
recorded failures: 1 failed
  tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
areas: passed (164 files of code)
words: passed (172 files)
all checks: passed
```

Without `SDS_TEST_DATABASE`, the record's tests (merged from #5) error in setup, so the tests check is couldn't
check. That comes from #5's design, not from this change, and CI sets the variable.

## Files changed

- `tests/checks/test_make_check.py`
- `tests/orchestrator/test_rule_2.py` (new)
- `src/sds/checks/recorded_failures.toml`
- `docs/superpowers/reports/p2-s4-rule-tests-listed-report.md` (this report)

## Self-review

The `/code-review` findings, and what I did with each:

1. **Important: the test's scripted `decide` stands in for the real Decide stage.** This is accepted as a concern.
   Decide isn't built, and the handoff limits the test to the orchestrator's contract and `what_covers`. The risk
   is real: a fix that makes every waiting call an alert would turn the test green, even if the real Decide stage
   never asks the client. Step 4 has to drive the real Decide stage through this test.
2. **Nit: `covers.reason in step.reason` constrains step 4's design.** Fixed: I removed it. The handoff asks only
   that the test hold the work and raise an alert.
3. **Nit: counting against the real list couples the proofs to it.** Not changed. The handoff's item 1 asks for
   exactly this. A proof's entry is appended last, and the slice it searches covers every recorded line.
4. **Nit: the blocked-test proof lost its count check.** Fixed: it asserts that the recorded tests are a subset of
   the real entries.
5. **Nit: append instead of seeding each copy.** Not changed. This is the handoff's item 1.

## Concerns

1. **The listing depends on a reading of Decide** (the table under "The choice that decides listing"). HQ, or the
   Warden, says which outcome Decide gives for uncovered work. The `FAILED` reading makes the test pass today.
2. **The real Decide stage isn't in the test** (review finding 1). When step 4 builds Decide, the test replaces
   the scripted `decide` with it, or it proves only the conveyor's half.
3. **Today a waiting step is never an alert.** Rule 21 covers silent waits through time limits, but `Step.alert`
   is false for every `WAITING` step. Step 4 decides whether the alert comes from the step, or from the limit
   that the alert path reads.
4. **A collection error anywhere stops every test, including the listed one,** so `recorded failures` reads
   `0 failed` while the tests check says couldn't check. That's correct, but the handoff's "three proofs" was
   14: every proof that writes the list or counts recorded failures depended on the list being empty.
5. **Standards not covered by the handoff:** none found.
6. **No disagreement** between a rule in the handoff and this repository's `CLAUDE.md` or code.

## Rules followed

- **2:** The test is the rule's, written before any code, and it fails on main's code. Listed as step 4, at the
  orchestrator.
- **1:** Shapes the test: when nothing covers the act, Decide asks the client for an explicit decision, and
  nothing moves to Make (`flow.stages[Stage.MAKE].given == []`).
- **7, 8, 31:** Don't apply. The test doesn't approve, set a directive, or record an approval. Its house rules
  cover nothing, so no house rule acts.
- **5:** Asserted in part: the work stays at Decide and doesn't move on.
- **6:** Doesn't apply. No stage is skipped. The work stops at Decide.
- **21:** The concern this test raises: today, work that waits on a person is silent. Rule 2 needs the alert.
- **30, 9, 10, 16, 27, 34, 24:** Don't apply. Nothing arrives from outside, rolls out, or is accepted, released,
  made, or rotated.
- **11:** Doesn't apply. No entry is added beyond what the conveyor already adds, which names the instance.
- **28:** Doesn't apply. Nothing touches the record.
- **23:** No secret is used or written.
- **35:** Untouched. The scripted stop stays clear.
- **Build qualities:**
  - 1: the expected count has one home, the list, which `ALREADY` reads.
  - 2: the change doesn't touch the three answers.
  - 3: each helper (`entry`, `write_list`, `recorded_tests`) does one job.
  - 4: the test drives the orchestrator only through its stated contract and `what_covers`.
  - 5: the proofs ran before and after the fix.
  - 6: nothing dead is left in the proofs. In the test, `decide`'s covered branch never runs: it's there so the
    stage reads as Decide would, and the test's precondition pins the not-covered answer.
  - 8: the list's behavior is checked by `make check` itself.
  - 7: the README still says what the code does.

## Standards followed

- **Code Brain 4:** No exception is caught.
- **Code Brain 5, 3, 6:** No logging and no secrets. The one `print` in the proofs is unchanged test code.
- **Code Brain 68:** Partly. `decide` asks one question, what covers the act, but it sends couldn't check to the
  same branch as not covered. A real Decide stage has to refuse couldn't check on its own; the test pins not
  covered as its precondition, so the shortcut isn't exercised.
- **Infra Brain 211:** The branch targets `main`.
- **Infra Brain 2, 591, 592, 593:** No secret, `.env` file, or token is in any file or commit.
- **Not applicable**, as the handoff says: Code Brain 8, 9, 11, and 238, and Infra Brain 1, 3 to 6, 212, and 1032.
- **STANDARDS.md:** No suppression comment was added, and the tests prove behavior, not structure.

## PR

AlobarQuest/sds #12 (https://github.com/AlobarQuest/sds/pull/12), open against `main` and not merged.
CI's `make check` passed on `a382417` (run 46580298765), the last commit before this line, and on each earlier
push. That commit includes the merge of `main` at `c368479`.
