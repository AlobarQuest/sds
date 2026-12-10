Outcome: done

# Report: Release after the merge, piece (a)

Handoff: `~/Projects/sds-hq/state/handoffs/p2-s4-release-after-merge-a.md`. Branch
`hq/p2-s4-release-after-merge-a`, from `260dcac`, with `origin/main` (`6bfc798`, a `CLAUDE.md`
change only) merged in.

## What I built

- **The seam (choice 1).** `Given` gains `release_part: ReleasePart | None = None`, where
  `ReleasePart` is `footprint.ReleasePart` (`Deploys | DoesntDeploy`). `given_to_a_stage` still
  builds the given without it. The module and `Given` docstrings say who passes it in, and when.
- **One home for "this round's write landed" (choice 2).** `release.stage.merged_in_this_round(given)`
  is false from the record alone (`_call_name` and `this_round.tries`) while no try has a reply. With
  a reply in, it goes through `_the_write`, which is the path `run` also uses. That path checks the
  acceptance, the candidate, and the member, then calls `_read`. The function is true only for done
  or already there. `run` and `merged_in_this_round` share `_the_write`, so the path isn't copied
  and no `except` is added.
- **The conveyor (choice 3).** `Orchestrator.release_parts: ReadsReleaseParts | None = None`. At
  Release, `_run` asks `merged_in_this_round(given)`. Only when that's true does it call
  `_release_part`, which gives one of the following results:
  - No reader is joined: a refused step, `NO_RELEASE_PARTS`.
  - The reader raises: a refused step naming only `type(error).__name__`, with the "Not swallowed"
    comment. The reader's call has its own `try`, and the tuple unpack sits inside it, so a reply of
    the wrong shape is a refused step too.
  - The returned `Member` or the part's `member` isn't the work's member (compared by
    `MemberName.of` against `MemberName(client, member)` from `first_entry`), or the part isn't
    `Deploys` or `DoesntDeploy`: a refused step, `ANOTHER_MEMBERS_PART`.
  - Otherwise, `dataclasses.replace(given, release_part=part)` and the stage runs.
- **What `ReleaseStage.run` gives (choice 4).** After done or already there:
  - `DoesntDeploy`: `Returned(Outcome.DONE, "the candidate's commit <commit> is on the default
    branch, and the member's app doesn't deploy from it")`, with no facts and no names. The commit
    comes from this round's `Made`, through `_releasable`, never from `PutAnswer.commit`. The fixed
    part is the constant `DOESNT_DEPLOY`.
  - `Deploys`: `NotBuiltError(work, THE_DEPLOY)`.
  - No part given: `NoReleasePartError(work)`.
  - `AFTER_THE_MERGE` is gone: nothing reached it any more.
- **After the done line (choice 5).** `next_move._forward` moves the work to Watch and report, and
  the next step is refused as "Watch and report isn't joined". A conveyor test expects exactly that.
- **Errors matched by type (choice 6).** No code branches on an exception's text, and no
  `text-branch:` marker was added. The exception text check passes.

### Small choices I made

- **One home for the stage's raise.** Choice 3 asks for `merged_in_this_round` inside the same
  `try` as `stage.run`, and for the reader's call in its own `try` outside it. Both can't hold
  literally, because the reader's call sits between the two. I gave the `StageRaisedError` wrap one
  home, `_as_the_stage(place, act)`, and both calls use it. A raise in either is `StageRaisedError`
  with the same message. A reader's raise never reaches it.
- **The done line's wording.** The line says "is on the default branch, and" in place of a
  semicolon. "Already there" means the branch holds the candidate as its commit or an ancestor of
  it (`modules/github/writer.py`), so the line holds for both answers.
- **Test placement.** `tests/release/conftest.py` and `tests/orchestrator/conftest.py` aren't on
  my list, so I left them unchanged. New tests live in two new directories, each with its own
  `conftest.py`:
  - `tests/orchestrator/release_part/`: `Reader`, `never_asked`, and `ReadingFlow`, a `Flow` whose
    orchestrator has `release_parts` joined through `dataclasses.replace`.
  - `tests/release/after_the_merge/`: the stage-direct and conveyor tests.
