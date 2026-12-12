Outcome: done

# Report: Release reads the app's health address before it merges, fix round 1

PR: [sds #172](https://github.com/AlobarQuest/sds/pull/172), from `hq/p2-s4-release-health-before-fix-1`. It replaces
#170, which is closed with "Replaced by #172 (fix round 1)." The full fix round is the "Fix round 1" section of
`docs/superpowers/reports/p2-s4-release-health-before-report.md`; this is the summary.

## What I built

- My branch was fast-forwarded to #170's head `626bde3`. The guard denied `git reset --hard`. My branch's start
  (`5b4e8f3`) is an ancestor of `626bde3`, so `git merge --ff-only` gave the same result.
- **The cause (confirmed).** The conveyor's `_needs_the_release_part` now needs the footprint part on every Release
  step of work whose first entry names its member. Three test fixtures ran the shared `Flow`, which joins no part
  reader, on work whose first entry names `member-1`. So the work was refused at the first Release step
  (`NO_RELEASE_PARTS`), before acceptance was asked or round 2's Verify line was read.
- **The fix.** Each of these fixtures now builds its flow with `tests/release/conftest.py` `reading_flow()`, which
  gives the member's part as `DoesntDeploy`:
  - `tests/decide/conftest.py` `flow`
  - `tests/instance/web/client_paths/conftest.py` `make_flow`
  - `tests/record/reading/conftest.py` `make_flow`
- **One more failure than HQ listed.** #170's run had eight failures, not seven: 11,828 of 11,836 passed. The one
  missing from the list is `tests/record/reading/test_read_the_record.py::test_a_finished_work_is_given_and_cant_be_answered`.
  It has the same cause, and the same fix in the third fixture.

## Tests and checks run

- Locally against PostgreSQL, `test_finished_work_is_refused` passes.
- The other six tests in HQ's list, and the eighth, log in as their own roles, so locally they fail with
  `fe_sendauth`. I ran each one's flow setup in memory on the plain `Flow` and on the reading flow. The plain `Flow`
  refuses at Release; the reading flow reaches the state each test expects.
- Local `make check` (`SDS_TEST_DATABASE=…/sds_test_hq_w_528`):
  - Every check except `tests` passes, and `recorded failures: 0 failed`.
  - `tests`: 11,836 collected and 10,796 passed. I classified each failure from a JUnit run:
    - 1,037 fail with `fe_sendauth`.
    - 2 are in `test_health.py`: they log in as the `running` role, so the app answers couldn't check.
    - 1 is the clean-tree test, which fails because the nested run fails.
- CI on head `79e3e75` ([run 48918138316](https://github.com/AlobarQuest/sds/actions/runs/48918138316)) reports
  `tests: passed (12064 tests collected, 12064 passed)`, `recorded failures: 0 failed`, and `all checks: passed`.
  The count is 12,064 because `main` gained #171 (12,012 on `main`'s CI = 11,784 + 228), plus this branch's 52 new
  tests. This round added none.
- After CI passed, the only commit was a report-only commit; see Concerns.
- `code-standards risk --repo .`: normal.
- I didn't run `/code-review`. The change is three fixture lines that swap the flow constructor, plus docstrings.
- The test database was dropped. The throwaway files in `/tmp/w528` were removed.

## Files changed

- `tests/decide/conftest.py`
- `tests/instance/web/client_paths/conftest.py`
- `tests/record/reading/conftest.py`
- `docs/superpowers/reports/p2-s4-release-health-before-report.md` (the Fix round 1 section)
- This report.

## Self-review

- The fix reuses the one shared `reading_flow()` and doesn't copy a reader (build quality 1).
- No assertion, `src/` file, `word_exceptions.toml`, or `recorded_failures.toml` changed.
- Two `Flow()` uses outside Release's tests are untouched:
  - `tests/instance/web/client_paths/conftest.py` `flow`, which runs only to Decide.
  - `tests/change_manager/conftest.py`, whose tests pass on CI.

## Concerns

1. **HQ's list missed one test.** HQ's failure list had seven tests; #170's run had eight. The eighth is fixed above.
   It's worth reading the counts from the run, not only the failure list.
2. **My first push missed the eighth test.** It fails locally with `fe_sendauth` anyway, so I first judged the record
   read's fixture unaffected. CI's first run on #172 caught it.
3. **The head CI proved isn't the final head.** CI passed on `79e3e75`. The commit after it changes only the two
   reports, and the run for that head may still be going when HQ reads this.
4. **Not blocking, recorded by HQ:** a retry after a merge that landed asks the health read again. This is the
   original report's concern 1, and it's in #172's body as a follow-up.
5. **Standards:** this round touched no concern outside the handoff's Standards section.

## Rules followed

No source changed this round, so each rule is met as the original report describes. These are the points this
round touches:

- **5, 10:** acceptance still gates Release; the fixtures now let work reach the acceptance gate and Release.
- **6:** the fixed flows finish with every stage's line, as before.
- **21:** unchanged; a missing part is still refused and waits under Release's limit. `test_the_release_part.py` and
  `test_rule_21.py`, which test that refusal, pass on CI.
- **9, 25, 27, 30, 36, 11, 28, 18, 23, 35:** don't apply this round; no behavior changed. The original report covers
  how the built change meets each.

## Standards followed

- **Code Brain 5:** no secret, credential, or body was added. The fixtures carry a made-up client id only.
- **Code Brain 4:** no exception handling was added or changed.
- **Code Brain 3:** no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:**
  - ruff check and format pass.
  - CI's `make check` is the gate, and it passes.
  - No test was skipped or weakened, and the fixtures run the real conveyor.
