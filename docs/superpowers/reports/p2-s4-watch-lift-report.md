Outcome: done

# Report: the Warden lifts a hold, and the work goes round again at Make (p2-s4-watch-lift)

Worker W-533. Branch `hq/p2-s4-watch-lift`, based on `origin/main` at `c31e49d`. `main` had no
newer commits at the final merge check.

## What I built

1. **The entry.** `Lifted` is in `src/sds/orchestrator/entries.py`, beside `Retried`.
   - Only the Warden can write it.
   - It's allowed only at Watch and report: any other stage raises "the Warden lifts a hold only
     at Watch and report".
   - It has no name and no reason field. Its key is work, stage, round, and `""`, so a held round
     holds one lift.
2. **The record.** `Lifted` is registered in `record/bodies.py` `KINDS` (no body; `_lifted`) and
   in `record/samples.py` `every_kind`. There's no migration. The rule 11 count in
   `tests/orchestrator/test_rule_11.py` goes from 20 to 21, as the handoff pre-authorized.
3. **The act.** The new `src/sds/orchestrator/lift_the_hold.py` holds `LiftArrival` (work, token,
   at, round), `lift_the_hold`, `refusal_to_lift`, and `CantLift`. It uses `one_act`'s `Act`,
   `Arrival`, and `take`, and **`one_act.py` is unchanged**.
   - **Checking order.** The token is checked first, then `take`'s fields, then the record is read.
     Then the round is checked: it must be a whole number from 1, otherwise the lift is refused as
     `NOT_A_REQUEST` ("its round is wrong or blank"). Each act builds its own `may` with
     `partial`, so the round is checked inside `lift_the_hold.py`.
   - **Refusals.** Each is `Refusal.CANT_LIFT` (new, in `intake/answers.py`) with one of these
     details:
     - `NOT_HELD`: no `Held` entry where the work stands. This covers work held without a
       rollback, which has no `Held` entry.
     - `ENDED`: "lifting the hold on work closed or cancelled isn't built yet".
     - `ANOTHER_ROUND`: "the lift names another round's hold". This is HQ's answer A to my question.
     - `LIFTED`: the hold is already lifted.
   - **The entry.** The act writes `Lifted` at the `Held` entry's stage and round, by the Warden
     the checker names.
   - **After the add.** The act reads the record again. It answers stored when the record holds a
     lift of that hold and the work isn't ended, so a lift is still stored after the conveyor
     moves the work on. A lift that lost the race to a close is kept with no effect and refused as
     ended.
4. **The route.** `POST /lifts` in `instance/web/wardens_paths.py` takes `{"work", "round"}`, per
   HQ's answer, and goes through `one_work` as `/closes` and `/retries` do. `one_work` now passes
   each field the path takes to the arrival under its own name. `/closes` and `/retries` take
   `{"work"}` as before. The module docstring describes the lift's route.
5. **The place.** `Place.lifted` is read with `_here(entries, Lifted, stage, round)`, the same way
   `held` is. `Held` and `Place.held` are unchanged.
6. **The new round.** In `conveyor.py`, `_waits_for_the_warden` gives the held step while the hold
   isn't lifted, or when the work is closed or cancelled. Otherwise the new
   `Orchestrator._for_the_warden` asks `Budget.refuses_a_round(place)`:
   - If the budget refuses, the work is stopped through `_stop` (a `Stopped`, alerted) at Watch and
     report, in the held round.
   - If not, it writes `Moved(MAKE, round + 1)` by the instance, through `_move`.
   - The Warden's stop is still read first.
   - I put this in one method beside the wait because adding another branch to `step` pushed it
     over Ruff's C901 complexity limit.
7. **Acceptance.** I changed no acceptance code. The tests pin the behavior:
   - For work someone asked for, round 2 waits at Verify for the client's own acceptance.
   - For the other door, an `AcceptedByCheck` from the held round doesn't let Release run in round
     2 (`BY_THE_CHECK_MISSING`).

   No earlier round's acceptance counts for the new round.
