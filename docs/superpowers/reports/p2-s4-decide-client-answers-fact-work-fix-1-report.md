Outcome: done

# Build report: the client answers work that something happened to start, fix round 1 (sds PR #65)

Worker W-428. Fix round 1 of 2 for W-426's PR, on branch `hq/p2-s4-decide-client-answers-fact-work`, fast-forward
on its head `172bd19`.

## What I built

HQ's review found that `tests/orchestrator/decide/something_happened/test_a_refusal.py` proved the work finishes
and that no later stage was given it, but not that each later stage holds its line. I added the following
assertions to that test, after its existing ones, which I kept unchanged:

- Every stage has its `StageLine`: `lines` is keyed by stage, and `list(lines) == list(Stage)`.
- Make, Verify, Release, and Watch and report each have
  `(Outcome.NOTHING_NEEDED, "nothing was needed, because Decide needed nothing")`.

The shape matches `tests/orchestrator/decide/test_rule_6.py`'s
`test_rule_6_refused_work_has_a_nothing_was_needed_line_at_decide_and_every_later_stage` for the request door. The
test reuses its existing `after_decide` tuple for the later stages.

### Commits this round

- `260a992` Prove each later stage holds its line when the client refuses at "something happened" (the test).
- `fabb121` Add the build report for fix round 1 of D-118 piece 3b.
- The commit that records CI's result in this report.

Before committing, `git log 172bd19..origin/hq/p2-s4-decide-client-answers-fact-work` printed nothing, so no later
commit existed. Another worktree (`hq-W-426`) has the PR branch checked out, so I committed on my own branch from
`origin/hq/p2-s4-decide-client-answers-fact-work` and pushed `HEAD:hq/p2-s4-decide-client-answers-fact-work`. I didn't
merge `origin/main`: the branch already holds `8a35448` through W-426's merge `e835b82`.

## Mutation run

In this worktree only, I changed `src/sds/orchestrator/conveyor.py`'s `_account_for` two ways, ran the test after
each, and restored the file with `git checkout`:

1. Skip writing Verify's line (`if stage is Stage.VERIFY: continue` in the loop). The test failed on
   `list(lines) == list(Stage)`: "At index 4 diff: Release != Verify; Right contains one more item: Watch and report".
2. Change the line's words (`"needed nothing"` to `"needed nothing at all"`). The test failed on the later stages'
   `(outcome, line)` assertion: "nothing was needed, because Decide needed nothing at all" !=
   "nothing was needed, because Decide needed nothing".

After each restore, `git diff src/` was empty, and the test passed again (1 passed).

## Tests and checks run

| Command | Result |
|---|---|
| `uv run pytest tests/orchestrator/decide/something_happened/test_a_refusal.py` before the mutations | 1 passed: the assertions hold against the code as it is. |
| The same test under each mutation | 1 failed each time, as described in the preceding section. |
| `SDS_TEST_DATABASE=postgresql://postgres@127.0.0.1:5432/sds_test_hq_w_428 make check` | `all checks: passed`. `tests: passed (5417 tests collected, 5417 passed)`, `recorded failures: 0 failed`, `words: passed (393 files)`, `secrets: passed`, `secret files: passed`, lint, format, types, and areas passed. |
| `/code-review` (low) on `260a992` | No findings. |
| `code-standards risk --repo .` | `normal`. |

I didn't run `vendor-review`: this round is test-only, as the handoff says, and the risk verdict is `normal`.

CI's run 47379754341 on `fabb121` (the test and this report's first version) passed. Its checkout line reads
"Merge fabb121… into 8a35448…", and its `make check` gave `tests: passed (5417 tests collected, 5417 passed)`,
`recorded failures: 0 failed`, `words: passed (393 files)`, and `all checks: passed`. The commit that adds this
paragraph changes only this report; its own CI run is in the PR's checks.

## Files changed

- `tests/orchestrator/decide/something_happened/test_a_refusal.py` (5 lines added).
- `docs/superpowers/reports/p2-s4-decide-client-answers-fact-work-fix-1-report.md` (this report).

No file under `src/`, `recorded_failures.toml`, or `word_exceptions.toml` changed.

## Self-review

- The added lines use only names the test already imports (`StageLine`, `Stage`, `Outcome`), and words the
  existing rule 6 test already uses; the words check passed.
- The test keeps its `[line] = ...` read of Decide's line, so a second Decide line still fails it, which the dict
  alone would hide.
- Both mutations show the two new assertions each fire on their own failure: a missing line, and a wrong line.

## Concerns

None.

## Rules followed

- **Rule 1, 2, 7, 31 (Decide):** no behavior changed. The test still proves the client's refusal, tied to the
  fingerprint of proposal version 1, is what gives Decide's line.
- **Rule 5:** the test still proves nothing returns to Decide: the work finishes at Watch and report, and no stage
  after Decide was given it.
- **Rule 6:** this round's point. The test proves every stage has a line, and each stage after Decide says nothing
  was needed, so no stage is skipped when the client refuses at this door.
- **Rule 8, 12, 24, 35:** don't apply; this round touches no house rule, secret, or stop.
- **Rule 11:** no change; the lines are written by the instance, as before.
- **Rule 21:** no change; the test runs the conveyor's steps to the end, with no waiting.
- **Rule 23:** the test adds no secret, token, or answer reason to any line or output.
- **Rule 28:** the test only reads the record.
- **Rule 30:** no change to what arrives from outside.

## Build qualities followed

1. The expected line is the same fixed text the request door's rule 6 test checks; the conveyor holds the one source
   of it.
2. Not affected: no check's answer changed.
3. The test stays one test of one behavior, readable in one sitting.
4. Not affected: no contract changed.
5. The review's point: the test now proves the behavior, and the mutations show it fails when the behavior breaks.
6. Nothing dead added; the test reuses `after_decide`.
7. The test's docstring already says each later stage is accounted for, and now the test checks it.
8. Not affected.

## Standards followed

- **Code Brain 4:** no exception handling added.
- **Code Brain 5:** no secret, token, or request body in any line or assertion.
- **Code Brain 3:** not applicable; no logging added.
- **Code Brain 8:** the lines checked are fixed words.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format passed in `make check`, and the
  test is behavioral, proven by mutation.
