Outcome: done

# Report: the Warden closes work SDS raised as stuck (p2-s4-close-stuck-work)

Worker W-479, branch `hq/p2-s4-close-stuck-work`, base `36978cc`.

## What I built

- `refusal_to_close` (`src/sds/orchestrator/closing.py`) answers None for a place with `stuck` set,
  as it does for `came_to_the_warden`. The check is the last one, so its order is unchanged: closed,
  cancelled, stopped, and finished come first. Stopped work that's also stuck stays
  `CantClose.STOPPED`. Work that neither came to the Warden nor is stuck keeps
  `CantClose.DIDNT_COME_TO_THE_WARDEN`, with its name and text unchanged. The door isn't read, so
  either door's stuck work may be closed.
- The close path, its `Closed` entry, the conveyor's `CLOSED` step, and the limits are unchanged.
  The close adds one `Closed` at Release in the round where the work stands, naming the Warden, and
  no "nothing was needed" lines.
- Docstrings now say the Warden may close stuck work too: the module docstrings of `closing.py`,
  `close_the_work.py`, and `instance/web/wardens_paths.py`, `Closed`'s docstring in `entries.py`, and
  one sentence of the package docstring in `src/sds/orchestrator/__init__.py`.
  `wardens_paths.py` still says a hold's lift and a retry of stuck work have no route.

## Scope amendment

`/code-review` found that the package docstring of `src/sds/orchestrator/__init__.py` said the Warden
may close only a request that came to them. That file wasn't in the handoff, so I asked HQ. HQ
approved changing that one sentence to the text I proposed (the handoff's ~07:50 UTC section). I
changed only that sentence; the paragraph's lines are rewrapped to stay within 100 characters.

## Tests and checks

Each new test was written first. The ones that prove the new behavior failed on `36978cc`:

- `tests/orchestrator/test_closing.py`, three tests added; no existing assertion changed:
  - `test_stuck_work_may_be_closed_whichever_door_it_came_in_by` (both doors): failed on the base.
  - `test_stuck_and_stopped_work_is_refused_as_stopped`, and
    `test_stuck_and_closed_work_is_refused_as_closed`: these guard the order, so they passed on the
    base as well, and mutation (b) shows the first one catches a wrong order.
  - The module docstring's first paragraph now names stuck work.
- `tests/orchestrator/close/test_closing_stuck_work.py` (new), on work made stuck with
  `tests/orchestrator/stuck/conftest.py`'s `stuck` fixture, imported with `__all__` as
  `tests/decide/test_decide_on_the_record.py` does:
  - stored, with one `Closed` at Release in the stuck round naming the Warden;
  - the next step is `CLOSED` with no alert, and it adds no entry and no line;
  - not past its limit at twice Release's limit later;
  - a second close is refused as `CantClose.CLOSED`;
  - work at Release that isn't stuck is refused as `DIDNT_COME_TO_THE_WARDEN` (this one passed on the
    base, as it guards behavior that stays).
- `tests/instance/web/wardens_paths/test_the_close_route.py`: `test_stuck_work_is_closed` closes a
  stuck work through `POST /closes` (200, stored, one `Closed` at Release). It takes the `stuck`
  fixture with the file's own `flow`, then copies the entries to PostgreSQL as the `came` fixture
  does. No existing fixture changed.

Mutations, each run against `tests/orchestrator/test_closing.py` and `tests/orchestrator/close/`:

- (a) The stuck branch dropped from `refusal_to_close`: six tests failed, among them
  `test_closing.py::test_stuck_work_may_be_closed_whichever_door_it_came_in_by` and
  `close/test_closing_stuck_work.py::test_stuck_work_is_closed_by_the_warden_at_release_in_its_round`.
- (b) `stuck` checked before `stopped` (`if place.stuck is not None: return None` placed ahead of the
  stopped refusal): `test_closing.py::test_stuck_and_stopped_work_is_refused_as_stopped` failed.