8. **Documents.** I updated the docstrings of these:
   - `watch_and_report/__init__.py`;
   - `conveyor.py` (the module and `_waits_for_the_warden`);
   - `place.py` (`Place`);
   - `wardens_paths.py`;
   - `intake/answers.py` (`Refusal`).

## Tests and checks

- **Rule tests came first.** Each one failed against the base before the code:
  - The new `tests/orchestrator/lift/` failed at collection with `ImportError: cannot import name
    'Lifted'`.
  - The `test_rule_11.py` count test failed (20 against 21).
  - After HQ's answer, I wrote the round tests and the late-replay rule 21 test before the code.
    31 failed against the first commit, because `LiftArrival` took no `round`.
- **New test files:**
  - `tests/orchestrator/lift/`: `conftest.py`, `test_rule_7.py`, `test_rule_11.py`,
    `test_rule_21.py`, `test_rule_28.py`, `test_rule_35.py`, `test_rule_36.py`, `test_rule_37.py`,
    and `test_lift_the_hold.py`. The last covers the refusals, the round's checks, the token being
    checked before the round, the race with a close, and the entry's stage.
  - `tests/orchestrator/watch_and_report/test_the_lift.py`: end to end, from a failed health read
    through the revert, the hold, and the lift, to `Moved(MAKE, 2)` and the wait at Verify in
    round 2.
  - `tests/record/test_lifted.py`: round trip in memory and on PostgreSQL, and refusal at every
    other stage.
  - `tests/instance/web/wardens_paths/test_the_lift_route.py`, which covers the new field: missing,
    not a whole number, 0, and another round. Also `test_the_lift_logins.py`.
- **The late-replay rule 21 test.** It adds round 2's `Moved` and `Held` at Watch and report by
  hand. I tried reaching a second hold on the conveyor first. The scripted Release doesn't place
  round 2's deploy calls again, so round 2 finished instead of being held.
- **Existing test files I changed, and why:**
  - `tests/orchestrator/test_rule_11.py`: the entry count goes from 20 to 21 (pre-authorized).
  - `tests/instance/web/wardens_paths/conftest.py`: adds the `lift` poster, the `held_work` fixture
    (held work copied to PostgreSQL), and `LIFTS`.
  - `tests/instance/web/wardens_paths/test_rule_7.py`, `test_rule_11.py`, `test_rule_23.py`, and
    `test_rule_30.py`: each gets the lift route's cases for its rule.
- **Collected count:** 12346 at the base, 12448 now (+102, all new tests). No test is skipped, and
  none is added to `recorded_failures.toml`.
- **Local runs.** I used `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_533`.
  - All in-memory tests in `tests/orchestrator`, `tests/watch_and_report`, and the lift tests pass
    (2844 passed).
  - I ran the folders the handoff names (`tests/decide`, `tests/record`, `tests/instance`,
    `tests/watch_and_report`, `tests/orchestrator`): 4174 passed, 14 failed, 1053 errors. Every
    error and every failure is this host's `fe_sendauth: no password supplied`. The 14 failures
    are migration and health tests that log in as their own roles.
  - I compared the full suite against the base in a throwaway worktree, since removed. The only
    failures new on the branch are my new PostgreSQL and route tests, which fail on `fe_sendauth`,
    and six `tests/checks/test_make_check.py` cases that timed out under parallel load. Those six
    pass when run alone (8 passed).
  - **CI is the proof for:** the `/lifts` route tests, `test_the_lift_logins.py`,
    `test_lifted.py`'s PostgreSQL cases, and the new sample's row in `test_rows.py[36]` and
    `test_rule_11.py[36]`.
- **Lint and types:** `ruff check` and `ruff format --check` are clean. `pyright` reports 0 errors.
- **`make check`:** I ran it after committing this report. The result is under "make check" below.
- **`code-standards risk`:** `high-risk`, matched rule `auth`
  (`tests/instance/web/wardens_paths/test_the_lift_logins.py`).
- **`/code-review`.** At medium on the first commit it raised three nits. I declined each:
  - `_may_lift`'s `at` argument is needed for `Act.may`'s signature. It's now noted in the
    docstring.
  - The budget's cost counts the whole work.
  - A stop's retry can't loop, because the retry lifts only stops on ended work.

  At low on the round change it raised nothing.
