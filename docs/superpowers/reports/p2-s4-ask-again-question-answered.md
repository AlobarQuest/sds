# Question: p2-s4-ask-again (W-441)

Branch `hq/p2-s4-ask-again`, at `fdbd78c`. I've made no change to `src/` or `tests/`.

## Why I stopped

This matches the handoff's stop point "an existing test assertion must change." Several existing
tests pin today's behavior: a kept module couldn't-check reply raises, and no second call is
made. Choice 3 makes that reply lead to the next try's call, so these tests fail as written. I
own only new test files, so I can't change them without your answer.

These tests break under any form of choice 3 (read at `fdbd78c`):

| File | Test | What it asserts today |
|---|---|---|
| `tests/orchestrator/verify/test_rule_21.py` | `test_rule_21_a_kept_couldnt_check_reply_raises_each_time_with_no_second_call` | The files read's module couldn't check raises twice, with one call. |
| `tests/orchestrator/verify/test_rule_21.py` | `test_rule_21_work_held_at_verify_by_couldnt_check_is_raised_past_its_limit` | `raised()` straight after the first module couldn't-check reply. |
| `tests/orchestrator/verify/test_rule_21.py` | `test_rule_21_a_kept_couldnt_check_locked_read_raises_each_time_with_no_second_call` | The same for the locked-versions read (`at_commit` couldn't check). |
| `tests/orchestrator/verify/test_the_stage.py` | `test_a_files_read_that_couldnt_check_raises_by_name_and_adds_no_line[the module couldn't check]` | A raise on the first module couldn't-check reply. The other cases are unreadable replies, which still raise. |
| `tests/orchestrator/verify/test_a_dependency_update.py:142` | `test_a_side_that_couldnt_be_read_stays_at_verify_by_name` (both cases) | A raise on the first reply with one side couldn't check. |
| `tests/orchestrator/verify/test_rule_23.py:131` | `test_rule_23_no_error_repeats_a_dependencys_name_or_version` | A raise on the first reply with `at_base` couldn't check. |
| `tests/release/test_the_write_reply.py:42` | `test_a_write_that_couldnt_check_isnt_retried_yet` | `NotBuiltError` with `NOT_RETRIED`. The file imports `NOT_RETRIED`, so removing the constant breaks the whole file; keeping it unused is dead code (build quality 6). |
| `tests/release/test_rule_23.py:14` | Both `RAISES`-driven tests, case `couldn't check` | `NotBuiltError` on the first couldn't-check reply. |

The Verify harness's station (`tests/orchestrator/verify/conftest.py`, `Verifying.station`)
raises `AssertionError` for any call name but the two it knows, so a second try's name fails
there too. My new tests can bring their own station, so that's not a blocker in itself.

## What I need from you

1. **May I change the existing tests in the preceding table?** My default: yes. Each test keeps
   its intent and moves to the new behavior. The station replies couldn't check to every try,
   the stage is stepped through `TRIES` tries, and the raise is asserted after the last one.
   `test_a_write_that_couldnt_check_isnt_retried_yet` becomes the last try's `CouldntCheckError`,
   and the `NOT_RETRIED` import goes. That also means touching
   `tests/orchestrator/verify/conftest.py` and possibly `tests/release/conftest.py` so their
   stations answer each try's name. Neither file is on my list.

2. **When does Verify ask again: before the other checks, or only where it would otherwise
   raise couldn't check?** Today a module couldn't-check read beside a failed check gives a
   failed line, and the round fails (D-110). These tests pin that:
   - `test_the_stage.py`: `test_failed_outranks_couldnt_check[the files read]`
   - `test_a_dependency_update.py`: `test_a_failed_base_with_another_check_couldnt_check_still_fails`,
     `MOVED["the commit couldn't be read"]`, and `NOT_MOVED["the base couldn't be read and the commit fails"]`

   My default: ask again only where the stage would otherwise raise `CouldntCheckError`. All
   checks run on the latest replies. A failed check still fails the round and ends D-124's work
   at once. When the combined answer is couldn't check, the stage asks the next try of the read
   whose latest reply is the module's own couldn't check: the files read first, then the
   locked-versions read. The four tests stay as they are, and the locked-versions read still
   follows the files read's reply "whatever that reply says." The other way, asking again first,
   changes these four tests too.

3. **The locked-versions read with one side couldn't check.** My default: the module's
   couldn't check on either side is the module's own couldn't check, and that read is asked
   again (subject to question 2).

4. **Release's error after the last try.** Choice 4 says the stage raises "its
   `CouldntCheckError` as today." Today Release raises `NotBuiltError(NOT_RETRIED)` for
   `Put.COULDNT_CHECK`, and its `CouldntCheckError` covers only unreadable replies. My default:
   Release's `CouldntCheckError`, with the case "the GitHub module couldn't check the write in
   any of its 3 tries" (formed from `TRIES`). Its docstring gains that case. `NOT_RETRIED` and its
   `NOT_BUILT` entry go.

5. **Where the new rule tests go.** `test_rule_21.py`, `test_rule_25.py`, and `test_rule_27.py`
   already exist in `tests/orchestrator/verify/` and `tests/release/`. My default: new files in a
   sub-directory, `asking_again/`, of each, such as
   `tests/release/asking_again/test_rule_21.py`. CLAUDE.md's naming allows sub-directories.

## Not a blocker: how the stage tells the module's answer from an unreadable reply

I can tell them apart at the source without changing any reply format:

- **Files read:** `files_changed_call.read_reply` gives `Read.COULDNT_CHECK` with reason
  `COULDNT_READ` only when the reply has the right shape and keys, names the asked base and
  commit, and its answer is couldn't check (`_paths_in`, lines 85-90). Every unreadable reply,
  and one about another base or commit, gets a different fixed reason.
- **Locked-versions read:** `locked_version_call.read_reply` gives a side reason `COULDNT_READ`
  only after the shape, keys, name, base, and commit are checked (`_read`, line 110). An
  unreadable reply gets both sides with another fixed reason.
- **Write:** `put_call.read_reply` returns `Put.COULDNT_CHECK` only for a well-formed reply
  about the asked candidate and base. An unreadable reply raises `CouldntCheck`.

A reply not by the module is never asked again. The shared helper checks `by_the_module` before
it asks the stage whether to ask again.

## The design I'll build once answered

`this_round.py` gains `TRIES = 3`, `try_name(name, number)` (the first try keeps `name`; later
tries are `f"{name}, try {number}"`), and `tries(given, name)`. That gives the latest try's
reply in this round and the next try's name, or `None` once `TRIES` tries have replies. It's
worked out from the record, so a repeat before a reply gives the same call. `this_round.reply`
goes, since nothing else uses it. Verify's two reads and Release's write use the helper, with the
same ask, `module`, and `may_act_on` on every try.