`make check`, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_479` (local PostgreSQL):

- On `2c90b82`, before the scope amendment: `all checks: passed`, with 9,057 tests collected and
  9,057 passed (base: 9,047). Recorded failures: 0 failed.
- After the amendment, with this report committed and `origin/main` merged: `all checks: passed`,
  with 9,057 tests collected and 9,057 passed, and recorded failures 0 failed. I ran it again after
  writing this line into the report, with the same answer. No timing-only failure appeared.

`origin/main` was merged before the push; it had nothing new beyond `36978cc`.

`code-standards risk --repo .` answered `normal`, so `vendor-review` wasn't needed.
`/code-review` (medium) found no correctness bugs and two nits. I fixed the first, the stale package
docstring, with HQ's approval. I didn't take the second, which proposed rewording
`DIDNT_COME_TO_THE_WARDEN`'s text, because HQ's choice 1 keeps it unchanged.

## Files changed

- `src/sds/orchestrator/closing.py`: the stuck branch and the module docstring.
- `src/sds/orchestrator/close_the_work.py`: module docstring only.
- `src/sds/orchestrator/entries.py`: `Closed`'s docstring only.
- `src/sds/instance/web/wardens_paths.py`: module docstring only.
- `src/sds/orchestrator/__init__.py`: one sentence of the package docstring (scope amendment).
- `tests/orchestrator/test_closing.py`: three tests and a helper added; module docstring.
- `tests/orchestrator/close/test_closing_stuck_work.py`: new.
- `tests/instance/web/wardens_paths/test_the_close_route.py`: one test added, and the `stuck`
  fixture imported.
- `docs/superpowers/reports/p2-s4-close-stuck-work-report.md`: this report.

## Self-review

- The change is one condition. The stuck branch is folded into the existing last refusal
  (`came_to_the_warden is None and stuck is None`) instead of a new early return, so the order of the
  other refusals can't change.
- `Place.stuck` is read only where the work stands (`_last_here`), so a stuck entry from an earlier
  round doesn't open the close. That's `place.py`'s behavior, which I didn't touch.
- The `Stuck` entry stays in the record after the close (rule 28). The conveyor answers `CLOSED`
  before `STUCK`, as `tests/orchestrator/stuck/test_the_conveyor.py::test_a_close_after_it_takes_effect`
  already shows, so closed stuck work raises no stuck alert. The new close test checks
  `step.alert is False`.
- Small choice: the door parametrization in `test_closing.py` sets `door` on the place directly.

## Concerns

- None blocking. The only file outside the handoff's list was approved by HQ as a scope amendment.

## Rules followed

- **Rule 5 (the flow runs one way):** a close ends the work where it stands; nothing returns to
  Decide. Unchanged path.
- **Rule 6 (every stage is accounted for):** the close adds no "nothing was needed" lines, as a close
  at Propose adds none; the new test checks `flow.lines()` is unchanged after the close and a step.
- **Rule 9 (a breaking change never rolled out):** doesn't apply; the close calls no module and
  rolls nothing out.
- **Rule 10 (two acceptances):** doesn't apply; the close adds no acceptance.
- **Rule 11 (the record names who acted):** the `Closed` names the Warden the token checker names;
  the new tests check `entry.by == WHO_CLOSED`.
- **Rule 18 (no instance holds the full hosting credential):** doesn't apply; no credential is
  touched.
- **Rule 21 (work never waits silently):** closed stuck work is answered as `CLOSED` and is never past
  its limit; tested.
- **Rule 23 (a secret goes from the store to its user):** the route's answers still repeat neither the
  token nor the work's name; no answer or log line changed. The existing rule-23 tests pass.
- **Rule 27 (Release puts live the exact candidate):** doesn't apply; the close releases nothing.
- **Rule 28 (SDS only adds to the record):** the close adds one entry; the `Stuck` entry stays.
- **Rule 30 (outside input is checked):** the close's arrival checks are unchanged and still run
  before the record is read.
- **Rule 35 (the Warden's stop outranks everything):** the close path's stop handling is unchanged;
  the existing `tests/orchestrator/close/test_rule_35.py` passes.
- **Rule 36 (a rolled-back change is held):** doesn't apply; a hold's lift is left out on purpose.

No rule test was added: this changes the area's existing close, and the behavior is tested with
ordinary tests in the files the handoff names.

## Build qualities

1. **One home:** who may close is still only `refusal_to_close`'s to say; no copy elsewhere.
2. **Couldn't check:** unchanged; the close's couldn't check answers are untouched.
3. **One part, one job:** the change is one condition in `refusal_to_close`.
4. **A stated contract:** `refusal_to_close(place) -> CantClose | None` is unchanged in shape, and its
   tests check it.
5. **Tests prove behavior and run:** new tests, both mutations caught, and `make check` collects them.
6. **Nothing dead stays:** no code left unused.
7. **Documents say what the code does:** every docstring that said stuck work can't be closed now says
   it can, including the package docstring (scope amendment).
8. **A standard checked by a machine:** no new standard.

## Standards followed

- **Code Brain 4 (BLOCK), never swallow an exception:** no handler added or changed.
- **Code Brain 5 (BLOCK), never log or echo secrets or full request bodies:** no reply or log line
  changed; the route still repeats neither the token nor the work's name.
- **Code Brain 3 (BLOCK), structured JSON logs:** no log line added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format pass,
  `make check` is green, and the tests are behavior tests written before the code.
