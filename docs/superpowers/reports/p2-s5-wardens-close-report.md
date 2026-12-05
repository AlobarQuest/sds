Outcome: done

# Report: the Warden closes a request that came to the Warden (p2-s5-wardens-close)

Worker W-447. Branch `hq/p2-s5-wardens-close`, from `origin/main` at `21f4733` (main hasn't moved
since). PR against `main`, not merged.

## What I built

HQ's seven choices, as written:

1. **`Closed`** in `orchestrator/entries.py`, shaped like `Cancelled` (work, stage, round, by, at),
   `by_whom = {ActorKind.WARDEN}`. It subclasses `Entry` directly, has no stage limit of its own (who
   may close where is `closing.py`'s), and holds no body. A `bodies.KINDS` row (`_no_body`,
   `_closed`) and an `every_kind` sample (`Closed` at Propose, round 3, by the Warden). No
   migration. Rule 11's count is 15.
2. **`orchestrator/closing.py`**: `CantClose` (CLOSED, CANCELLED, STOPPED as "closing stopped work
   isn't built yet", FINISHED, DIDNT_COME_TO_THE_WARDEN as "it didn't come to the Warden") and
   `refusal_to_close(place) -> CantClose | None`, read from `Place` alone, with no couldn't check.
3. **`Place.closed`.** `place.py`'s `_cancelled` became `_ended`, one pass that gives the first
   cancel or close that counts, so at most one of `cancelled` and `closed` is set. A stop before
   either ends both, as before. A cancel counts only if the move to Release and an approval that
   isn't the client's didn't come before it, as before. `refusal_to_cancel` refuses closed work
   with the new `CantCancel.CLOSED`. To stay under Ruff's complexity limit, its "the work has
   ended" checks moved to a helper, `_ended`, in `cancelling.py`, in the same order.
4. **The conveyor, the limits, and the read.** `StepKind.CLOSED` ("the Warden closed the work"),
   checked right after the cancel, not an alert, with no act. `limits.past` gives None for closed
   work. `record_reply` gives `"closed"` beside `"cancelled"`. On rule 6: a cancel adds no "nothing
   was needed" lines, and neither does a close (tested).
5. **`orchestrator/close_the_work.py`**: `CloseArrival(work, token, at)` and
   `close_the_work(record, checker, arrived) -> IntakeAnswer`, step for step the cancel's: the
   token first, then the fields, the key screens, and `holds_the_token`; the place;
   `refusal_to_close`; one `Closed` where the work stands; the read after the add; `ConflictError`
   read from the record; other errors through `refusal_of_adding(error, Refusal.CANT_CLOSE)`. New
   `Refusal.CANT_CLOSE` ("the Warden can't close the work"), its detail the `CantClose` value.
   **Sharing:** two copies. `_checked`, `_place`, and `_after_adding` are close copies of
   `cancel_my_work`'s. I own `cancel_my_work.py` for the `who_asked` call only, so I couldn't move
   them to one home without touching more of it. No third copy appears in this piece, since
   `decide/add_an_answer.py` has its own differing checks. If piece 2 or a later act (a hold's
   lift, a retry) needs the same three, that's the time to move them to one home.
6. **`who_asked(checker, token, *, expects)`.** The keyword is required. It raises `ValueError` if
   `expects` isn't in `PEOPLE`, gives the actor only when its kind is `expects`, and otherwise
   answers couldn't check ("the login check named someone this path doesn't accept"). The four
   callers pass `ActorKind.PERSON_AT_THE_CLIENT`; the close passes `ActorKind.WARDEN`.
   `TokenAnswer` accepts an actor whose kind is in `PEOPLE`. `LoginTokenChecker` is unchanged and
   still names only a person at the client.
7. **Rule 7:** the close adds one `Closed` and nothing else, tested by reading every entry before
   and after, and again after three more steps.

## Tests and checks run

The tests were written first and failed for the right reason (`ModuleNotFoundError` on
`close_the_work`) before the code existed.

- New tests: `tests/orchestrator/close/` (`conftest.py`, `test_close_the_work.py`,
  `test_rule_7.py`, `test_rule_11.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_28.py`,
  `test_rule_30.py`, `test_rule_35.py`), `tests/orchestrator/test_closing.py`,
  `tests/intake/test_who_asked.py`, and one through-the-path test per client path:
  `tests/orchestrator/cancel/test_a_login_that_names_the_warden.py`,
  `tests/decide/test_a_login_that_names_the_warden.py`,
  `tests/intake/test_a_login_that_names_the_warden.py`. A cancel of closed work, through the
  cancel path, is refused as closed in `tests/orchestrator/cancel/test_closed_work.py`. The read
  shows `closed: true` in
  `tests/instance/web/client_paths/reading/test_a_closed_work.py`.
- The handoff's list is covered: stored, with one `Closed` naming the Warden at Propose's round;
  the conveyor answers `CLOSED` and adds nothing; `limits.past` is None; the read shows closed.
  Rule 7. Rule 11 at the entry and at the record (a row with any other `by_kind` is
  `UnreadableEntryError`). Each refusal by name: a request at Decide, "something happened" work,
  closed, cancelled, stopped, finished. Couldn't check when the record can't be read, or the work
  hasn't entered the flow. The first wins: cancel after close (`CantCancel.CLOSED`), close after
  cancel, a close that loses to a cancel on the re-read (kept with no effect, refused by name), a
  close whose add conflicts with another Warden's close (refused as closed). D-128 both ways at
  `who_asked`, and through each client path (couldn't check, nothing added). Rules 23 and 30.
  Rule 28. Rule 35.
- `make check` with `SDS_TEST_DATABASE` set to `sds_test_hq_w_447`: passed; figures are
  under "Final check".
- `uv run pyright`: 0 errors. `ruff check` and `ruff format --check`: clean.

### Final check

CI on PR #85, run 47547162258, at `a00c72d` (the last code commit; this report's own commit
changes only this file). The figures come from the log:

- `tests: passed (6950 tests collected, 6950 passed)`: 6,847 at `21f4733`, plus 103 new.
- `recorded failures: 0 failed`
- `areas: passed (517 files of code)`
- `words: passed (525 files)`
- `all checks: passed`

Locally, `make check` with my test database gave `all checks: passed` on the same code.

## Files changed

Source: `src/sds/orchestrator/entries.py`, `place.py`, `cancelling.py`, `conveyor.py`,
`limits.py`, `__init__.py`, `cancel_my_work.py` (the `who_asked` call and its `ActorKind` import),
new `closing.py` and `close_the_work.py`; `src/sds/record/bodies.py`, `samples.py`;
`src/sds/intake/keeping.py`, `answers.py` (the refusal and its docstring line), `add_a_request.py`
(the call and its import); `src/sds/decide/add_an_answer.py` (the call and its import);
`src/sds/instance/web/client_paths.py` (the call and an `ActorKind` import);
`src/sds/instance/web/record_reply.py` (the key and the docstring line naming it);
`src/sds/identity_and_secrets/login_tokens.py` (`TokenAnswer`'s check, its message and docstring,
and the `PEOPLE` import).

Tests changed (the three pre-authorized): `tests/orchestrator/test_rule_11.py` (14 to 15),
`tests/instance/web/client_paths/reading/test_the_read_route.py` (`"closed": False`),
`tests/identity_and_secrets/test_login_tokens.py` (the Warden row removed, and two tests added:
the Warden and a person are accepted; a model, a module, and an instance are refused). New test
files are listed under "Tests and checks run". The one new conftest is
`tests/orchestrator/close/conftest.py`; no existing conftest changed.

## Self-review

- `/code-review` (medium) gave four nits. I changed nothing for them:
  - A repeated close by the same Warden answers stored. That's the cancel's behavior, and rule 21
    makes a repeat safe.
  - A Warden token at a client path is couldn't check, not refused. D-128, as the handoff chose.
  - The read reply has a new key. The handoff chose it.
  - `Place` would honor a `Closed` placed after the move to Release. The only way one is added is
    `close_the_work`, which needs work that came to the Warden at Propose; such work doesn't move.
- `code-standards risk`: **high-risk** (auth and secrets, through `login_tokens.py` and the login
  tests). `vendor-review`, with review directory `/tmp/w447-vr-FhEP`: **approved**. Claude: approve,
  0 findings. Codex: approve, 0 findings. agy: off by configuration. Nothing dropped, so nothing to
  reproduce.

## Concerns

- `tests/orchestrator/cancel/test_rule_11.py` has a comment saying `TokenAnswer` refuses to name
  the Warden. That's no longer true. The test still passes, through the new couldn't check, but the
  file isn't mine to change. A later piece can reword it.
- Small choices the model leaves open:
  - `Closed` has no stage limit of its own.
  - A cancel that doesn't count no longer stops `_ended` from looking further, so a later close
    can count. Cancels behave as before, since once one doesn't count, no later one does.
  - `who_asked` raises `ValueError` for an `expects` that isn't a person. That's a caller's bug,
    not an answer.
  - The not-in-the-flow reason reads "so where it stands can't be read", not the cancel's
    "its door".
- Each caller's `who_asked` change also needed an `ActorKind` import in that file. The import is
  the only other line touched.
- Every reader of a cancel in `src` was checked for a close's branch: all are in this change except
  `decide/answering.py`, which the handoff excludes (closed work never reaches Decide).
- Standards: nothing beyond the handoff's list was touched. No log line, secret store, or API
  surface was added.

## Rules followed

- **1** (no change without a decision): a close ends work and changes nothing in a member, so it
  needs no approval. It adds no approval.
- **2** (SDS acts alone only where covered): SDS doesn't close; only the Warden does, through the
  close path. The conveyor only reads the close.
- **4** (one front door): no work enters here; the close acts on work already in the flow.
- **5** (the flow runs one way): closed work goes no further and never returns to Decide.
- **6** (every stage accounted for): a close adds no "nothing was needed" lines, as a cancel adds
  none. Tested.
- **7** (only the client approves): the close adds only a `Closed`. Tested before and after. A
  Warden's token can't answer, request, or cancel at a client path. Tested through each path.
- **8** (house rules): untouched. A cancel of house-rule work is still refused.
- **11** (the record names who acted): `Closed` accepts only the Warden at the entry and in a row.
  The path names whoever the checker names, and only when that's the Warden.
- **12** (an instance holds only its own client's secrets): no secret is held or added.
- **14** (instances differ only in settings and secrets): no instance-specific code; the close is
  the same in every instance.
- **15** (one repeatable process creates an instance): not touched.
- **19** (a member's app can't reach its instance): no route is added; the instance's route is
  piece 2.
- **26** (each part has only the access it needs): the close path only reads and adds to the
  record, as the cancel path does. The read reply gains one key.
- **33** (everything pinned): no dependency added; `uv.lock` unchanged.
- **21** (work never waits silently; a retry is safe): closed work is never past its limit, and
  came-to-the-Warden work is until it's closed. A close sent again is refused and adds nothing.
- **23** (secrets never in the record or a log): no answer repeats the token or the work's name. A
  name holding its own token, or a secret's shape, is refused as a secret.
- **24** (an exposed secret): not touched; no secret is exposed or rotated here.
- **28** (SDS only adds): the close only adds. The same close again adds nothing. Another Warden's
  close in the same place is a conflict.
- **30** (checked before use): the close's type, token, name, and time are each checked and
  refused by name.
- **31** (an approval is proven): no approval is added. The close is tied to the Warden the checker
  names.
- **35** (the Warden's stop outranks everything): with the stop set, closed work is still read as
  closed, as cancelled work is, and no act happens. Tested.

## Build qualities

1. One home for each fact: `CantClose` and `refusal_to_close` say who may close, and `_ended` in
   `place.py` decides which end won. The path's checks are a second copy of the cancel's (see
   "What I built", choice 5).
2. Couldn't check is never fine: a record that can't be read, a checker that raises, or a checker
   that names another kind of person is couldn't check.
3. One part, one job: `closing.py` decides, `close_the_work.py` carries the close, and `place.py`
   reads it.
4. A stated contract: `refusal_to_close`'s return type, and `Refusal.CANT_CLOSE` with its detail.
   Tests check both.
5. Tests prove behavior through the path and the conveyor, and they run in `make check`.
6. Nothing dead: `_cancelled` is gone, replaced by `_ended`.
7. Documents match: the orchestrator's area statement, the conveyor, `Place`, `limits`,
   `cancelling`, `keeping`, `answers`, `TokenAnswer`, and `record_reply` docstrings were updated.
8. Checked by a machine: Ruff's complexity limit held, and the words and areas checks passed.

## Standards followed

- **Code Brain 4** (no swallowed exception): each `except` in `close_the_work.py` gives an answer
  by name, with a comment saying why it isn't swallowed, as `cancel_my_work` does.
- **Code Brain 5** (no secrets echoed): no answer repeats the token. A checker's reason is
  scrubbed, and a checker's exception is named by type. Tested.
- **Code Brain 3** (structured logs): no log line added.
- **Code Brain 8** (no internals in an answer): errors are named by type, never by text.
- **Road `auth`**: this piece checks only which person the checker names. `LoginTokenChecker` and
  the login service are unchanged.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`**: Ruff, Pyright, and the full
  `make check`. No suppression comments added.
