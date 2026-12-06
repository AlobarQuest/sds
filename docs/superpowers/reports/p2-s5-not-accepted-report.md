Outcome: done

# Report: a client who doesn't accept ends the work (p2-s5-not-accepted)

Worker W-461. Branch `hq/p2-s5-not-accepted`, from `origin/main` at `f6440e6`. `origin/main` hadn't
moved when I merged it before the push. PR: AlobarQuest/sds#99, against `main`, not merged.

## What I built

I built HQ's eight choices as written:

1. **`NotAccepted`** in `orchestrator/entries.py`, beside `Accepted`. It's by a person at the client
   only, at Release (`_check_release`), with `reason: str | None = None`. Its key has no name. The
   reason check is the same one `Answered` uses: I moved it to one helper, `_check_reason(reason,
   what)`, so the rule has one home (build quality 1). `Answered`'s message is unchanged ("an
   answer's reason is text, or there's none"). `NotAccepted`'s message is "a reason for not
   accepting is text, or there's none". `Accepted` doesn't change.
2. **The record keeps it.** `bodies.py` has `_not_accepted_body` (`{"reason": entry.reason}`) and
   `_not_accepted` (`fields.text_or_none("reason")`), in `KINDS`. `every_kind` gains a `NotAccepted`
   at Release, round 3, by the client. Its reason has the same odd text as the refused `Answered`
   sample's, with leading and trailing space, quotes, `é`, an emoji, a backslash, and a second line.
   No `Accepted` sample is at round 3. No migration.
3. **Where the work stands.** `Place.not_accepted: NotAccepted | None`. `_clients_answer(entries,
   round)` replaces `_accepted`. It gives the first `Accepted` or `NotAccepted` in the round that
   comes after Verify's line in that round, so `accepted` and `not_accepted` are never both set. It
   never raises. The record's key is unchanged.
4. **The end.** In `next_move._forward`, after `_sds_check_accepts` says no, a `not_accepted` place
   gives `MoveTo(LAST, place.round, accounts_for=AFTER_VERIFY, because=...)`, as D-124's end does.
   Work something happened to start returns before this check, so it never reads the entry.
5. **The lines name the round.** `MoveTo` gains `because: str | None = None`. `_account_for` uses
   it when set, and today's derived text otherwise. Here it's `f"the client didn't accept round
   {place.round}"`, so both lines read "nothing was needed, because the client didn't accept round
   N". No fact is added, and nothing holds the entry's reason.
6. **A cancel isn't changed.** `_ended` and `_cancel_counts` are untouched. What a cancel added
   after a `NotAccepted` does today, pinned in `tests/orchestrator/not_accepted/test_a_cancel.py`:
   - Before the step that ends the work, the work is still at Verify and hasn't moved to Release or
     later, so a cancel at Verify in that round counts. The step answers `CANCELLED`, and no
     Release or Watch and report line is added.
   - Once the work has moved to Watch and report, that move is in `Cancelled.too_late`, so
     `_starts_release` holds and a later cancel doesn't count. The step answers `FINISHED`.
7. **Docstrings.** `next_move.py`'s module docstring has a paragraph for the end. `Place`'s
   docstring names `not_accepted` and the first-answer-stands rule. `MoveTo`'s docstring explains
   `because`, and `_account_for`'s docstring says its lines may hold a round's number and a move's
   `because`. I left `release/__init__.py` and `change_manager/__init__.py` unchanged.
8. **The word.** `words` passed. `NotAccepted` and the line's text needed no exception.

`release/stage.py`'s `_check_accepted` reads `place.accepted` from `where_it_stands` for work
someone asked for, so it reads the same helper. For other work, it reads `AcceptedByCheck` from the
entries itself, unchanged. Release isn't reached for not-accepted work, which never moves there.

## Tests and checks

I wrote the tests first. Before the entry existed, both new test directories failed on import
(`cannot import name 'NotAccepted'`). With only the entry, the body, and the sample in place, 29 new
tests failed: every conveyor and place test, plus two of my own test mistakes, which I fixed. Then
`place.py`, `next_move.py`, and `conveyor.py` made them pass.

