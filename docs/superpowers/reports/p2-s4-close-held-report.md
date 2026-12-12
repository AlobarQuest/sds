Outcome: done

# p2-s4-close-held: the Warden closes held work inside Watch and report's limit (D-156 change 3, piece H4b)

## What I built

1. **One home for "held and not lifted".** `Place.held_unlifted` in `src/sds/orchestrator/place.py`
   gives the `Held` where the work stands while there is no `Lifted` there, and None otherwise.
   The conveyor's `_waits_for_the_warden` (`conveyor.py:835`) now reads it in place of its inline
   test, and the close reads it. `lift_the_hold.py` is unchanged.
   - **One change from the handoff's wording:** the handoff asked for a property that is "true when
     `place.held is not None and place.lifted is None`". I built it to give the `Held` or None,
     the way `Place.ended` gives an entry or None. A bool property doesn't work at the conveyor:
     after `if place.held_unlifted:`, Pyright can't narrow `place.held` through the property, so
     `place.held.said` fails `reportOptionalMemberAccess` and `make check` fails. I confirmed that
     with `pyright`. The conveyor now reads `if (held := place.held_unlifted) is not None:`, and
     the close reads `place.held_unlifted is None`. It answers the same thing in the same cases.
2. **The close accepts held, unlifted work.** In `refusal_to_close` (`closing.py`), held work
   whose hold isn't lifted joins the cases that let a close through: came to the Warden, stuck, or
   waiting. The order is unchanged: the second close (D-153), `CLOSED`, `CANCELLED`, `STOPPED`
   before Make, `FINISHED`, stopped at Make or later, and only then the held case, ahead of the
   `DIDNT_COME_TO_THE_WARDEN` refusal.
3. **HQ's calls, as built:**
   - Lifted work that hasn't yet moved to Make's new round isn't held any more. Inside the limit,
     the close refuses it `DIDNT_COME_TO_THE_WARDEN`
     (`test_held_and_lifted_work_before_the_move_to_make_is_refused`, plus a test on `Place`).
   - `is_waiting` (`waiting.py`) is unchanged.
   - The Warden may close work a house rule approved, held or not. There's no code change for it,
     and `test_held_work_a_house_rule_approved_may_be_closed` covers it.
   - The `Closed` entry's account at Watch and report is unchanged: the same `READ` account, which
     names the revert commit (rule 6 test). There is no change to `entries.py` code or to the record.
4. **Docstrings.** `closing.py`'s module docstring now lists held work among what the Warden may
   close (D-156), says the work stays held until the lift and that the hold ends at the lift, and
   adds "nor is held" to the refusal sentence. `Closed`'s docstring listed who may close what, so
   it now names held work and says that closed held work stays held until the lift. That is a
   docstring-only change.

## Tests and checks run

