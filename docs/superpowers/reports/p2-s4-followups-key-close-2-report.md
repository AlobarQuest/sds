Outcome: done

# Report: p2-s4-followups-key-close-2

W-541 wrote the draft (commit `7b80847`) and was killed before it pushed. W-543 (this worker)
cherry-picked it, checked it against the handoff, finished it, and verified it. Where this report
differs from W-541's draft, the difference comes from W-543's checks, and each one is named below.

W-543 verified the work (PR #186). W-546 moved it, unchanged, onto `origin/main` at `7534b35` by
cherry-picking W-543's four commits; they applied without conflict. W-546's `make check` on
`7534b35` collected 12731 tests (the 21 above 12710 are sds #185's). Lint, format, types, areas,
words, secrets, secret files, pins, and exception text passed; tests gave 11619 passed, 15 failed,
1097 errors, so `all checks: failed: tests`. Every failure and error is the same host class
described under "Tests and checks": `fe_sendauth` role logins (the 10 `tests/record/` failures and
all 1097 errors), the four `test_health.py` tests, and `test_the_clean_tree_is_passed`. No fixture
setup error appeared. CI is the proof.

## What I built

1. **A raised-again segment is matched whole.** `LIKE_RAISED_AGAIN` in
   `src/sds/modules/alert_hub/alert.py` is now `(?:\A|:)r[0-9]*(?=:|\Z)`. A key's segments are
   split by `:`, and the pattern matches a whole segment that is `r` followed by digits or by
   nothing, wherever the segment stands. It stays the one home for the shape. `RAISED_AGAIN` is
   unchanged, and so is the order: the one valid last segment is removed, and then any such whole
   segment that is left is refused with the existing reason. A segment that only starts with `r`
   and a digit (`:r2d2`, `:r1x`, `:r1-2`) is part of a name. The time-or-counter check still runs
   on it, as before.
   - **Changed from W-541's draft:** the draft's pattern, `:r[0-9]*(?=:|\Z)`, needed a leading
     `:`. So a *first* segment such as `r1`, `r0`, or a bare `r` (`r1:sds:work:w:held`) passed,
     while the same segment later in the key was refused. The handoff splits a key's segments by
     `:` and refuses the shape "anywhere in a key", so I matched the first segment too, and added
     tests for it. A key whose first segment is `r` and a digit was also sent at the base, so this
     refuses three keys the base sent. No key SDS builds starts that way (item 3).
2. **HQ's call, within rule 30: a bare `r` segment is refused** anywhere in a key, the last segment
   included. It reads as a malformed raised-again segment, and refusing it keeps one meaning for
   the segment. `raised_again` never writes one, because a count of 0 or None adds no segment.
3. **Today's keys.** No code in `src/` builds a concrete alert key. Both `Alert(` calls
   (`src/sds/instance/alarm.py:237`, `src/sds/instance/web/server_errors.py:97`) take their key from
   the caller's setup protocol (`alarm.py:106`, `key(work, condition, count)`;
   `server_errors.py:53`, `key(route, error_type)`), and nothing in `src/` implements either.
   A search of `src/` for literal key text (`sds:work`, `":r`) finds none outside `alert.py`. The
   only segment SDS adds itself is `raised_again`'s `:r<n>` with n ≥ 1, which the new check takes
   as the valid last segment. The test setups' keys (`tests/instance/conftest.py:137`,
   `tests/instance/test_alarm.py:63`, `tests/instance/test_rule_21.py:163`,
   `tests/instance/web/conftest.py:70,78`) all pass. No key has a whole segment the new check
   refuses.
4. **Docstrings.** `alert.py`'s module docstring now says that a key's segments are split by `:`,
   that a segment is matched whole wherever it stands, that only the one well-formed last segment
   is taken, that a bare `:r` is refused, and that `:r2d2` is part of a name. W-543 reworded
   W-541's paragraph, because `/code-review` found that it listed the bare `:r` twice and didn't say
   which segment is valid. `close_the_work.py`'s module docstring now lists held work, inside Watch
   and report's limit or past it (D-156), in `closing.py`'s words. `close_the_work.py` has no code
   change.

## Tests and checks