- **New tests**, 73 in all: 49 under `tests/orchestrator/not_accepted/` and 24 under
  `tests/record/not_accepted/`.
  - `tests/orchestrator/not_accepted/`:
    - `test_the_entry.py`: refused at every stage but Release; a blank or non-text reason refused;
      no reason allowed; the reason kept as given; a key with no name, so one per round; a kind of
      its own.
    - `test_rule_11.py`: refused for the Warden, an instance, a module, and a model; named for a
      person at the client.
    - `test_rule_6.py`: the two lines' exact text for round 1 and for round 2; the steps after the
      answer are `MOVED`, `FINISHED`, `FINISHED`, with no alert; no later stage or station is
      called; a retry after one or both lines were added adds each line once.
    - `test_rule_5.py`: no move to Release before the lines' move; no further round, no
      `Stopped`, `Accepted`, or `AcceptedByCheck`; the lines come before the move.
    - `test_rule_10.py`: `next_move` gives the end with `because` for both good outcomes, the
      unchanged wait, and the unchanged move to Release. For something-happened work it gives
      `MoveTo(RELEASE, accepted_by_check=True)` for every approval. Through the conveyor:
      - An answer from an earlier round isn't read, and the work still waits.
      - An answer added before Verify's line isn't read, and the work still waits after Verify
        writes its line.
      - When both answers arrive, the first stands, both ways round, and no step is refused.
      - An answer before Verify's line doesn't stop a later `Accepted` from counting.
      - Something-happened work with a `NotAccepted` after Verify's line moves to Release,
        accepted by SDS's check.
    - `test_rule_21.py`: waiting work is past its limit after Verify's limit; finished work isn't;
      running the step again after it finished adds nothing.
    - `test_rule_23.py`: across every step of the run, only the `NotAccepted` entry holds its
      distinctive reason, and no step's text holds it.
    - `test_a_cancel.py`: the two pins from choice 6.
  - `tests/record/not_accepted/`:
    - `test_not_accepted.py`: on PostgreSQL, the row holds `{"reason": ...}`, with a reason and
      with none, and reads back equal through a second record. In memory and on PostgreSQL, another
      reason in the same round is a conflict, the same entry again adds nothing, and one per round
      is kept.
    - `test_rule_23.py`: a reason holding each of the seven secret shapes, built at run time, is
      refused by the record's screen. The refusal names the shape, never the value, and adds
      nothing. A clean reason is kept.
- **Existing tests:** no assertion changed except rule 11's count, which went from 15 to 16.
  `test_next_move.py`, `test_rule_5.py`, `test_rule_6.py`, the conveyor tests, and the record's
  rows, rule 23, rule 28, and rule 29 tests pass unchanged. The record's tests pick up the new
  sample through `every_kind`.
- **Mutations**, each run against `tests/orchestrator` and `tests/record`, then reverted:
  - Reading `NotAccepted` before Verify's line: 2 tests fail, the two before-Verify's-line tests.
  - Dropping `because`, which brings back "because Verify needed nothing": 7 tests fail.
  - Putting the reason in the lines: 8 tests fail, including the rule 23 search.
- **`make check`, locally**, with `SDS_TEST_DATABASE` naming my database `sds_test_hq_w_461`
  (created with `createdb`): `all checks: passed`. Lint, format, types, tests, areas, words,
  secrets, and secret files passed, and `recorded failures: 0 failed`. My first run failed `types`
  and `tests`. Pyright flagged `where_it_stands`'s optional result in a new test helper. I didn't
  read which test failed. After the helper asserted the place isn't None, both passed.
- **Collected tests:** 8,176 after. My first count at the start, and HQ's, was 8,101. A clean
  scratch tree of `f6440e6`, counted afterward by the same command, collects 8,103, and I didn't
  find why the first count differed. Per file, the only changes from `f6440e6` are the 10 new test
  files, which hold 73 tests: 8,103 plus 73 is 8,176. No existing file's count changed, so the
  record's tests that loop over `every_kind` gained no cases.
- **CI**, run 47636016250 on `2a8d2a3`: `all checks: passed`, with 8,176 tests collected and
  passed, and `recorded failures: 0 failed`. The tests check took about 8 minutes 51 seconds, from
  10:00:24 to 10:09:15 UTC.
- **`code-standards risk`:** `normal`, so I didn't run `vendor-review`.
- **`/code-review`** (medium) gave four nits, covered under "Self-review".

## Files changed

- `src/sds/orchestrator/entries.py`: `NotAccepted`, and `_check_reason`, shared with `Answered`.
- `src/sds/orchestrator/place.py`: `Place.not_accepted`, and `_clients_answer` in place of
  `_accepted`.
- `src/sds/orchestrator/next_move.py`: the end, `MoveTo.because`, and the module docstring.
- `src/sds/orchestrator/conveyor.py`: `_account_for` only.
- `src/sds/record/bodies.py`: the body, the reader, and the `KINDS` row.
- `src/sds/record/samples.py`: one `NotAccepted` in `every_kind`.
- `tests/orchestrator/test_rule_11.py`: the count, 15 to 16.
- New: `tests/orchestrator/not_accepted/` (a `conftest.py` and 8 test files) and
  `tests/record/not_accepted/` (a `conftest.py` and 2 test files).
- This report.

## Self-review

- `/code-review`'s four nits:
  1. A `NotAccepted` for something-happened work is ignored. Choice 4 says so, and a test pins it.
     Refusing it at write time is f2's job.
  2. `because` is a free-form string, not a closed type. I built the field choice 5 names. Today's
     only caller builds it from fixed text and the round, and the rule 23 test and the third
     mutation would catch the reason in a line. If HQ wants a closed type, that's a small follow-up.
  3. `_check_reason`'s docstring says "the client's reason". Both callers' reasons are the client's
     (`Answered` and `NotAccepted` are by a person at the client only), so I kept it. It sits beside
     `_check_release`, the other module-level check.
  4. A second answer of the other kind is kept and ignored, not refused. Choice 3 says so: f2's
     path refuses it before writing, and the read rule covers a race.
