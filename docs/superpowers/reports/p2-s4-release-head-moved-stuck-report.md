Outcome: done

# Report: a default branch that moved past the merge before the deploy makes the work stuck

Handoff: `p2-s4-release-head-moved-stuck` (step 4, Release; D-147 A). Worker W-512.

## What I built

- `src/sds/release/deploy.py`: when the head read's reply names a commit other than the candidate's,
  `after_the_merge` now returns `Returned(Outcome.STUCK, HEAD_MOVED_LINE, stuck_on=<the head read's
  call name in this round>)`. It doesn't ask for the deploy, gives no failed line and no
  `WhyReleaseFailed` fact, and doesn't send the work round again. The stuck entry names the head
  read's `Replied`, which holds the moved head, so the moved head is in the record while the line
  holds none of it. The constant `HEAD_MOVED` is renamed `HEAD_MOVED_LINE` (choice 1) and now reads
  "the default branch's head isn't the candidate's commit, so the work is stuck at Release and no
  deploy was asked". Step 1 of the module docstring now describes this behavior, and "what Release
  does then is open (D-147)" is gone (choice 5).
- `src/sds/release/calls.py`: deleted `NotBuiltError` (choice 6). After this change nothing in
  `src/` raised it. Its only import was in `deploy.py`, which is removed. The three tests that
  imported it are the pre-authorized ones and are rewritten.
- `src/sds/release/stage.py`: not changed. Its "For an app that deploys" sentence doesn't mention
  what's not built, so choice 5 needs no edit there.
- Retry (choice 4): `orchestrator/retrying.py` decides from `place.stuck` and never from which reply
  `stuck_on` names, so the existing `after_retries` suffix covers the Warden's retry. On a retry,
  Release asks for the write again, gets already there, and reads the head again under the suffixed
  name. The tests below show this. Nothing outside Release needed to change.

## Tests (written before the code; they failed first: 8 failed, 64 passed in the directory)

All are in `tests/release/after_the_merge/deploys/`.

- `test_the_stage.py`
  - The pre-authorized test, rewritten as `test_another_head_gives_the_work_out_as_stuck_on_the_head_reads_reply`. It checks for `STUCK`, `HEAD_MOVED_LINE`, `stuck_on == HEAD`, no call, no names and no facts.
  - New: `test_the_moved_heads_line_says_stuck_and_no_deploy_asked_not_failed`.
- `test_on_the_conveyor.py`
  - The pre-authorized test, rewritten as `test_another_head_gives_the_work_out_as_stuck_on_the_head_reads_reply`. The step is `STUCK`. The `Stuck` entry names `HEAD`, and that reply holds `TIP`. There is no Release line, and neither the landlord's station nor the app's station is called.
  - New: `test_work_stuck_on_a_moved_head_stays_at_release_with_nothing_live`. The work stays stuck, with no new `Moved`, the last visit at Release, and no Release line.
- `test_rule_27.py`: the pre-authorized test `test_rule_27_a_head_at_the_writes_later_commit_isnt_the_candidates` now checks for `STUCK` on `HEAD` with no call.
- `test_rule_23.py`
  - New case `stuck on a moved head` in the address test.
  - New test `test_rule_23_the_moved_head_stays_in_the_head_reads_reply`: neither `TIP` nor `COMMIT` appears in anything given back.
- `test_rule_21.py`, three new tests on the conveyor that use the Warden's retry:
  - The write is asked again under `retried(PUT, 1)`, then the head under `retried(HEAD, 1)`, and no deploy is asked.
  - After the retry, a head at the candidate's commit gives `retried(DEPLOY, 1)`, and the landlord's station gets it.
  - A head that's still moved gives stuck again: the `Stuck` entries are `[HEAD, retried(HEAD, 1)]`, and no deploy is asked.
- The existing couldn't-check tests for the head read (three tries, then `CouldntCheckError`) are unchanged and pass.

The new tests add 7. That is net, after the 3 pre-authorized tests replaced in place: +1 conveyor, +1 stage, +2 rule 23, +3 rule 21.

## Checks run

