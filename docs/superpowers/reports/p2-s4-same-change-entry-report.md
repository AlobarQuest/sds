Outcome: done

# Report: a rebuilt round's acceptance entry, and the place's round helpers

Handoff: `p2-s4-same-change-entry`. Worker: W-489. Branch: `hq/same-change-entry`. PR: AlobarQuest/sds#127 (not merged).

## What I built

All five of HQ's choices are built as written, with the names HQ gave.

1. **`AcceptedAsTheSameChange`** in `src/sds/orchestrator/entries.py`, after `AcceptedByCheck` and shaped like it.
   - `by_whom = frozenset({ActorKind.INSTANCE})`, and its stage must be Release through `_check_release`.
   - Its docstring calls it a machine's acceptance of a rebuilt round (rule 31, D-136): a kind of its own, never an
     `Accepted`, so it's never read as the client's.
   - It has one field, `matched_round: int`. The entry refuses it with `ValueError` unless its type is `int` (so a
     `bool` is refused), and `1 <= matched_round < round`.
   - Its key has no name, so a round holds one.
2. **Its registrations.**
   - `src/sds/record/bodies.py` gains `_accepted_as_the_same_change_body` and `_accepted_as_the_same_change`, which read
     the field with `fields.number`, as `Replied`'s `cost` is read. Its `KINDS` line follows `AcceptedByCheck`'s.
   - `src/sds/record/samples.py` `every_kind` gains one sample after `AcceptedByCheck`'s: round 3, `matched_round=2`,
     `at=WEST`.
   - Rule 11's kind count in `tests/orchestrator/test_rule_11.py` goes from 18 to 19, and nothing else in that file
     changes.
3. **Two pure helpers in `src/sds/orchestrator/place.py`.**
   - `round_candidate(entries, round)` gives that round's `Made` candidate, or None. It reads only `Made` entries and
     doesn't judge Make's line. `this_round.candidate` calls it in place of its own `next(...)`, so the lookup has one
     home (build quality 1). Make's line is judged exactly as before, and no `this_round` test changed.
   - `accepted_round(entries, before)` gives the latest round below `before` whose `clients_answer` is an `Accepted`, or
     None. Since it goes through `clients_answer`, an `Accepted` before Verify's line doesn't count, and a
     `NotAccepted` first wins. Since only an `Accepted` counts, a round accepted by `AcceptedAsTheSameChange` or
     `AcceptedByCheck` is never returned.
   - `Place` gains no field.
4. **No behavior change.** I didn't touch `accepting.py`, `next_move.py`, `conveyor.py`, `release/`, `verify/`,
   `change_manager/`, or the tests that pin today's refusal. Adding the kind broke no existing test other than rule 11's
   count.

`accepted_round` and the entry have no caller in this piece. The join, the next piece, calls `accepted_round` and writes
the entry, as sds #125's answering side waited for its caller. Neither is dead code under build quality 6.
`round_candidate` already has a caller, `this_round.candidate`.

## Tests and checks

The tests came before the code. Their first run failed on import, because neither the kind nor the helpers existed yet.

- `tests/orchestrator/same_change/test_the_entry.py` holds 21 tests. I put them in a new directory, not next to an
  existing entry test file, because each existing one is about its own kind (`not_accepted/test_the_entry.py`,
  `stuck/test_the_entry.py`). The tests cover the following cases:
  - A valid `matched_round`, in rounds 3 and 2.
  - `matched_round` refused at 0, -1, equal to the round, and above it.
  - `matched_round` refused as `True`, `"1"`, `1.0`, and `None`. These run in round 3, so `True` (which equals 1) is
    refused for its type alone.
  - Refused at every stage but Release, and by every actor kind but the instance.
  - The key has no name.
  - It's a kind of its own: no `isinstance` or `issubclass` either way with `Accepted` or `AcceptedByCheck`.
- `tests/orchestrator/same_change/test_round_helpers.py` holds 11 tests.
  - For `round_candidate`: a round's `Made` gives its candidate, another round's isn't given, and a round with none gives
    None.
  - For `accepted_round`: none accepted, one accepted, the latest of two, at or above `before`, `NotAccepted` first, only
    a machine's acceptance (with the client's earlier round given instead, and with none), and an `Accepted` before
    Verify's line.
- The record: the existing `tests/record/test_rows.py` cases cover the new sample through `every_kind`, and they pass on
  SQLite and PostgreSQL. I added no copy of them.

The local `make check` used test database `sds_test_hq_w_489`.

- Before: 9,334 tests at `1d6e6f1`, and 9,396 at `2905051`, the `origin/main` I merged (main's own CI run 48421586636
  reports 9,396 collected).