- **Small choices the model leaves open:**
  - An answer added before Verify's line, then another kind after it: the later one counts, since
    the earlier never counted. This follows `_ended`'s "first that counts", and a test covers it.
  - The sample sits at round 3, where no `Accepted` sample is.
  - The new tests live in their own directories, so no existing test file changed beyond the one
    count.
- The `MoveTo` that every existing case builds has `because=None`, so `_account_for` writes exactly
  what it wrote before. The unchanged D-124 and Decide-needed-nothing tests confirm this.

## Concerns

- None that block the piece.
- I wrote one `make check` output file at `/tmp/w461-check.txt`, directly in `/tmp`, not in a new
  `/tmp` directory as the handoff says. I deleted it right after reading it. It held no secret.
- A cancel added in the gap between `NotAccepted` and the step that ends the work counts, and the
  work is then cancelled, not ended as not accepted. That's today's `_ended` rule, unchanged as
  choice 6 says, and pinned. If HQ wants a `NotAccepted` to end the client's say, as the move to
  Release does, `_cancel_counts` would need it in a later piece.

## Rules followed

- **5. The flow runs one way:** not-accepted work never moves to Release and starts no further
  round. It moves forward to the last stage only (`test_rule_5.py`).
- **6. Every stage is accounted for:** Release and Watch and report each get a "nothing was needed"
  line naming the round. A retry adds each line once (`test_rule_6.py`).
- **21. Work never waits silently:** waiting work is still past Verify's limit, finished work isn't,
  and running a step again adds nothing (`test_rule_21.py`, `test_rule_6.py`'s retry).
- **30. Everything from outside SDS is checked before it's used:** the entry refuses a reason that
  isn't non-blank text, and refuses any stage but Release and any actor but a person at the client.
  The write path that takes it from outside is f2's.
- **9. A change that breaks the app never successfully rolled out:** doesn't apply. Nothing is put
  live or rolled back here.
- **10. Two acceptances for work the client asked for:** the client's answer is read once Verify has
  its line. Not accepting ends asked-for work. Work something happened to start keeps SDS's check
  as its acceptance (`test_rule_10.py`).
- **16. SDS checks a step done by hand:** doesn't apply. Verify's checks are unchanged.
- **27. Release puts live the exact candidate Verify checked:** unchanged. Not-accepted work never
  reaches Release.
- **34. Make can't change what Verify checks:** doesn't apply. Make and Verify are untouched.
- **36. A rolled-back change is held:** doesn't apply. Nothing is rolled back.
- **11. The record names who acted:** `NotAccepted` is by a person at the client only, and the
  conveyor's lines and move are by the instance (`test_rule_11.py`, and the count of kinds).
- **28. SDS only ever adds to the record:** a second answer is a new entry, nothing is edited, and
  a later answer has no effect instead of changing the first.
- **18. No instance holds the full hosting credential:** doesn't apply.
- **23. A secret never appears in the record:** the record's screen refuses a reason with a
  secret's shape (`tests/record/not_accepted/test_rule_23.py`). The reason appears in no line, other
  entry, or step (`tests/orchestrator/not_accepted/test_rule_23.py`).
- **35. The Warden's stop outranks everything:** unchanged. The stop is read before `_go_on`, so it
  holds this end as it holds every move.

## Build qualities

1. **One home:** one helper reads the client's answer, and one helper checks a client's reason.
2. **Couldn't check:** no check is added. Unreadable door and approval facts still raise by name
   before the answer is read.
3. **One part does one job:** the entry, the reader, the move, and the lines are each a small
   change in their own part.
4. **Stated contract:** `MoveTo.because` is documented, and tests check both its use and its absence.
5. **Tests prove behavior and run:** 73 new tests run in `make check`, and three mutations each
   make some of them fail.
6. **Nothing dead:** `_accepted` is gone. Its rule lives in `_clients_answer`.
7. **Documents say what the code does:** `next_move.py`'s, `Place`'s, `MoveTo`'s, and
   `_account_for`'s docstrings were updated.
8. **Checked by a machine:** the `words`, `secrets`, and `types` checks ran, and the record's
   secret screen is tested for the new reason.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** nothing is caught. Two answers in a round
  are a stated rule, not a swallowed error.
- **Code Brain 5 (never log secrets):** the client's reason stays in its entry. No line, step
  reason, alert, or log holds it, and the tests and the third mutation prove it.
- **Code Brain 3 (structured JSON logs):** doesn't apply. No logging is added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and Pyright
  pass. `make check` passes locally and in CI, and every new test runs there.