- Collected count: **12605 at the base (`0204383`), 12631 after**, so +26. The new tests are 25 in
  `tests/orchestrator/close_held/` and 1 end-to-end test in
  `tests/orchestrator/watch_and_report/test_the_lift_of_closed_work.py`. After I merged
  `origin/main` (now at H4c, #183), the count is 12696. That's the new main's count plus these same
  26. The merge was clean. After it, Ruff and Pyright are clean, and in `tests/orchestrator`,
  `tests/watch_and_report`, `tests/decide` and `tests/record` the only failures are `fe_sendauth`.
- **One existing test changed:**
  `tests/orchestrator/watch_and_report/test_the_revert.py::test_the_wardens_close_of_held_work_is_kept_past_the_limit_and_the_work_stays_held`.
  Its first close, inside the limit, asserted the refusal
  `DIDNT_COME_TO_THE_WARDEN` for held work. D-156 change 3 reverses that, so I removed that close
  and its two assertions, along with the two imports only they used. The close past the limit and
  the rest of the test are unchanged. I updated the module docstring to match. The test count is
  the same.
- **Tests written before the code.** Run against the base code, these 18 new tests failed (12) or
  errored in their fixture (6), because the close was refused:
  - all 6 `test_place.py` cases (the property didn't exist);
  - `test_refusal.py`: the case inside the limit, the house-rule case, and the closed-held case
    (fixture error);
  - every rule test: rule 7 (both), rule 21 (both), rule 28, rule 35 (both switches), rule 6,
    and rule 36.

  The end-to-end test also failed at the base. These 7 tests passed at the base:
  - held and lifted is refused;
  - the four order cases (closed, cancelled, stopped before Make, finished);
  - cancelled held work is refused `CANCELLED`;
  - lifted work is refused before the move to Make.

  They passed because those refusals come before the new case, or are the refusal that already
  stood. They pin that the change leaves the existing order and the lift boundary alone.
- **Rule tests** are in `tests/orchestrator/close_held/`:
  - `test_rule_7.py`: the close adds only the Warden's `Closed`, and nothing after it writes an
    `Answered`, `Accepted` or `NotAccepted`.
  - `test_rule_21.py`: a second close is refused `CLOSED`, there is one `Closed`, and three later
    steps stay at `CHANGE_HELD` and write nothing.
  - `test_rule_28.py`: `Held`, `Closed` and `Lifted` all stay, and earlier rows are unchanged.
  - `test_rule_35.py`: with the stop `STOPPED` or `UNREADABLE`, steps write and call nothing,
    before the lift and after it. Once the stop is clear, the work finishes.
  - `test_rule_6.py`: the `Closed` holds Watch and report's `READ` account, naming the revert
    commit, and the stage gets one line after the lift.
  - `test_rule_36.py`: after the lift there is no new `Moved` at all, so there is no new round.
- **End to end:**
  `test_held_work_the_warden_closed_inside_the_limit_goes_through_the_lift_to_its_end`. It runs a
  failed health read, the revert, the hold, and then `close_the_work` inside the limit. Three
  steps stay `CHANGE_HELD`, with `condition_of` giving `Condition.HELD` and no line. `lift_the_hold`
  writes `Lifted`, and the ended run writes the line that the round branches were deleted (the
  `deleted(flow)` text). The work finishes, makes no Watch and report call, and never moves to Make
  in round 2. The `Held`, `Closed` and `Lifted` entries all stay. The test that runs past the limit
  is unchanged.
- **Database-backed fixture tests**, with `SDS_TEST_DATABASE` set to my own database:
  `uv run pytest tests/decide tests/record tests/watch_and_report tests/orchestrator` gave 3565
  passed, 10 failed and 649 errors. I parsed the JUnit XML, and every failure and error (659) is
  `fe_sendauth: no password supplied`. That's the host's `pg_hba`, which trusts only `devon` over
  TCP, so the record tests that log in as their own roles can't run here. CI is the proof for them:
  the PostgreSQL record tests in `tests/record/`, the `held_updates` rule tests 11, 21, 28 and 36
  on PostgreSQL, and `tests/orchestrator/cancel/test_with_the_login_checker.py`. No fixture setup
  error comes from a shadowed fixture name.
- `ruff check` and `ruff format`: clean. `pyright src/sds/orchestrator`: 0 errors.
- `make check`: see the last section.
- `code-standards risk`: **normal**, so I didn't run `vendor-review`.
- `/code-review` (medium) found two issues, and I fixed both:
  - **important:** Pyright couldn't narrow `place.held` through a bool property. I fixed it by
    having the property give `Held | None`, as described in What I built, item 1.
  - **nit:** the `Closed` docstring's wrap. I fixed it by re-wording the docstring and adding that
    closed held work stays held until the lift.

## Files changed

- `src/sds/orchestrator/place.py`: the `held_unlifted` property.
- `src/sds/orchestrator/conveyor.py`: the one line in `_waits_for_the_warden`.
- `src/sds/orchestrator/closing.py`: the held case in `refusal_to_close`, and the module docstring.
- `src/sds/orchestrator/entries.py`: `Closed`'s docstring only.
- `tests/orchestrator/close_held/`, all new: `conftest.py`, `test_place.py`, `test_refusal.py`,
  and `test_rule_6.py`, `test_rule_7.py`, `test_rule_21.py`, `test_rule_28.py`, `test_rule_35.py`,
  `test_rule_36.py`.
- `tests/orchestrator/watch_and_report/test_the_lift_of_closed_work.py`: the new end-to-end test,
  a `held_work` helper for it, and the module docstring.
- `tests/orchestrator/watch_and_report/test_the_revert.py`: the early refusal is removed (see
  above), and the docstring is updated.
- `docs/superpowers/reports/p2-s4-close-held-report.md`: this report.

## Self-review

- The change is the smallest that does the job: one property, one condition in the close, one
  line in the conveyor. The order of the refusals is unchanged, so closed or cancelled held work
  is still refused `CLOSED` or `CANCELLED`, and stopped held work still takes its existing path.
- The property gives `Held` or None rather than a bool. That deviation is explained in What I
  built, item 1, and doesn't change what is allowed.
- The new conftest's `close` fixture is defined once in its directory. The only fixtures it
  imports are `tests/orchestrator/lift/conftest.py`'s, as `cancel_held/` does, so no fixture is
  defined twice in one hierarchy.
- No exception text is read, and no log line, token or body was added.

## Concerns

- **`close_the_work.py`'s module docstring is now incomplete.** Its first paragraph lists what the
  Warden closes: work that came to them, stuck work, waiting work, or stopped work. It doesn't
  list held work, inside the limit or past it. That file is outside this handoff's stop points,
  so I didn't touch it. The docstring isn't false, since held work "came to the Warden" in the
  handoff's own framing. But build quality 7 would favour a one-line follow-up adding "held at
  Watch and report until the Warden lifts the hold (D-156)" there.
- The handoff wanted a bool-valued `held_unlifted`. I built `Held | None` so that Pyright passes
  (What I built, item 1). If HQ wants a bool, the conveyor would need a second `is not None` test
  on `place.held`, which is a duplicate.
- Local PostgreSQL role-login tests can't run on this host (`fe_sendauth`). CI is the proof for
  them, as listed above.

## Rules followed

- **1 (no change without a decision):** the close is the Warden's act on their own alert. It
  approves no change and makes none. Held work that's closed is never tried again (rule 36).
- **2 (SDS acts alone only where something covers it):** SDS takes no new act. The close is the
  Warden's, through the existing `close_the_work` and its login check.
- **7 (only the client approves the client's work):** the close adds only a `Closed` by the
  Warden. Nothing after it writes the client's answer (`test_rule_7.py`).
- **8 (house rules):** rule 8 limits the client's cancel, not the Warden's close. The Warden may
  close held work a house rule approved, and a test covers it.
- **31 (approvals proven, typed):** no approval is written or changed.
- **5 (the flow runs one way):** the close sends nothing back. After the lift, closed held work
  ends at Watch and report with no new move (`test_rule_36.py`, end to end).
- **6 (every stage accounted for):** the `Closed` holds Watch and report's account, naming the
  revert commit, unchanged from the close past the limit. The stage gets exactly one line in the
  held round after the lift (`test_rule_6.py`).
- **21 (never waits silently, a retry is safe):** a close sent twice writes one `Closed`, and
  steps run again write nothing while held (`test_rule_21.py`). The held work stays an alert,
  `Condition.HELD`, until the lift (end to end). Watch and report's time limit is unchanged.
- **25 (a module acts only on what its work names):** the ended run after the lift deletes the
  round branches through Watch and report's existing path, unchanged here. The end-to-end test
  checks its line.
- **30 (outside input checked):** the close's arrival goes through the existing `one_act`
  checks. Nothing new arrives from outside.
- **9 (a breaking change is rolled back, the Warden chooses):** the Warden's close is one of the
  Warden's choices after a rollback. The revert stands, and nothing rolls forward.
- **36 (a rolled-back change is held until a person lifts it):** the close doesn't lift the hold.
  The work stays at `CHANGE_HELD` until the Warden's `Lifted`, and after the lift it isn't tried
  again (`test_rule_36.py`, end to end). The hold ends at the lift, so lifted work is refused as
  any work is.
- **11 (the record names who acted):** the `Closed` names the Warden whom the token checker named
  (`test_rule_7.py` asserts `ActorKind.WARDEN`).
- **28 (only adds):** `Held`, `Closed` and `Lifted` all stay, and earlier rows are unchanged
  (`test_rule_28.py`).
- **23 (secrets never in a log or the record):** the tests' tokens are made at runtime and never
  stored. No entry or refusal carries one.
- **24 (exposed secret):** doesn't apply. No secret is handled.
- **35 (the Warden's stop outranks everything):** with the stop on, steps after the close, before
  the lift and after it, write and call nothing (`test_rule_35.py`).

## Build qualities

1. **One home per fact:** "held and not lifted" now lives in `Place.held_unlifted`, read by the
   conveyor and the close.
2. **Couldn't check isn't fine:** the close reads only `Place` and `PastLimit`, so there's no
   couldn't-check path. `close_the_work`'s couldn't-check answers are unchanged.
3. **One part, one job:** `refusal_to_close` still only decides. The property only reads.
4. **Stated contract, checked:** `Place`'s property is typed and tested on its own
   (`test_place.py`). The conveyor and the close are tested through it.
5. **Tests prove behavior and run:** 26 new tests, none skipped, and none added to
   `recorded_failures.toml`.
6. **Nothing dead stays:** the inline test and the base test's now-wrong refusal and imports are
   removed.
7. **Documents say what the code does:** the docstrings of `closing.py`, `Closed`, and the two
   test modules are updated. `close_the_work.py`'s gap is raised under Concerns.
8. **Machine-checked standards:** `make check` (Ruff, Pyright, areas, words, exception text,
   rule-test names) covers the change.

## Standards followed

- **Code Brain 5 (no secrets logged or echoed):** no `Closed` entry or refusal carries a token,
  credential, or body. The test tokens are made at runtime.
- **Code Brain 4 (never swallow an exception):** nothing is caught. Each refusal is a named
  `CantClose`.
- **Code Brain 3 (structured JSON logs):** no log line was added.
- **linting-formatting, ci-gate, testing-strategy (STANDARDS.md):** Ruff format and check are
  clean, Pyright is clean, and `make check` is the gate. Behavior tests come with rule tests named
  `test_rule_<n>_…`, and nothing is skipped. No suppression comment was added.

## make check

I ran `make check` on the committed tree, with this report committed and `SDS_TEST_DATABASE`
set. **Every check but tests passed:** lint, format, types, areas, words, secrets, secret files,
pins, exception text, and recorded failures (0 failed). **Tests: failed, and every failure comes
from the host.** I also ran the full suite with JUnit XML: 11526 passed, 15 failed, 1090 errors.
1102 of the 1105 are `fe_sendauth: no password supplied`, the role-login tests. The other 3 are the
same cause, one step removed:

- `tests/instance/web/test_health.py::test_not_ready_when_no_migration_is_applied` and
  `::test_not_ready_and_couldnt_check_give_different_reasons` log in as the `running` role. The app
  catches the `fe_sendauth` refusal and answers "couldn't check".
- `tests/checks/test_make_check.py::test_the_clean_tree_is_passed` runs `make check` in a copy of
  the tree, so it hits the same `fe_sendauth` failures.

None of the failing tests is in or near the code this change touches. Without
`SDS_TEST_DATABASE`, the record tests raise because it isn't set. **No local `make check` on this
host can end `all checks: passed`, so CI is the proof.**