- After my change, before the merge: `make check` ended `all checks: passed` with 9,368 tests collected and passed.
- After merging `origin/main` (`2905051`), `make check` ended `all checks: passed` with the following answers:
  - tests: 9,430 collected, 9,430 passed. That's 32 new tests plus 2 `every_kind` record cases.
  - lint, format, and types: passed (714 Python files).
  - recorded failures: 0 failed.
  - areas: passed (715 files of code).
  - words: passed (723 files).
  - secrets: passed (867 files, 1,657 versions of files, 158 commits).
  - secret files: passed.
  - pins: passed.
- CI (run 48423947420, on merge commit `de3873f`, the last code commit; later commits add only this report): `make check` ended `all checks: passed`. Tests: 9,430 collected, 9,430
  passed. The tests check took about 9 minutes 52 seconds (from types passing at 22:48:21Z to tests passing at
  22:58:13Z), and the whole `make check` step took 10 minutes 18 seconds. `recorded failures` reported 0 failed.

Each of the following three mutations, made one at a time and then reverted, fails named tests:

1. `accepted_round` also counts a round holding `AcceptedAsTheSameChange` or `AcceptedByCheck`. It fails
   `test_a_machines_acceptance_is_never_given_and_the_clients_earlier_round_is` and
   `test_a_round_with_only_a_machines_acceptance_gives_none`.
2. `accepted_round` starts at `before` instead of `before - 1` (`<=` for `<`). It fails
   `test_a_round_at_or_above_before_is_not_given` and
   `test_an_accepted_before_verify_s_line_in_its_round_does_not_count`.
3. `matched_round` may equal the round (`<=` for `<`). It fails `test_a_round_that_is_not_an_earlier_one_is_refused[3]`.

`code-standards risk` gave `normal`, so no vendor review ran.

## Files changed

- `src/sds/orchestrator/entries.py`: the new kind.
- `src/sds/orchestrator/place.py`: `round_candidate`, `accepted_round`, and the imports of `Made` and `Candidate`.
- `src/sds/orchestrator/this_round.py`: `candidate` reads its `Made` through `round_candidate`.
- `src/sds/record/bodies.py`: the writer, the reader, and the `KINDS` line.
- `src/sds/record/samples.py`: one sample and its import.
- `tests/orchestrator/test_rule_11.py`: the count line.
- `tests/orchestrator/same_change/test_the_entry.py` and `tests/orchestrator/same_change/test_round_helpers.py`: new.
- `docs/superpowers/reports/p2-s4-same-change-entry-report.md`: this report.

## Self-review

`/code-review` (medium) on the diff gave four findings:

- **The entry isn't read by Release's gate or by `where_it_stands`.** This is intended: the join reads it, and this piece
  changes no behavior.
- **`round_candidate` takes the first `Made` of a round.** The record holds one `Made` a round, since a second one has the
  first one's key and conflicts (the `this_round` module docstring says so), and the lookup is the one `candidate` had.
  I added that fact to `round_candidate`'s docstring.
- **An entry can't check that `matched_round` was client-accepted, because it can't see the record.** The join's writer
  must take `matched_round` from `accepted_round`. That's the join's to test, and I've listed it for the join in the
  following section.
- **Rule 11's kind count is a number, not `set(Entry.__subclasses__()) == set(KINDS)`.** The handoff allowed only the
  count line to change, so I left it. I've listed it for HQ in the following section.

## Small choices I made

- I kept HQ's names. `AcceptedAsTheSameChange`, `round_candidate`, and `accepted_round` pass the words check, and I found
  no better fit in the glossary.
- All tests live in a new directory, `tests/orchestrator/same_change/`, with no `conftest.py`. The entry tests use the
  shared `flow` fixture from `tests/orchestrator/conftest.py`, and the helper tests build entries directly.
- `accepted_round` walks the rounds from `before - 1` down to 1 and calls `clients_answer` for each. That keeps "what
  counts as the client's answer" in its one home instead of a second loop over the entries.
- The refusal message is "the round it matched is an earlier round, by its number". It covers both the type and the
  range.
- The sample is in round 3, matching round 2, at `WEST`, so it differs from the `AcceptedByCheck` sample in round and
  time.

## Concerns

- **Rule 11's count test.** It checks a number, so it doesn't prove each `Entry` subclass is in `KINDS` and in
  `every_kind`. Comparing the sets would. That's a test change outside this handoff, and HQ may want it in a later piece.
- **For the join.** Its writer must take `matched_round` from `accepted_round` and never from elsewhere, and a test at
  that call site needs to pin this. The entry alone can't prove the round it names was the client's acceptance.