- `uv run pytest tests/release`: 393 passed.
- `make check`, run locally with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_512`:
  - `tests: failed (10871 tests collected …)`. The only failure was `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, because the formatting fix wasn't committed yet. That fix is now committed.
  - `recorded failures: 0 failed`.
  - The areas, words, secrets, secret files, pins, exception text, lint, format and types checks all passed.
  - The final `make check` after this report is committed: see `## Proof

- `origin/main` moved to `8aa32c7` (sds #151) while I worked, and I merged it before the push.
  The CI run on `8aa32c7` (main, run 48711610680) says `tests: passed (11048 tests collected`.
- This PR (#153), CI run **48712987875** on `171590c`, concluded `success` with these lines:
  - `tests: passed (11055 tests collected, 11055 passed`
  - `recorded failures: 0 failed`
  - `words: passed`
  - `exception text: passed`
  - `all checks: passed`
- 11,048 + 7 new tests = 11,055. The 3 pre-authorized tests were replaced in place, not added.
- The final local `make check`, after the merge and with the report committed, reached only
  `tests: failed`, from one test outside my files: `tests/instance/web/test_health.py::test_not_ready_when_no_migration_is_applied`.
  That test connects as the roles it creates, and this host's `pg_hba` refuses them
  (`fe_sendauth: no password supplied`; see Concerns). The nested clean-tree test failed only
  because of that same test. Every other check passed, including words, exception text, and
  recorded failures (0). CI, which has a PostgreSQL that accepts those roles, passed all 11,055
  tests.

## Files changed

- `src/sds/release/deploy.py`
- `src/sds/release/calls.py`
- `tests/release/after_the_merge/deploys/test_the_stage.py`
- `tests/release/after_the_merge/deploys/test_on_the_conveyor.py`
- `tests/release/after_the_merge/deploys/test_rule_27.py`
- `tests/release/after_the_merge/deploys/test_rule_23.py`
- `tests/release/after_the_merge/deploys/test_rule_21.py`
- this report

## Self-review

- The branch reuses the head read's `Replied` returned by `_asked`. The same shape is used for the
  refused deploy, so there's one way to give out stuck. There's no new helper, and nothing is
  copied.
- The only existing tests changed are the three pre-authorized ones.
- Small choices I made:
  - The name `HEAD_MOVED_LINE`.
  - The line's exact words.
  - I kept the `stage.py` docstring unchanged because it doesn't mention what's not built.

## Concerns

- `Returned.stuck_on` in `orchestrator/stage_contract.py` is documented as "the call name of the
  stage's reply that holds GitHub's refusal". The `Stuck` entry in `orchestrator/entries.py` is
  documented as "GitHub refused Release's merge". Both are now narrower than what they hold: a
  landlord refusal (D-143), and now a moved head (D-147). Those files are outside this piece's
  scope, so I left them. Build quality 7 says HQ should scope a wording fix.
- On this host the PostgreSQL record tests that connect as the roles they create (with no password)
  fail on `fe_sendauth`, including `tests/instance/web/test_health.py`. The host's `pg_hba` trusts
  only `devon` over TCP, so a local `make check` can't pass here. The handoff's "no password is
  needed on this host" holds only for `devon`. CI passed every test. I wrote no password into any
  file.
- The record line "merged but not deployed" on close, wiring the stations, and pacing are left out,
  as the handoff says (choice 7).

## Rules followed

- 5, the flow runs one way: the moved head doesn't send the work round again or back. It stops at
  Release.
- 6, every stage is accounted for: the stuck entry accounts for Release in this round, as D-127 and
  D-143 do. The stage line stays unwritten for stuck work, as the contract says.
- 21, work never waits silently: the stuck work comes to the Warden. The Warden's retry is safe and
  reads the head again under a fresh name with fresh tries, as the rule 21 tests show.
- 25, a module acts only on what its work names: no deploy is asked on a moved head, so the landlord
  acts on nothing. The head read acts on nothing, and that is unchanged.
- 30, outside replies are checked: the head reply is still read strictly by `head_call.read_reply`
  before its commit is compared.
- 9: doesn't apply. Nothing is rolled out, and no rollback is involved.
- 10, two acceptances: unchanged. Release still runs only after the acceptance.
- 16, SDS checks a step done by hand: the head reply is read only when the module itself gave it.
  This is unchanged, and the `test_rule_16.py` tests still pass.
- 27, Release puts live the exact candidate: a head that isn't the candidate's commit is never
  deployed and never said to be live. `test_rule_27.py` checks for stuck with no call.
- 34: doesn't apply. Make isn't touched.
- 36: doesn't apply. There is no rollback.
- 11, the record names who acted: the stuck entry is added by the instance, as the conveyor already
  does.
- 28, add-only record: the stuck entry is a new entry. A second stuck after a retry is another new
  entry under the suffixed name.
- 12: doesn't apply. No secrets are touched.
- 18, the landlord holds the hosting credential: no landlord ask is made on a moved head.
- 23, a secret never appears in a log or the record: the line holds no commit id and no reply text.
  `test_rule_23.py` checks that neither `TIP` nor `COMMIT` appears in anything given back. The moved
  head stays in the head read's reply.
- 35, the Warden's stop outranks everything: unchanged. The conveyor checks the stop before running
  the stage.

## Build qualities

1. One home: the stuck shape is `Returned(STUCK, line, stuck_on=replied.call_name)`, the same as the
   refused deploy's. The line is one constant.
2. Couldn't check is never fine: couldn't check on the head read still gives three tries, then
   `CouldntCheckError`.
3. One job: `after_the_merge` gained two lines.
4. Stated contract: the stuck return meets `stage_contract._stuck_problems`. The conveyor tests run
   it through the contract.
5. Tests prove behavior: they test the stage alone, on the conveyor, and through the Warden's retry.
6. Nothing dead stays: `NotBuiltError` is deleted.
7. Documents match the code: the step 1 docstring is rewritten. See Concerns for the orchestrator
   docstrings outside this piece's scope.
8. Machine-checked: the words, exception text and format checks pass.

## Standards followed

- Code Brain 5 (BLOCK), no secrets or bodies echoed: no reply text reaches the line, a reason, or an
  error.
- Code Brain 4 (BLOCK), never swallow: no new `except`. The moved head is an answer by name
  (`Outcome.STUCK`), not a caught error.
- Code Brain 3 (BLOCK), structured logs: no log line is added.
- Code Brain 8 (WARN), no internals in an answer: the line is fixed text.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: ruff lint, format and types pass, and
  CI runs `make check`. The tests were written first and seen to fail before the code.
