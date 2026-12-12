# Question: p2-s4-unknown-before-retry (W-556)

I've written no code yet. Both points below come from reading the base at `d452f9f`. Building items 1 and 2 as
written needs files outside the handoff's list, so I'm asking before I start. I give one recommendation for each.

## 1. The record refuses a `Retried` at Watch and report that names a reply

`sds.record.retried_check.refusal_of_retried` accepts a `Retried` only when it names a kept entry of a kind that
`entries.RETRY_NAMES[stage]` gives. Today `RETRY_NAMES[Stage.WATCH_AND_REPORT]` is `(Stuck, Stopped)`. The retry
item 2 asks for names the health read's call, `HEALTH` or its try name. No `Stuck` or `Stopped` has that name, only a
`Replied`, so both the PostgreSQL record and the fake record in `tests/orchestrator/conftest.py` would refuse it
(`NAMES_NOTHING_TO_RETRY`).

- **(a) Recommended.** Add `Replied` to `RETRY_NAMES[Stage.WATCH_AND_REPORT]` in `src/sds/orchestrator/entries.py`.
  Also correct the text that states the rule: `Retried`'s docstring and the comment above `RETRY_NAMES` in
  `entries.py`, the `Record.add` docstring in `src/sds/orchestrator/record.py`, and `retried_check.py`'s docstring
  and `NAMES_NOTHING_TO_RETRY`. The fact keeps its one home. The record takes any kept Watch and report reply's name,
  just as it already takes any kept Release reply's name. The Warden's act narrows this to the health read case.
  `names_a_stop_at` is unaffected, because it tests only for `Stopped`. This needs no migration or new entry kind.
- **(b) Within the list.** Special-case only `retried_check.py`: at Watch and report, also accept a `Replied` whose
  call name is a try of `health_after.HEALTH`. That splits the fact across two homes (build quality 1). It also leaves
  `RETRY_NAMES`'s comment, `Retried`'s docstring, and `Record.add`'s docstring wrong (build quality 7). Finally, it
  makes `sds.record` import `sds.watch_and_report`.

## 2. The retry's check sees only `Place`, which can't tell the case

`one_act.take` calls `act.may(place, at)`, and `_may_retry` passes only `Place` to `refusal_to_retry`. There are
three facts to read:

- that this round's health read failed;
- that `failing_before_the_merge` gives None;
- that the candidate holds no statement.

`Place` holds only the first, as `place.replied`. The other two need the entries: the round's Release entries and
its `Made`. `Place` can't compute them in `place.py`, because importing `sds.release.failing_before` there is an
import cycle: `failing_before` imports `this_round`, which imports `place`.

- **(a) Recommended.** In `src/sds/orchestrator/one_act.py`, pass `kept` to `may` as
  `may(place, kept, at)`, at both call sites. That's the entries `take` has already read. The other acts' `may`
  functions take the extra argument and ignore it: `cancel_my_work.py`, `close_the_work.py`, and `lift_the_hold.py`.
  The check then reads the same read the act adds from, so it has no second read and no couldn't-check path of its
  own. No test calls `may` directly.
- **(b) Within the list.** `retry_the_work.py` passes the `Record` into `_may_retry`, which reads
  `record.entries(work)` a second time. Any error there gives its own couldn't-check answer. The facts it reads
  can't change within a round, so the second read is safe. But each retry then costs two reads, three after the
  add, and it copies `one_act._read`'s error handling.

## What I'll build once answered

Everything else is as the handoff says. I'll put one helper in `watch_and_report/health_after.py`. It places a failed
health read from the record: its before answer and whether the candidate holds a statement. That one helper serves
the retry's check (through `waiting.py`), `rolls_back`, and the close's account.

My recommendation is 1(a) and 2(a). If you want to stay within the list, 1(b) and 2(b) both work, and I'll record the
costs above in the report's concerns.