- **New and changed tests.** They were written before the code and run against the base's
  `alert.py`, where 10 failed, as expected:
  - `tests/modules/alert_hub/test_raised_again.py::test_a_segment_only_starting_as_a_raised_again_segment_is_part_of_a_name`
    sends `held:r1`, `held:r1001`, `held:r2d2`, `held:r1x`, `held:r1-2`, `held:r1x:r2`,
    `release:held`, and `r2d2:sds:work:w:held`. At the base, `r2d2`, `r1x`, `r1-2`, and `r1x:r2`
    failed. These passed at the base: `r1` and `r1001`, which pin behavior that stays the same;
    `release`, the handoff's `:release` case, a name segment that starts with `r` and was never
    refused; and `r2d2:` as the first segment, which the base's pattern never matched (it guards
    the new first-segment match against over-reach).
  - `tests/modules/alert_hub/test_rule_30.py::test_rule_30_a_malformed_raised_again_segment_is_refused_by_name`
    adds `held:r`, `held:r:x`, `held:r2:r3`, `held:r2:x`, `w:r:held`, `r1:sds:work:w:held`,
    `r:sds:work:w:held`, and `r0:sds:work:w:held`. At the base, `held:r`, `held:r:x`, `w:r:held`,
    and the three first-segment keys failed (they were sent). `held:r2:r3` and `held:r2:x` passed
    at the base, because the old check already refused them, and they still do. `held:r0`,
    `held:r01`, `held:r1:r2`, and `w:r1:held` stay as before.
  - **Removed from the refusal list:** `held:r1x` and `held:r1-2`. They pinned the old refusal of
    `:r<digit>` inside a name, which this change reverses. Both are now in the passing list.
- **Collected count:** 12696 at the base `0e3245c` and 12710 on the branch. That is +8 passing
  cases and +8 refusal cases, minus the 2 removed. W-543 counted the base by collecting the base's
  copies of the two changed test files: 86 there, against 100 now. Nothing is skipped or marked.
- `uv run pytest tests/modules/alert_hub/`: all passed.
- **Database-backed tests.** `tests/decide/`, `tests/record/`, `tests/watch_and_report/`,
  `tests/orchestrator/`, `tests/instance/`, and `tests/modules/` were run with
  `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_543`: 6789 passed, 14 failed,
  1073 errors. There were no fixture-shadowing setup errors.
  - The four flow directories alone gave 3565 passed, 10 failed, and 649 errors, the same as
    W-541's run. Every failure and error there is the host's `fe_sendauth: no password supplied`,
    from the tests that log in as their own roles (the 10 failures in
    `tests/record/test_engine.py`, `tests/record/test_migrations.py`, and
    `tests/record/test_rule_29.py`, and setup errors under, among others,
    `tests/orchestrator/held_updates/`).
  - `tests/instance/` gave 4 failed and 424 errors. The errors are `fe_sendauth`. The 4 failures
    are in `tests/instance/web/test_health.py`: they answer "couldn't check" where the test
    expects "not ready", because the health check can't read the migrations under the host's
    login. They fail the same way at the base's `alert.py`, and they don't touch the alert sender.
  - CI is the proof for all of these.
- `code-standards risk`: `normal`, so no vendor-review was needed.
- **`/code-review` (medium)**, run by W-543 on the whole diff, gave 4 findings:
  - A first segment `r`, `r0`, or `r1` isn't refused: **fixed** (item 1).
  - A last segment that is a bare `:r` is newly refused and might break an outside caller's key:
    **no change.** This is HQ's call in item 2, and nothing in this repository builds such a key.
  - The report's title and its `make check` result: **fixed** in this report.
  - The docstring is muddled about the bare `:r`: **fixed** (item 4).
  - W-541's own `/code-review` had also flagged the pre-existing clock-time case, which is listed
    under Concerns.