- **`vendor-review`, run twice.** Claude and Codex ran both times. agy was off by configuration.
  - **First run** (before the round field): Codex raised one high finding, which I
    **reproduced**. A late replay of round 1's lift lifted round 2's hold. I asked HQ, HQ chose
    A, and it's fixed. The regression test is `test_rule_21_round_ones_lift_sent_again_after_round_two_is_held_is_refused`.
  - **Second run** (final code, diff `316c1e93`): Codex raised one high finding, which I
    **reproduced** and **did not fix**. See the concerns. Claude's seat approved. **The vendor
    review didn't approve the change.**

## Files changed

- `src/sds/orchestrator/entries.py`, `place.py`, `conveyor.py`, and the new `lift_the_hold.py`.
- `src/sds/intake/answers.py`.
- `src/sds/record/bodies.py` and `samples.py`.
- `src/sds/instance/web/wardens_paths.py`.
- `src/sds/watch_and_report/__init__.py` (docstring only).
- The tests listed above, and this report.

## Self-review

- Held work whose hold is lifted, and then closed before the conveyor reads it, stays held, because
  `_waits_for_the_warden` checks `ended`. That keeps H4's choice open, and a test pins it.
- A `Lifted` with no `Held` where the work stands, which only a hand-made record could hold, moves
  nothing. `_for_the_warden` needs both.
- The round is checked after the token and before it's used, which is rule 30's order.
  `test_the_token_is_checked_before_the_round` pins it.
- `one_work`'s change keeps one place that builds an arrival. The closes and retries tests are
  unchanged.

## Concerns

- **Not fixed (Codex, vendor-review second run, reproduced): a close can land between the
  conveyor's read and its move.**
  - What happens: a step reads lifted, open work. The Warden's close is added. The step then
    writes `Moved(MAKE, 2)`. On the next steps the work is closed work at Make. It gets "nothing
    was needed" lines, moves to Watch and report in round 2, deletes its round branches, and
    finishes as closed.
  - What doesn't happen: Make and Release never run, and no call is placed apart from the branch
    deletes.
  - What's wrong: it doesn't stay held as D-156 describes.
  - Every conveyor move has this same read-then-add window against the Warden's close (for
    example `_go_on`). Closing it needs a conditional add in the record, which is outside this
    piece's allowed files (`orchestrator/record.py` and the record), so I left it.
  - Recommendation: H4, which decides what a close of held work does, takes it, or a record-level
    "add only if nothing since" piece does.
  - The reproduction is outside the repository, at
    `~/.cache/code-standards/review/vendor-review-f2d48xr9/repro/test_close_mid_step.py`.
- **Follow-up, as HQ asked.** The Warden's retry at Watch and report (D-153) has the same shape the
  lift had: it names only the work, so a late replay could lift a later stop. I didn't change it.
- **`one_act.py` docstring.** It lists the cancel, the close, and the retry as the acts that share
  it, and the lift now does too. Per the stop points and HQ's answer, I didn't touch `one_act.py`.
  The docstring is incomplete, not wrong.
