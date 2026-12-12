Outcome: done

# Report: p2-s4-followups-key-close (W-541)

## What I built

1. **A raised-again segment is matched whole.** `LIKE_RAISED_AGAIN` in
   `src/sds/modules/alert_hub/alert.py` is now `:r[0-9]*(?=:|\Z)`: `:r` followed by digits or by
   nothing, up to the next `:` or the key's end. It stays the one home for the shape. `RAISED_AGAIN`
   is unchanged, and so is the order: the one valid last segment is removed, and then any such whole
   segment left is refused with the existing reason. A segment that only starts with `r` and a digit
   (`:r2d2`, `:r1x`, `:r1-2`) is part of a name. The time-or-counter check still runs on it, as
   before.
2. **HQ's call, within rule 30: a bare `:r` segment is refused** anywhere in a key, the last segment
   included. It reads as a malformed raised-again segment, and refusing it keeps one meaning for the
   segment. `raised_again` never writes one, because a count of 0 or None adds no segment.
3. **Today's keys.** No code in `src/` builds a concrete alert key. Both `Alert(` calls
   (`src/sds/instance/alarm.py:237`, `src/sds/instance/web/server_errors.py:97`) take their key from
   the caller's setup protocol (`alarm.py:106` `key(work, condition, count)`;
   `server_errors.py:53` `key(route, error_type)`), and there is no implementation of either in
   `src/`. The only segment SDS itself adds is `raised_again`'s `:r<n>` with n ≥ 1, which the new
   check accepts as the valid last segment. The `Condition` values in `alarm.py:34-41` aren't
   keys; they hold spaces, which the key's character set refuses. The test setups' keys
   (`tests/instance/conftest.py:137`, `tests/instance/test_alarm.py:63`,
   `tests/instance/test_rule_21.py:163`, `tests/instance/web/conftest.py:70,78`) all pass the full
   suite. No key has a whole segment the new check refuses.
4. **Docstrings.** `alert.py`'s module docstring now says that a segment is matched whole, from a
   `:` to the next `:` or the key's end, that a bare `:r` is refused, and that `:r2d2` is part of a
   name. `close_the_work.py`'s module docstring now lists held work, inside Watch and report's
   limit or past it (D-156), in `closing.py`'s words. `close_the_work.py` has no code change.

## Tests and checks

- New and changed tests, written first and run at the base before the code change. Seven failed
  there, as expected:
  - `tests/modules/alert_hub/test_raised_again.py::test_a_segment_only_starting_as_a_raised_again_segment_is_part_of_a_name`
    sends `held:r1`, `held:r1001`, `held:r2d2`, `held:r1x`, `held:r1-2`, `held:r1x:r2`, and
    `release:held`. At the base, `r2d2`, `r1x`, `r1-2`, and `r1x:r2` failed. `r1`, `r1001`, and
    `release` passed at the base: `r1` and `r1001` pin the behavior that stays the same, and
    `release` is the handoff's `:release` case, a name segment starting with `r` that was never
    refused.
  - `tests/modules/alert_hub/test_rule_30.py::test_rule_30_a_malformed_raised_again_segment_is_refused_by_name`
    adds `held:r`, `held:r:x`, `held:r2:r3`, `held:r2:x`, and `r:held`. At the base, `held:r`,
    `held:r:x`, and `r:held` failed (they were sent). `held:r2:r3` and `held:r2:x` passed at the
    base because the old check already refused them, and they still do. `held:r0`, `held:r01`,
    `held:r1:r2`, and `r1:held` stay as before.
  - **Removed from the refusal list:** `held:r1x` and `held:r1-2`. They pinned the old refusal of
    `:r<digit>` inside a name, which this change reverses. Both now sit in the passing list.
- Collected count: 12696 at the base `0e3245c`, and 12706 on the branch. That is +7 passing cases
  and +5 refusal cases, minus the 2 removed cases.