- **`make check`**, run with `SDS_TEST_DATABASE` set on the committed tree after `origin/main`
  was merged (main had no new commits): lint, format, types, areas, words, secrets, secret files,
  pins, and exception text passed. Tests gave `failed (12710 tests collected, 11605 passed)`, so
  the result was `all checks: failed: tests`. Every test that didn't pass is a host failure: the
  `fe_sendauth` role logins, the four `test_health.py` tests above, and
  `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, which runs `make check` again
  inside itself and so inherits the same failures. Without `SDS_TEST_DATABASE`, the database tests
  answer "couldn't check" and that same test fails. Earlier workers' local runs passed before the
  host's `pg_hba` changed. CI, which has a database that takes the role logins, is the proof here.
- **CI** on PR #186 (run 48982237714, job `make check`): pass, in 12m32s.

## Files changed

- `src/sds/modules/alert_hub/alert.py`: the `LIKE_RAISED_AGAIN` pattern, its comment, and the
  module docstring.
- `src/sds/orchestrator/close_the_work.py`: the module docstring only.
- `tests/modules/alert_hub/test_raised_again.py`: the new passing cases.
- `tests/modules/alert_hub/test_rule_30.py`: the refusal list.
- This report.

## Self-review

- In `:r1x`, `[0-9]*` takes `1`, and then the lookahead fails on `x`. It backs off to the empty
  match, and the lookahead fails on `1`, so nothing matches. That is the intended result. `\A`
  anchors only at the key's start, so a segment that starts after a character other than `:` is
  never matched.
- A key that is only `r1` doesn't match `RAISED_AGAIN`, which needs a `:`, so the new pattern
  refuses it. A key made of nothing but a raised-again segment names no condition, so refusing it
  is right.
- The refusal still raises `Unsendable` by name, with the same reason. Nothing is caught, and no
  key text is echoed.

## Concerns

- **The first segment (decided, not asked).** The handoff's examples write the segment with a
  leading `:`, but its text splits segments by `:` and says "anywhere in a key". I read that as
  including the first segment, and refused it. If HQ meant only the segments after a `:`, the
  pattern goes back to `:r[0-9]*(?=:|\Z)`, and the three first-segment refusal cases move out.
- **Pre-existing, out of scope:** `TIME_OR_COUNTER`'s `[0-9]:[0-9]` treats any digit on both sides
  of a `:` as a clock time, so it refuses keys such as `w2:3x`.
- **Pre-existing, host:** `tests/instance/web/test_health.py` has 4 tests that fail locally under
  `fe_sendauth`, both at the base and here.

## Rules followed

- **30:** A key, though built inside SDS, is checked before it's sent. A malformed or bare `:r`
  segment is refused by name, and nothing is sent. HQ's call on the bare `:r` is stated above.
- **21:** The raised-again segment keeps one meaning. A retry gives the same key, and so the same
  answer.
- **25:** The sender acts only on the alert it is given. This change adds no act.
- **23:** No reason repeats the key's text, and the token screen is unchanged.
- **11, 28:** No record entry is touched.
- **1, 2, 7, 31:** The close's docstring change adds no approval, answer, or directive. The close's
  code is unchanged.
- **5, 6, 8, 9, 24, 35, 36:** These don't apply. This change doesn't touch the flow's direction, a
  stage's account, house rules, rollback, secret rotation, the stop, or holds. The held-work
  docstring only describes the close as it already is.

## Build qualities

1. The segment's shape has one home, `LIKE_RAISED_AGAIN`. `RAISED_AGAIN` is unchanged.
2. The check answers only refused or sent, as before. All of its inputs are present, so there is no
   "couldn't check".
3. This is a one-line pattern change inside the existing check.
4. The sender's contract (`Unsendable` with a reason) is unchanged and tested.
5. The new tests prove the behavior, and they fail at the base where the behavior changed. The ones
   that passed at the base are named above, with why.
6. The two cases that pinned the old behavior moved to the passing list. Nothing dead is left.
7. Both module docstrings now say what the code does.
8. Not applicable: this change introduces no new standard.

## Standards followed

- **Code Brain 5:** The refusal's reason names the field and what's wrong, never the key's text.
- **Code Brain 4:** `Unsendable` is raised by name, and nothing is swallowed.
- **Code Brain 3:** No log line was added.
- **linting-formatting / ci-gate / testing-strategy:** `make check` passes. The tests are
  parametrized and behavioral, and nothing is skipped or marked.
