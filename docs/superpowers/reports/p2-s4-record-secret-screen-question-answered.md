# Question: six reply tests change their answer, in a file I don't own

Worker W-373, branch `hq/p2-s4-record-secret-screen`, at commit `ad7abe3` (work in progress, not pushed).

## What happened

The handoff says to screen what `row_of` gives, and to screen before the repeat and reply checks. With the screen
in `PostgresRecord.add`, six ordinary tests (not rule tests) in `tests/record/test_replies.py` fail:

- `test_a_reply_its_call_does_not_allow_is_refused_and_not_repeated`, for the cases `{'data': b'...'}`,
  `{'data': None}`, `{'acted_on': ['app']}`, `{'cost': True}`, and `{'cost': '...'}`.
- `test_something_that_is_not_a_reply_is_refused`.

Each adds a `Replied` whose reply can't be made a row. It expects `RefusedReplyError` from the reply check. The screen
now runs first, and `row_of` refuses the entry with `CantBeKeptError`. The entry is still refused, nothing is added,
and the message doesn't repeat the reply (the screen passes it through `redacted()`). Only the error's kind changes.
Before this change, the reply check ran before `row_of` in `PostgresRecord.add`.

No existing test's entry trips the screen. No rule test changed its answer. The recorded failure (`test_rule_2`) still
fails.

`tests/record/test_replies.py` isn't in the files I own, so this is a stop point.

## Options

1. **Change the six tests (recommended).** Expect `CantBeKeptError` for a reply that can't be made a row, and keep the
   checks that the message doesn't repeat the value, has no cause, and that nothing is added. Keep `RefusedReplyError`
   for the cases that can be made a row (`acted_on` or `deleted` outside what the call allows, `cost: -1`), which still
   reach the reply check. The contract's order stays as the handoff says, and `reply_problem`'s type checks stay
   tested through the conveyor's tests.
2. **Screen only an entry that can be made a row.** When `row_of` refuses, the screen lets the entry go on, and the
   reply check or the insert refuses it later. Nothing that can't be made a row is stored, so nothing unscreened is
   kept. But it's a deliberate swallow, which Code Brain 4 says has to be logged, and Code Brain 3 says to add no
   logging here. A `ConflictError` from the repeat check could also repeat a secret held in `work`.
3. **Screen the entry's own fields, not the row.** This departs from the handoff's "screen what `row_of` gives".

May I change those six tests in `tests/record/test_replies.py` as option 1 describes?
