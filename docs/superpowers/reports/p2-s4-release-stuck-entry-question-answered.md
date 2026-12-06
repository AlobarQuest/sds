# Question: the stuck entry (W-474)

No code is written yet. I surveyed the files the handoff names at `09290bf` and found one stop point
and four questions about files outside the handoff's list. All five are below, so one answer settles
them. Each item gives what the handoff says, what the code says, and what I recommend.

## 1. An existing test assertion must change beyond choice 8 (stop point)

- **The handoff, choice 6:** `STEP_CONDITIONS` maps `StepKind.STUCK` to `Condition.STUCK`.
- **The code:** `tests/instance/test_rule_2.py:61`,
  `test_rule_2_the_existing_conditions_are_unchanged`, compares the whole of `STEP_CONDITIONS` by
  equality with a three-item dict (refused, stopped, came to the Warden). Adding `StepKind.STUCK`
  fails it, and no design meets choice 6 without changing that assertion.
- **I recommend:** add `StepKind.STUCK: "stuck"` to the expected dict there, and change nothing
  else in the test. The three existing pairs stay asserted as they are, so the test still proves
  what its name says.

## 2. Where the record's new named refusal lives

- **The handoff, choice 2:** the record refuses a `Stuck` that names no `Replied` "as it refuses a
  reply that answers no call", by name with a fixed reason (Code Brain 4). The owned files are
  `reply_check.py` or a new file beside it.
- **The code:** every named refusal of the record is in `src/sds/record/errors.py` ("What the record
  refuses, by name"), which isn't on the owned list. `RefusedReplyError`'s docstring is about
  replies only, so reusing it would misname the refusal.
- **I recommend:** add `RefusedStuckError(RecordError)` to `errors.py`, beside `RefusedReplyError`
  (build quality 1: one home for the record's refusals). The fallback, if `errors.py` stays closed,
  is to define it in the new `src/sds/record/stuck_check.py`.

## 3. Which file "that file" means

- **The handoff, Setup:** "a new file beside it for choice 2, wired into the record's one path where
  `reply_check` is wired, and that file".
- **The code:** `reply_check.refusal_of` is wired in only at `src/sds/record/postgres_record.py:13`
  and `:130` (`PostgresRecord.add`'s `check`).
- **I recommend:** read "that file" as `postgres_record.py`. Confirm, and I add the `Stuck` check
  there beside `_check_reply`, and in the test's `InMemoryRecord`
  (`tests/orchestrator/conftest.py`, which is in an owned test directory).

## 4. The record contract's docstring

- **The handoff:** doesn't name `src/sds/orchestrator/record.py`.
- **The code:** `Record.add`'s docstring in `src/sds/orchestrator/record.py:17` lists what adding
  checks: a `Replied` with no `Called`, and a secret's shape. After choice 2 it leaves out the new
  refusal (build quality 7).
- **I recommend:** add one sentence there: adding a `Stuck` raises, without repeating it, when the
  record holds no `Replied` of its call name at its work, stage, and round.

## 5. The record's conformance check

- **The handoff:** "Rule 29's and the conformance counts follow `every_kind`; don't edit their
  numbers". It doesn't name `src/sds/record/conformance.py`.
- **The code:** `conformance.check_record` holds a point for each refusal of the record, such as
  `_a_reply_to_no_call_is_refused` (`conformance.py:123`). Without a new point, nothing checks that
  a record that's joined in, such as `PostgresRecord`, makes choice 2's refusal (build quality 4).
- **I recommend:** either one, as HQ prefers:
  - Add `_a_stuck_naming_no_reply_is_refused` to `conformance.py`'s points. That adds one point to
    every conformance run, and it needs no change to an existing assertion.
  - Leave `conformance.py` as it is, and list the missing point as a follow-up in the report. In
    that case, choice 2's tests run against both `PostgresRecord` and the in-memory record.
