# Question: p2-s4-second-close (W-523)

All seven "What to build" items are built and committed on `hq/p2-s4-second-close` (`4b5e21f`, not
pushed yet). The new tests pass, and pyright, ruff, and the words, areas, and exception text checks
pass. `/code-review` (high) found one defect that comes from item 2 as written, so I'm asking
before I change the design.

## The defect: one fixed name allows one second-close row per work

Item 2 says the second close's key name is "one fixed text". A `Closed` key is `(Closed, work,
stage, round, name)`. The second close is always at Watch and report, and the round never changes
there. So the record can hold **one** second-close row per work, ever.

Rule 21 race, with every step as built:

1. Work is closed or cancelled, then stopped at Watch and report (stop 1, name `""`).
2. The Warden sends a retry and a second close at about the same time. Both read stop 1 showing,
   and both pass `may`.
3. The retry is added first and lifts stop 1. The second close (`name="second"`) is added after it.
   The record takes both rows.
4. The second close doesn't count: the record, read before it, holds no stop on ended work. It's
   kept with no effect, and the act refuses it with `CantClose.CLOSED` or `CANCELLED`, because
   `may` reads the work as not stopped. That's correct, and so far no harm is done.
5. The stage reruns and stops again (stop 2, name `"2"`, a new alert).
6. The Warden sends a second close. `made` builds `Closed(second=True)` with the same key as the
   row kept in step 3. One of two things happens:
   - The account text differs: the record raises `ConflictError`.
   - It's the same: the record takes it as a repeat and adds nothing.

   Either way `place.closed_again` stays None, `unstored` gives text, and `may` gives None because
   stop 2 shows. The answer is **couldn't check on every attempt, for good**. The work stays
   stopped, and only a retry can move it.

The reverse order is also lost for good. If the second close lands before the retry, the close wins
and the retry has no effect, which is correct.

## What I'd do (please pick one)

**A (recommended). Name the second close by the stop it ends**, as `Retried` names the stop it
lifts. The name is `"second"` for the first stop at its place (`""`), and `"second <n>"` for stop
`n` from 2 (`stop_name`'s numbering). A row named `""` still reads as a first close, and a row
named `"second"` reads as the second close of stop 1. Any other name is refused when read
(rule 28). There's still no migration and no new entry kind, and the name never collides with a
first close. A second close then counts when it names the stop showing on ended work at its place
in the record. This also makes `_closed_again` one cheap check per second close. Today it re-reads
the place from the entries before each second-close row, which the review flagged as a nit.

**B. Keep the one fixed name.** Report the race as a known limit in the report, with a follow-up.
The Warden's own two acts would have to cross within one read-and-add for it to happen.

## Smaller items I'll put in the report under concerns (no answer needed unless you disagree)

- Readers: `instance/web/record_reply.py:95` (`CLOSED: place.closed is not None`) and
  `change_manager/pages.py:156` keep reading the first close, as the handoff says. After a second
  close of **cancelled** work they show cancelled=true, closed=false, stopped=false, so nothing
  there shows the Warden's second close. The conveyor's step says `CLOSED`. Per the stop points I
  haven't touched them. A follow-up could have them show `closed_again`.
- Count: the collected count is 11,528, which is 11,434 + 89 new tests + 1 new broken-record case
  (`KeysACloseWithoutItsName`) + 4 cases from the two new samples (`test_rows.py` and
  `record/test_rule_11.py` parametrize over `every_kind`).
- No existing test needed changing. None pinned "closed or cancelled work stopped at Watch and
  report can't be closed".

My test database `sds_test_hq_w_523` still exists, and I'll drop it when I finish.