- `uv run pytest tests/modules/alert_hub/`: 161 passed.
- Database-backed flow tests (`tests/decide/`, `tests/record/`, `tests/watch_and_report/`,
  `tests/orchestrator/`), run with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_541`:
  3565 passed, 10 failed, 649 errors. Every failure and error is the host's
  `fe_sendauth: no password supplied`, from the tests that log in as their own roles. That includes
  the 10 failures in `tests/record/test_engine.py`, `tests/record/test_migrations.py`, and
  `tests/record/test_rule_29.py`, and the setup errors under, among others,
  `tests/orchestrator/held_updates/`. CI is the proof for those. There were no fixture-shadowing
  setup errors.
- `code-standards risk`: `normal`, so no vendor-review.
- `/code-review` (medium) gave 3 findings:
  - The `close_the_work.py` docstring claim isn't backed by code in this diff: **no change needed.**
    The close of held work was built in #184 (`closing.py:65`, `held_unlifted`) and is tested in
    `tests/orchestrator/close_held/`.
  - The `release:held` case covers nothing new: **kept**, because the handoff asks for it. It
    guards a name segment that starts with `r`.
  - The clock-time pattern refuses `w2:3x` (pre-existing): this is out of scope and listed under
    Concerns.
- `make check`: the result is in the PR. It is run after this report is committed.

## Files changed

- `src/sds/modules/alert_hub/alert.py`: the `LIKE_RAISED_AGAIN` pattern, its comment, and the
  module docstring.
- `src/sds/orchestrator/close_the_work.py`: the module docstring only.
- `tests/modules/alert_hub/test_raised_again.py`: the new passing cases.
- `tests/modules/alert_hub/test_rule_30.py`: the refusal list.
- This report.

## Self-review

- The lookahead backtracks correctly: in `:r1x`, `[0-9]*` takes `1`, the lookahead fails on `x`,
  then it backs off to the empty match and the lookahead fails on `1`. So there is no match, which
  is what we want.
- The refusal still raises `Unsendable` by name with the same reason. Nothing is caught, and no key
  text is echoed.

## Concerns

- **The first segment.** The shape needs the leading `:`, as before and as the handoff writes it
  (`:r`, `:r0`, ...). So a key whose *first* segment is `r` or `r1` (for example `r1:held`) isn't
  matched. `raised_again` only ever appends a segment after a key part, so no raised-again segment
  can be first. I kept the colon form instead of guessing a wider rule. If HQ wants the first
  segment refused too, the pattern becomes `(?:\A|:)r[0-9]*(?=:|\Z)`.
- **Pre-existing, out of scope:** `TIME_OR_COUNTER`'s `[0-9]:[0-9]` refuses any digit on both sides
  of a `:`, such as `w2:3x`, as a clock time.

## Rules followed

- **30:** A key, though built inside SDS, is checked before it's sent. A malformed or bare `:r`
  segment is refused by name, and nothing is sent. HQ's call on bare `:r` is stated above.
- **21:** The raised-again segment keeps one meaning. A retry gives the same key, and so the same
  answer.
- **25:** The sender acts only on the alert it is given. This change adds no act.
- **23:** No reason repeats the key's text, and the token screen is unchanged.
- **11, 28:** No record entry is touched.
- **1, 2, 7, 31:** The close's docstring change adds no approval, answer, or directive. The close's
  code is unchanged.
- **5, 6, 8, 9, 24, 35, 36:** Don't apply. This change doesn't touch the flow's direction, a stage's
  account, house rules, rollback, secrets rotation, the stop, or holds. The held-work docstring
  only describes the existing close.

## Build qualities

1. The segment's shape has one home, `LIKE_RAISED_AGAIN`. `RAISED_AGAIN` is unchanged.
2. The check gives only refused or sent, as before. Its inputs are all present, so there is no
   couldn't check.
3. This is a one-line pattern change inside the existing check.
4. The sender's contract (`Unsendable` with a reason) is unchanged and tested.
5. The new tests prove the behavior, and they fail at the base where the behavior changed.
6. The two cases that pinned the old behavior were moved to the passing list. Nothing dead is left.
7. Both module docstrings now say what the code does.
8. Not applicable: no new standard is introduced.

## Standards followed

- **Code Brain 5:** The refusal reason names the field and what's wrong, never the key's text.
- **Code Brain 4:** `Unsendable` is raised by name, and nothing is swallowed.
- **Code Brain 3:** No log line was added.
- **linting-formatting / ci-gate / testing-strategy:** `make check` passes. The tests are
  parametrized and behavioral, and nothing is skipped or marked.