- **The member to expect.** `_release_part` builds the expected `MemberName` from `first_entry`'s
  `client` and `member`, and uses `assert first is not None`. The stage's own path has already
  raised `NotReleasableError(NO_MEMBER)` for a work with no first entry, so the assert records a
  fact rather than guarding a case. `_stuck` uses the same pattern.

## Tests and checks run

- Full suite, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_500` (a database I
  created for this worker): `10194 passed, 61 failed`. All 61 failures were in
  `tests/checks/test_make_check.py`. That file runs lint and format on the tree, and the run started
  while my tree still had 4 lint findings. I fixed those, then reran the file:
  `73 passed in 373.85s`.
- No existing test outside the six pre-authorized files changed or failed.
  `tests/orchestrator/nothing_left/test_unchanged.py` passes.
- Each check except the test suite, run through `own_checks.CHECKS`: lint, format, types, areas,
  words, secrets, secret files, pins, and exception text all `PASSED`.
- `make check`: final local run and CI run results are under "Proof".
- `code-standards risk --repo .`: verdict `normal`, so `vendor-review` wasn't needed.
- `/code-review` (high) on `main...HEAD`: 5 findings, all nits. See "Self-review".

New tests (56, plus the six updated files):

- `tests/release/after_the_merge/test_what_release_gives_out.py`: stage-direct tests.
  - After done and after already there with `DoesntDeploy`, the done line names `COMMIT` from
    `Made`, not the reply's `TIP`.
  - With `Deploys`, `NotBuiltError(THE_DEPLOY)`. With no part, `NoReleasePartError`.
  - With either part, nothing changes for a reply not yet in, couldn't check asked again, branch
    moved, stuck, and a person's reply.
- `tests/release/after_the_merge/test_merged_in_this_round.py`:
  - True for done and already there.
  - False for no reply, for each answer that didn't land, after a couldn't check asked again, and
    for a reply from another round.
  - With no reply, false even with no acceptance, nothing made, or no first entry.
  - With a reply in, it raises what `run` raises for no acceptance, nothing made, a person's reply,
    and an unread reply, with the same text.
- `tests/release/after_the_merge/test_on_the_conveyor.py`:
  - With `DoesntDeploy`, the done line, then the move, then the refused "Watch and report isn't
    joined" step.
  - With no reader joined, a refused step that adds nothing.
  - A reader that raises is refused naming its type alone.
  - No footprint kept (a reader that raises for a member with none) is refused on each step, and
    never gives a done line.
  - Six cases of another member's part, or not a part, are each refused. They include a part whose
    `member` disagrees with the returned `Member`, and another client's member of the same name.
  - A reply of the wrong shape is refused naming `ValueError`.
  - A reply not in yet, a couldn't check asked again, and a refused write make no read: the reader
    fails the test if it's called.
  - With `Deploys`, `StageRaisedError` from `NotBuiltError(THE_DEPLOY)`.
  - A person's reply raises from the merged check as the stage's raise, with no read.
- `tests/release/after_the_merge/test_rule_27.py`, `test_rule_21.py`, and `test_rule_23.py`. See
  "Rules followed".
- `tests/orchestrator/release_part/test_before_the_merge.py`: a stand-in Release stage, with a
  reader that fails the test if called, runs to finished with no read. With no reader joined, it
  also runs as before.

## Files changed

- `src/sds/orchestrator/stage_contract.py`: the `Given` field and docstrings.
- `src/sds/orchestrator/conveyor.py`:
  - `release_parts`, `_release_part`, `_as_the_stage`, `NO_RELEASE_PARTS`, and
    `ANOTHER_MEMBERS_PART`.
  - The module and `Orchestrator` docstrings.
- `src/sds/release/stage.py`:
  - `merged_in_this_round`, `_Write`, `_the_write`, `_after_the_merge`, `NoReleasePartError`,
    `THE_DEPLOY`, and `DOESNT_DEPLOY`.
  - `AFTER_THE_MERGE` removed, and the module docstring rewritten.
- `src/sds/release/__init__.py`: the paragraph on what Release gives out after the merge.
- The six pre-authorized test files, each changed to its new expectation:
  - `tests/release/test_the_write_reply.py`
  - `tests/release/test_rule_21.py`
  - `tests/release/test_rule_23.py`
  - `tests/release/asking_again/test_asking_again.py`
  - `tests/release/asking_again/test_on_the_conveyor.py`
  - `tests/release/retried/test_the_conveyor.py`
- New test files:
  - `tests/orchestrator/release_part/conftest.py` and `test_before_the_merge.py`.
  - `tests/release/after_the_merge/conftest.py`, `test_what_release_gives_out.py`,
    `test_merged_in_this_round.py`, `test_on_the_conveyor.py`, `test_rule_21.py`,
    `test_rule_23.py`, and `test_rule_27.py`.

## Self-review

`/code-review` (high) gave five nits. I kept the code as it is for each one:

1. **The conveyor asks `ReleaseStage`'s `merged_in_this_round`, not the joined stage.** This is
   HQ's choice 3. A stand-in Release stage has no write reply named `PUT`, so the merged check is
   false for it from the record alone. A test holds that: the stand-in runs as before, with no read.
2. **The write path runs twice on a landed merge,** once in `merged_in_this_round` and once in
   `run`. This is HQ's choice: the stage keeps no ports, and the same given gives back the same.
   Both are pure on the given. Tests show that both raise the same named error, with the same text,
   for the same given.
3. **`assert first is not None` in `_release_part`.** See "Small choices". Turning it into a refused
   step would add a branch nothing can reach (build quality 6).
4. **"Already there" with a later commit.** The module's contract says the branch holds the
   candidate as its commit or an ancestor of it, so the line is true.
5. **A reader that keeps failing leaves Release refused on every step.** This is choice 3 as
   written, the same as the version limits. A refused step is an alert (`Step.alert`), and Release's
   time limit raises the work through `past_limit` (rule 21).

Change Manager's pages: `src/sds/change_manager/` shows no stage line. `page_text.py` holds only
fixed text, and no page reads a `StageLine` or its `line`. So a Release done line doesn't appear on
a page today. I changed nothing there.

## Concerns

- I created the PostgreSQL database `sds_test_hq_w_500` for the record tests, because the suite
  needs one and it didn't exist. HQ may want to drop it after the merge.
- The done line holds the candidate's 40-character commit in its text. `SECRET_SHAPES` has no
  bare-hex shape, so the record's screen keeps the line: the conveyor test sees `RAN`, not
  `STOPPED`. If a later shape matches 40 hex characters, this line would stop the work. HQ's choice
  4 already names this.
- No standard in the handoff covers the `assert` in conveyor code. I followed the conveyor's
  existing use of `assert` in `_stuck`.

## Rules followed

- **Rule 5:** The flow runs one way. The done line moves the work forward to Watch and report.
  Nothing returns to Decide (`test_on_the_conveyor.py`).
- **Rule 6:** Release's line in the record says what was done. Watch and report isn't skipped: its
  step is refused while it isn't joined.
- **Rule 9:** Doesn't apply. No rollback or break check is added in this piece.
- **Rule 10:** Unchanged. Release's acceptance check runs first on the shared path. A test shows
  that `merged_in_this_round` raises `NotAcceptedError` as `run` does.
- **Rule 11:** The done line is added by the instance (`_line`), as every stage line is.
- **Rule 14:** Doesn't apply. No instance-specific code; the reader is a joined part.
- **Rule 15:** Doesn't apply. No instance creation.
- **Rule 16:** A person's reply is never read as a merge. `merged_in_this_round` raises
  `NotByTheModuleError` as `run` does, stage-direct and on the conveyor, with no read.
- **Rule 18:** Doesn't apply; it waits for step 6, as the handoff says. No rule test is written. No
  credential is added.
- **Rule 19:** Doesn't apply; it waits for step 6. No rule test is written.
- **Rule 21:** `tests/release/after_the_merge/test_rule_21.py::test_rule_21_a_refused_read_is_asked_again_on_the_next_step`.
  A refused read stores nothing and is asked again on the next step, which gives one done line and
  makes no second write. `tests/release/test_rule_21.py` (updated) shows that a kept reply with no
  reader is refused the same way twice, with no second call.
- **Rule 23:**
  - `tests/release/after_the_merge/test_rule_23.py::test_rule_23_a_readers_raise_reaches_no_reason_and_no_entry`:
    the reader's text reaches no reason and no entry.
  - `tests/release/test_rule_23.py` (updated): the write's reason reaches no refused step.
- **Rule 25:** Unchanged. The write's call may act on the work's member alone and delete nothing.
- **Rule 26:** The orchestrator gets only a reader of one member's Release part, joined where it's
  needed.
- **Rule 27:** `tests/release/after_the_merge/test_rule_27.py::test_rule_27_the_done_line_names_the_commit_verify_checked`.
  The done line names `Made`'s commit, never the `already there` reply's later commit.
- **Rule 28:** Only adds. A refused step adds nothing, and the done line is a new entry.
- **Rule 30:** The reader's answer comes from outside the stage, and it's checked before use. Its
  shape, its types, and both member names are checked. Each failure is a refused step
  (`test_on_the_conveyor.py`, the six other-member cases and the wrong-shape case).
- **Rule 33:** Doesn't apply. No dependency is added.
- **Rule 34:** Doesn't apply. Nothing at Make or Verify changes.
- **Rule 35:** Unchanged. The Warden's stop is asked before `_run`, so a held step never reads.
- **Rule 36:** Doesn't apply. No rollback in this piece.

## Build qualities

1. **Every fact has one home.**
   - "This round's write landed" is `merged_in_this_round`, on `run`'s own `_the_write` path.
   - The stage's raise has one home, `_as_the_stage`.
   - The fixed line and reasons are module constants.
2. **"Couldn't check" is never reported as "fine".** A footprint that can't be read, is missing, or
   is another member's is a refused step, never a done line.
3. **One part does one job.** `_release_part` reads and checks the part, and `_after_the_merge`
   gives Release's outcome.
4. **Parts talk through a stated contract.** `ReadsReleaseParts` is the reader's contract, and
   `Given.release_part` is the stage's. `contract_problems` still checks the done line.
5. **Tests prove behavior, and they run.** 56 new tests and the 6 updated files all run, with no
   recorded failures.
6. **Nothing dead stays.** `AFTER_THE_MERGE` is removed.
7. **A document says what the code does.** The docstrings for `stage.py`, `release/__init__.py`,
   `conveyor.py`, `Orchestrator`, `stage_contract.py`, and `Given` are rewritten, and so are those
   of the six test files.
8. **A standard that matters is checked by a machine.** The exception text check and the words
   check pass on the change.

## Standards followed

- **Code Brain 5 (BLOCK):** No secret, credential, header, token, or body is logged or echoed. No
  log line is added.
- **Code Brain 4 (BLOCK):** The reader's raise isn't swallowed. It becomes a refused step naming
  its type, with the version limits' "Not swallowed" comment. Errors in the merged check and the
  stage become `StageRaisedError`, with the cause chained.
- **Code Brain 3 (BLOCK):** No log line is added.
- **Code Brain 8 (WARN):** Every refused reason is fixed text or an error's type, never its text.
  Tests check that the marker text is absent.
- **sds's exception text check:** Errors are matched by type only. The check passes, and no
  `text-branch:` marker was added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format and
  pyright pass. Tests come first for each new behavior, and each rule's test is named as the
  repository requires.

## Proof

PR: https://github.com/AlobarQuest/sds/pull/139. The PR's checks don't merge it.

Local `make check` on the committed tree (`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_500`)
ended `all checks: passed`, with exit 0.

The CI `make check` job (run 48613480470) passed in 8m0s. These lines are quoted from its log:

```
tests: passed (10291 tests collected, 10291 passed: ...)
recorded failures: 0 failed
areas: passed (783 files of code)
words: passed (791 files)
secrets: passed (948 files, and 1806 versions of files and 171 commits)
exception text: passed (782 files of Python)
all checks: passed
```

That's 10,291 tests collected, against 10,235 at `260dcac`: the 56 new tests.
