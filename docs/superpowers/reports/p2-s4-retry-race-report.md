Outcome: done

# Report: the Warden's retry of stuck work, the stop race and a route test

Handoff: `p2-s4-retry-race` (sds #119 follow-ups 3 and 4; D-127, D-128). Branch `hq/p2-s4-retry-race`, base `5f629a5`.
Worker W-482.

## What I built

1. **A retry after a stop has no effect on where the work stands** (choice 1). In `src/sds/orchestrator/place.py`, `_stuck`
   reads only the `Retried` entries that come before the first `Stopped` in the record, the same way `_ended` counts a close
   only before any stop. A `Retried` after a stop stays in the record and changes nothing. I added one sentence to the `stuck`
   paragraph of `Place`'s docstring, and updated `_stuck`'s one-line docstring to match.
2. **The retry's answer after the add reads the stop** (choice 2). `_Retry.unstored` in `src/sds/orchestrator/retry_the_work.py`
   returns a reason when `place.stopped` is set. `one_act._after_adding` then answers with `may`'s refusal,
   `CantRetry.STOPPED`. The module docstring's race paragraph says the stop can come in between the read and the add too, and
   that a retry after a close or a stop is kept with no effect and refused by name.
3. **The route test** (choice 3). `("POST", INSTANCE, "/retries")` sits beside `/closes` in the refused cases of
   `test_rule_25_the_guard_refuses_anything_else_before_sending`.

### Small choices I made

- I extended the function docstring of `retry_the_work` from "lost the race to a close" to "lost the race to a close or a stop".
  Without that, it no longer says what the code does (build quality 7). The handoff's "change no other text there" names the
  module docstring, so I read the function docstring as in scope. Revert that line if HQ reads it otherwise.
- I added a third test, beyond the two the handoff lists, for mutation (a). After choice 1, a single stop between the read and
  the add leaves the stuck entry standing. `unstored`'s existing stuck-entry check then already gives a reason, so mutation (a)
  survived the handoff's first test. The added test covers a compound race: another Warden's retry and then a stop land
  between the read and the add. The path's add conflicts, the stuck entry no longer stands, and only the `place.stopped` line
  refuses the retry.

## Tests and checks

New tests, each written before the code:

| Test | On `5f629a5`'s source |
|---|---|
| `tests/orchestrator/retry/test_retry_the_work.py::test_a_retry_that_loses_the_race_to_a_stop_is_refused_and_kept_with_no_effect` | Failed (answered stored) |
| `tests/orchestrator/retry/test_retry_the_work.py::test_a_retry_that_loses_the_race_to_another_retry_and_a_stop_is_refused_as_stopped` | Failed (answered stored) |
| `tests/orchestrator/stuck/test_the_retry.py::test_a_retry_after_a_stop_leaves_the_work_stuck` | Failed |
| `tests/orchestrator/stuck/test_the_retry.py::test_a_retry_before_a_stop_still_answers_the_stuck_entry` | Passed at once: it pins behavior that stays the same |
| `tests/change_manager/test_rule_25.py::test_rule_25_the_guard_refuses_anything_else_before_sending[POST-instance.example.test-/retries]` | Passed at once, as the handoff expects |

To check these against the base, I put `git show 5f629a5:` copies of `place.py` and `retry_the_work.py` in place and ran the
tests: 3 failed and 169 passed. Then I restored my versions. No existing assertion changed.

The first test also asserts the record is the earlier entries plus the stop and the kept `Retried`, in that order, with
nothing edited or removed. It asserts the work is still stuck on the same stuck entry.

Mutations, each reverted afterward (`git diff --stat` confirmed each file was back):

- **(a)** `_Retry.unstored` ignores `place.stopped`: caught by
  `test_a_retry_that_loses_the_race_to_another_retry_and_a_stop_is_refused_as_stopped`.
- **(b)** `_stuck` skips a stuck entry for a `Retried` after a `Stopped` (the cutoff removed): caught by
  `test_a_retry_that_loses_the_race_to_a_stop_is_refused_and_kept_with_no_effect` and
  `test_a_retry_after_a_stop_leaves_the_work_stuck`.
- **(c)** Change Manager's guard permits `POST /retries` (`permit_for` in `src/sds/change_manager/caller.py`): caught by
  `test_rule_25_the_guard_refuses_anything_else_before_sending[POST-instance.example.test-/retries]`.

`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_482 make check` on `e34e556` (`origin/main` merged; it was a no-op):
lint, format, and types passed (701 Python files); `tests: passed (9214 tests collected, 9214 passed ...)` (base 9,209, plus
these five); `recorded failures: 0 failed`; areas, words, secrets, secret files, and pins passed; `all checks: passed`. No
timing failure happened, so nothing was rerun. After I committed this report, `make check` passed again locally, with the
same 9,214 tests. In PR #120's CI, run 47804297784 passed: `tests: passed (9214 tests collected ...)` and `all checks: passed`.

`code-standards risk --repo .`: `normal`, so I didn't run `vendor-review`.

`/code-review` (medium, `main...HEAD`) returned three nits, and I changed no code for them:

1. A retry that's stored can be answered as refused `STOPPED` when a stop lands after its add and before the re-read. See
   the first concern.
2. `_stuck` reads the first `Stopped` across the whole record, not at the stage and round. That matches `_ended` and
   `Place.stopped`, which read a stop as ending the whole work.
3. `_stuck` and `where_it_stands` each scan for the stop. `_ended` scans for it separately already, so this follows the
   existing pattern.

## Files changed

- `src/sds/orchestrator/place.py`: `_stuck`, its docstring, and the `stuck` docstring sentence.
- `src/sds/orchestrator/retry_the_work.py`: `_Retry.unstored`, the module docstring's race paragraph, and the function
  docstring's race clause.
- `tests/change_manager/test_rule_25.py`: one case.
- `tests/orchestrator/retry/test_retry_the_work.py`: two tests.
- `tests/orchestrator/stuck/test_the_retry.py`: two tests and a `stopped` helper.
- `docs/superpowers/reports/p2-s4-retry-race-report.md`: this report.

## Self-review

The change is limited to the files the handoff names. `one_act.py`, `retrying.py`, `closing.py`, and the rest are untouched.
`_stuck`'s cutoff uses `entries[:stop]`, where `stop` is `None` when no `Stopped` exists, so a record with no stop reads all
of its retries, as before. The words check passed on the new text. No log line was added.

## Concerns

1. **The retry and the close answer one narrow window differently.** Consider a retry whose add succeeds, followed by a
   `Stopped` that lands before `_after_adding` re-reads. By choice 1 the retry took effect, because it's before the stop. By
   choice 2, its answer is refused as `CantRetry.STOPPED`. A close in the same window answers stored, because `Place.closed`
   still equals it. Choice 2 was built as written. An alternative is to refuse as stopped only when the stop precedes the
   retry. `unstored` sees only `Place`, so that would need the entries or a field that says whether a retry counts. If HQ
   wants parity with the close, that's a follow-up. The same reading applies to the compound-race test: there, another
   Warden's retry took effect before the stop, yet the path answers `STOPPED`, as choice 2 directs.
2. **A file under `/tmp` itself.** For a few seconds during the mutations, I wrote one backup file straight under `/tmp`
   (`/tmp/rtw.bak`), which the handoff forbids. I made it and deleted it. Every other throwaway file is under
   `/tmp/w482.O0ZX/`.
3. **The handoff changed on disk while I worked.** Only its "Written by" time changed, from ~10:40 to ~10:30 UTC. Every
   instruction stayed the same.

## Rules followed

- **Rule 1** (no change without a decision): the retry adds no approval. This change only narrows when a retry has effect.
  The handoff is the decision for the code change.
- **Rule 2** (SDS acts alone only where covered): doesn't apply. The retry is the Warden's act, and nothing here acts alone.
- **Rule 5** (the flow runs one way): a retry after a stop moves nothing, and nothing returns to Decide.
- **Rule 6** (every stage is accounted for): no stage line is added or skipped. The stuck entry keeps standing after a
  refused retry, so the work stays accounted for as stuck.
- **Rule 7** (only the client approves): the retry adds only a `Retried`, never an approval or directive. That's unchanged,
  and `tests/orchestrator/retry/test_rule_7.py` still passes.
- **Rule 8** (house rules): doesn't apply. No house rule is touched.
- **Rule 9** (a breaking change can be rolled back): doesn't apply. Nothing is released.
- **Rule 10** (two acceptances): doesn't apply. Acceptance isn't touched.
- **Rule 11** (the record names who acted): the kept `Retried` still names the Warden the token checker names.
  `tests/orchestrator/retry/test_rule_11.py` passes.
- **Rule 12** (an instance holds only its client's secrets): doesn't apply. No secret is read or stored.
- **Rule 14** (instances differ only in settings and secrets): no instance-specific code was added.
- **Rule 15** (one repeatable process creates an instance): doesn't apply.
- **Rule 18** (no instance holds the full hosting credential): doesn't apply.
- **Rule 19** (a member's app can't reach its instance): doesn't apply.
- **Rule 21** (work never waits silently, and a retry is safe): a retry sent again or after a stop adds nothing harmful.
  After a stop it's kept with no effect, and it's refused by name, never answered stored. I left rule 21's time limit after
  a retry alone (D-135), as the handoff directs.
- **Rule 23** (a secret never appears in a log, a command line, or the record): the new reason, "the record reads the work
  as stopped", repeats neither the token nor the work's name. No log line was added.
- **Rule 24** (an exposed secret is dealt with at once): doesn't apply.
- **Rule 25** (from "Read first"): the guard test now covers `POST /retries` as refused before sending, beside `/closes`.
  Mutation (c) proves the test catches it.
- **Rule 26** (each part has only the access its job needs): Change Manager's guard is unchanged, and its refusal of
  `/retries` is now tested.
- **Rule 27** (Release puts live the exact candidate): doesn't apply. Release's stage isn't touched.
- **Rule 28** (SDS only adds to the record): a retry after a stop stays in the record. `_stuck` reads past it and doesn't
  remove it. The race test asserts the record is the earlier entries plus the stop and the retry, with nothing edited or
  removed.
- **Rule 30** (outside input is checked before use): unchanged. The retry's fields and token are checked before the record
  is read.
- **Rule 31** (an approval is proven): doesn't apply. No approval is added.
- **Rule 33** (everything is pinned): no dependency or pin changed. The pins check passed.
- **Rule 35** (the Warden's stop outranks everything): this is the change's purpose. A stop that lands between the retry's
  read and its add now outranks the retry, both in where the work stands and in the answer.
- **Rule 36** (a rolled-back change is held): doesn't apply.

## Build qualities

1. **Every fact has one home:** the refusal's text stays `CantRetry.STOPPED`'s, reached through `may`. The "before any
   stop" reading mirrors `_ended`. I added no new list or setting.
2. **"Couldn't check" isn't "fine":** the three answers are unchanged. A lost race is refused by name, never stored.
3. **One part does one job:** `_stuck` still only reads the stuck entry, and `unstored` only reads the re-read place.
4. **Parts talk through a stated contract:** `Act.unstored`'s contract is unchanged, and `_after_adding` calls `may` as
   before.
5. **Tests prove behavior, and they run:** five new tests. Three failed on the base, and three mutations are each caught
   by a named test.
6. **Nothing dead stays:** nothing was left unused.
7. **A document says what the code does:** the `Place.stuck` paragraph, `_stuck`'s docstring, the module's race paragraph,
   and the function docstring all now name the stop.
8. **A standard that matters is checked by a machine:** `make check` ran every check and passed.

## Standards followed

- **Code Brain 4 (BLOCK), never silently swallow an exception:** I added no `except`. The existing `ConflictError` handling
  in `one_act.take` already carries its justification and isn't touched.
- **Code Brain 5 (BLOCK), never log secrets:** I added no log line. The new reason text holds neither the token nor the
  work's name (rule 23).
- **Code Brain 3 (BLOCK), structured JSON logs:** doesn't apply. I added no log line.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and the type check passed in
  `make check`. The tests were written first and seen failing, and CI runs the same `make check`.