- **The first local `make check`** ended with lint, format, and tests failing, all from my unformatted lines. Lint and
  format flagged my new code. The tests failure came from a test in `tests/checks` that runs the checks on a copy of the
  tree: its nested run printed `format: failed ... src/sds/record/bodies.py:320 unformatted`, the same line. After
  `ruff format`, the next two full runs, before and after the merge, passed every check with no test changed. No
  existing test's assertion changed.
- `this_round.py`'s module docstring already says the record holds one `Made` a round. I didn't edit the docstring.

## Rules followed

- **Rule 1** (no change without a decision): doesn't apply. This piece adds an entry kind and helpers, and approves
  nothing.
- **Rule 2** (SDS acts alone only where something covers the act): doesn't apply. Nothing acts yet. The covering decision
  for the later act is D-136 A.
- **Rule 5** (the flow runs one way): the entry is at Release, as acceptance gates Release, and nothing reads it to go
  back.
- **Rule 6** (every stage is accounted for): unchanged. No stage line changes.
- **Rule 7** (only the client approves the client's work): the entry is never an `Accepted`. `accepted_round` returns
  only the client's `Accepted`, so a chain of rebuilds always traces back to a client's acceptance.
- **Rule 8** (house rules): doesn't apply.
- **Rule 9** (a change that breaks the app never successfully rolled out): doesn't apply. No Verify or Release behavior
  changes.
- **Rule 10** (two acceptances for work the client asked for): the entry is the machine acceptance D-136 A names for a
  rebuilt round of the same change, and it holds the round of the client's acceptance it matched. Today's refusal of a
  rebuilt round stays until the join.
- **Rule 11** (the record names who acted): only the instance may write the entry. The rule 11 kind count covers the new
  kind, and a test refuses every other actor kind.
- **Rule 16** (SDS checks a step done by hand): doesn't apply.
- **Rule 18** (no instance holds the full hosting credential): doesn't apply.
- **Rule 21** (work never waits silently): doesn't apply. No time limit or retry changes, and the helpers are pure.
- **Rule 23** (a secret goes from the store to the thing that uses it): the entry holds only a round number. The secrets
  check passed.
- **Rule 24** (an exposed secret is dealt with at once): doesn't apply.
- **Rule 27** (Release puts live the exact candidate Verify checked): `round_candidate` reads one round's `Made` only.
  `this_round.candidate`'s judgment of Make's line is unchanged.
- **Rule 28** (SDS only adds to the record): the entry is a new kind. It corrects or changes no row, and a round holds
  one.
- **Rule 30** (everything from outside is checked before it's used): the entry checks `matched_round`'s type and range,
  including on the record's read path, since the reader builds the entry.
- **Rule 31** (an approval is proven and says what kind it is): the entry is a machine's, by the instance, a kind of its
  own, and never recorded as a person's.
- **Rule 34** (Make can't change what Verify checks): doesn't apply.
- **Rule 35** (the Warden's stop outranks everything): doesn't apply. Nothing acts.
- **Rule 36** (a rolled-back change is held): doesn't apply.

## Build qualities

1. **Every fact has one home.** The `Made` lookup lives in `round_candidate`, and `this_round.candidate` calls it. What
   counts as the client's answer stays in `clients_answer`, which `accepted_round` reuses.
2. **"Couldn't check" is never reported as "fine".** Doesn't apply: no check is added. The helpers return None for no
   answer, which is distinct from an answer.
3. **One part does one job.** Each helper is a few lines and does one lookup.
4. **Parts talk through a stated contract.** The entry's field contract is enforced in `__post_init__`, and the record
   rebuilds through it.
5. **Tests prove behavior, and they run.** There are 32 new tests and three mutations that each fail named tests.
6. **Nothing dead stays.** `round_candidate` has a caller. `accepted_round` and the entry wait for the join, the next
   piece, which HQ named as their caller and writer.
7. **A document says what the code does.** The docstrings match the code. `round_candidate`'s says the record holds one
   `Made` a round.
8. **A standard that matters is checked by a machine.** `make check` ran every check.

## Standards followed

- **Code Brain 4 (BLOCK, never silently swallow an exception):** this piece swallows nothing. The entry raises
  `ValueError` for a bad `matched_round`.
- **Code Brain 5 (BLOCK, never log secrets):** doesn't apply. No logging is added.
- **Code Brain 3 (BLOCK, structured JSON logs):** doesn't apply. No logging is added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format and the types check passed. The
  CI gate is the repository's own `make check`. Tests were written before the code, and mutations show they bite.