- **Rule 6 after a budget refusal.** Watch and report in the held round ends with the `Held`
  entry, the `Lifted`, and a `Stopped`, and no line. That matches the handoff ("as a refused failed
  round is today"). HQ may want to confirm it meets rule 6.
- **Tests this host can't run.** The route tests and the PostgreSQL record tests can't run here
  (`pg_hba`), so CI is their proof.

## Rules followed

- **1:** The lift approves nothing. The new round runs on the work's existing decision at Decide.
- **2:** The lift is the Warden's act. The new round is covered by D-156.
- **5:** Nothing returns to Decide. The work goes to Make in the next round.
- **6:** The new round's stages each get their own lines. For the budget stop, see the concerns.
- **7:**
  - The lift adds one `Lifted` and nothing else (`test_rule_7_the_lift_adds_only_a_lifted`, and the
    route's `test_rule_7_the_wardens_lift_adds_only_a_lifted`).
  - Neither door's acceptance from the held round counts for the new round (two rule 7 tests).
- **8:** No house rule is touched.
- **9:** The work goes forward only after the Warden chooses to lift the hold.
- **10:** Each acceptance is read for its own round. The tests pin this for both doors.
- **11:**
  - `Lifted` names the Warden, and every other actor is refused.
  - The lift names the Warden the checker names.
  - The route takes no login that names the client, and the client's real token is refused.
  - The move is by the instance.
- **18, 24, 25, 34:** Not touched. There's no module call, no credential, and no Make code.
- **21:**
  - A lift sent again is refused and adds nothing.
  - Round 1's lift sent again after round 2 is held is refused as `ANOTHER_ROUND` and adds nothing.
  - A lift the record already took is stored once.
  - A lift answered after the work moved on is stored.
  - A step run twice after the lift writes one `Moved`.
- **23:** No reply, log line, alert, or record entry of `/lifts` holds the token, the credential,
  or the work's name. This includes the token sent as the round.
- **27:** The new round's Release needs that round's own candidate. Unchanged.
- **28:** `Held` and every earlier entry stay after the lift and the move.
- **30:** Checked in order: the credential, the token, then the body. Another field, a missing
  round, or a round that isn't a whole number from 1 is refused as `NOT_A_REQUEST`, and adds
  nothing.
- **31:** The lift records no approval.
- **35:** With the Warden's stop on, or unreadable, lifted work moves nowhere. Once the stop is
  clear, it moves.
- **36:** Held work asks nothing until the lift. After it, the next step moves the work to Make in
  round + 1, with no Release and no call in between.
- **37:** If the attempts are used up, the lift's round is stopped and alerted, and no `Moved` is
  written. With attempts left, the work moves.

## Build qualities

1. **One home for each fact.** The refusal texts are in `CantLift`, the budget is
   `Budget.refuses_a_round`, the move and the stop are `_move` and `_stop`, and arrivals are built
   in `one_work` alone.
2. **Couldn't check is never fine.** An unreadable record gives couldn't check. So does a checker
   that names the client.
3. **One part, one job.** `lift_the_hold.py` is one act, and `_for_the_warden` is one short method.
4. **Contracts are checked.** `Act.__post_init__` checks the act, and `ended_as` is `lifted`.
5. **Tests prove behavior and run.** The tests cover behavior, refusals, races, and the route, and
   none is skipped.
6. **Nothing dead.** Each field, the route, and each refusal is used.
7. **Documents say what the code does.** The docstrings are updated. The `one_act.py` exception is
   in the concerns.
8. **Machine checks.** Ruff, pyright, and the naming of the rule tests run under `make check`.

## Standards followed

- **Code Brain 5 (no secrets or bodies logged).** The route logs only the path, the answer, and
  the refusal. `Lifted` holds no token, credential, or body. The rule 23 tests cover the token
  sent as the round.
- **Code Brain 4 (no swallowed exceptions).** Every refusal is named. No new `except` was added.
- **Code Brain 3 (structured logs).** No log line was added.
- **`linting-formatting`.** Ruff is clean, with no suppression comments.
- **`ci-gate`.** The `Makefile` and the workflow are unchanged, and `make check` ran.
- **`testing-strategy`.** Rule tests were written first, there are tests at the act, conveyor,
  record, and route levels, and none is skipped.
- **Exception text.** Nothing branches on an exception's text. Matching is by type and by the
  `CantLift` member.

## make check

`make check` was run after the report was committed, on a clean tree. It answered `all checks:
failed: tests`. These checks passed: lint, format, types (982 Python files), areas, words, secrets,
secret files, pins, exception text, and recorded failures (0 failed). The tests: 12448 collected,
11363 passed. The rest are the tests that log in to PostgreSQL as their own roles and fail on this
host with `fe_sendauth` (`pg_hba` trusts only `devon` over TCP), the same set the base fails here.
CI is the proof for those.

## Fix round 1

W-535, on `hq/p2-s4-watch-lift-fix-1` (from `3e7ff4d`), PR #179, which replaces #178. HQ's
review found CI's `make check` failing ([run 48945212022](https://github.com/AlobarQuest/sds/actions/runs/48945212022)).

**What failed, from the log.** 12,462 collected and 12,454 passed, so 8 failed:

- All 7 cases of
  `tests/instance/web/wardens_paths/test_rule_23.py::test_rule_23_no_lift_puts_a_secret_or_the_work_name_in_a_reply_log_line_or_alert`
  (`a lift stored`, `a lift refused`, `the token as the work`, `the token as the round`, `the work
  with another field`, `a wrong credential`, `couldn't check the token`) errored in setup at
  `wardens_paths/conftest.py:137` with `AttributeError: 'list' object has no attribute 'flow'`.
- `tests/checks/test_make_check.py::test_the_clean_tree_is_passed` failed at line 255 because the
  `tests` answer was `couldn't check`, not `passed`. It runs `make check` on a copy of the tree, so
  it inherits the 7 errors above. It has no cause of its own.

**The cause.** `test_rule_23.py` already had a module fixture named `held`: the list of
Change Manager's credential, the Warden's token, and the work's name that the `/closes` cases search
everything written for. W-533's `held_work` fixture in `wardens_paths/conftest.py` asks for
`held`, meaning `tests/orchestrator/lift/conftest.py`'s `Watching` held at Watch and report. In
pytest, a module's fixture overrides a conftest fixture of the same name for every fixture used
in that module. So in `test_rule_23.py` alone, `held_work` got the list, and `held.flow` raised.
The other route modules have no `held` of their own, so their lift tests set up correctly. HQ's
guess was right: a fixture gave a list where the held conveyor was expected.
`pytest --setup-plan` showed it: `SETUP F held (fixtures used: came, credential_text, token)`
before the fix, and `SETUP F held` (the lift conftest's, with no fixtures) after.

**The fix.** The module fixture in `test_rule_23.py` is renamed to `searched_for`, along with its uses
in the close cases and `RaisesWithTheSecrets`'s parameter. No assertion changed, and nothing under
`src/`, `word_exceptions.toml`, or `recorded_failures.toml` changed.

**Files changed.** `tests/instance/web/wardens_paths/test_rule_23.py`; this report.

**Commits.** `f2b0b18`, the rename; `7d2620f`, which merges `origin/main` (#177); and the report
commit.

**Checks.**

- Local, against `sds_test_hq_w_535`: `make check` answered `all checks: failed: tests`. lint,
  format, and types passed (982 Python files), and areas, words, secrets, secret files, pins,
  exception text, and recorded failures (0 failed) passed. Tests: 12,462 collected, 11,377 passed.
  Every one of the 1,085 that didn't pass is a PostgreSQL `fe_sendauth: no password supplied`
  error. The one exception is `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`,
  which inherits those errors through its nested `make check`. On this host nearly every
  PostgreSQL-backed test fails this way, including all of `tests/record/`, `tests/instance/web/`,
  the PostgreSQL tests in `tests/decide/` and `tests/intake/`, and
  `tests/orchestrator/cancel/test_with_the_login_checker.py`. None errors with `.flow`. CI is the
  proof for them.
- The failing tests run by name first: `tests/instance/web/wardens_paths/test_rule_23.py` locally
  gave the same `fe_sendauth` errors, so the setup plan above is the local evidence.
- `code-standards risk`: `high-risk`. The whole branch matches `auth` through
  `test_the_lift_logins.py`, which W-533 vendor-reviewed. Against `f2b0b18^` it matches `secrets`
  only through main's #177, which came in through the merge. This round's own commit changes one test file,
  which matches no high-risk rule, so `/code-review` (low) ran on it. At that level it skips
  test files, so this round's review is my reading of the diff and the setup plan.
- CI on `7d2620f` ([run 48947070673](https://github.com/AlobarQuest/sds/actions/runs/48947070673)):
  `tests: passed (12462 tests collected, 12462 passed)`, `recorded failures: 0 failed`,
  `all checks: passed`. No test was added or removed, so the count is unchanged.

The `Rules followed`, `Build qualities`, and `Standards followed` sections above still hold. This
round changed one fixture's name, and no behavior or assertion.
