Outcome: done

# Report: Watch and report's stage, first piece (p2-s4-watch-and-report-stage)

Worker W-517. Branch `hq/p2-s4-watch-and-report-stage`, PR #158 (not merged). `origin/main` was merged
at `daf3cf9`.

## What I built

- **`src/sds/watch_and_report/stage.py`**: `WatchAndReportStage.run(given) -> Returned` is pure. It
  gives back one call per run. First it deletes each round branch (`branches.deleted`), then it reads
  the running commit (`read_again.read_again`). The done line (`Outcome.DONE`) comes only when both
  are done. It joins each branch's part with "; ", and for a deployed app it adds "the app still
  reports the merged commit <commit>". When there's no round branch and no read, it gives
  `Outcome.NOTHING_NEEDED` with its reason. It never gives back stuck.
- **`src/sds/watch_and_report/branches.py`**: for each `RoundBranch` from `Given.round_branches()`, it
  asks the GitHub module to delete the branch with `branch_delete_call.ask(branch, commit)`. The
  call's name is `asked_to_delete(branch, commit)` ("delete the branch … at …"), so the name says what
  will be deleted before anything is deleted (rule 25). The call may act on and delete that branch
  alone. Each answer is read strictly with `read_reply`:
  - deleted acted on and deleted the branch;
  - left, already gone, and couldn't check acted on nothing.

  Each branch is named as deleted, left (with its head and SDS's commit), or already gone.
- **`src/sds/watch_and_report/read_again.py`**: there is a read only when the record holds, in this
  round, both Release's done line and a call Release made to the running-commit module. Release makes
  that call only after the deploy started, and gives a deploy's done line only once the read reported
  the candidate's commit.
  - The merged commit comes from the record: it's this round's `Made` commit, through
    `round_branches`.
  - The address comes from `given.release_part`. With none, or with `DoesntDeploy`, the stage raises
    `NoReleasePartError`. A deployed round with no commit raises `NothingMergedError`.
  - The merged commit passes. Another commit gives a new numbered read (`…, read 2`) and no line, as
    Release's loop does.
- **`src/sds/watch_and_report/calls.py`**: holds `Ask`, `ReadReply`, and `asked`. `asked` gives back
  the call until this round holds a reply. It reads a reply only when the module itself gave it
  (otherwise `NotByTheModuleError`). It checks that the reply acted on and deleted exactly what its
  answer did (otherwise `ActedOnError`). It asks the module's own couldn't check again up to
  `this_round.TRIES` tries, then raises `CouldntCheckError`. The file also holds Watch and report's
  own errors.
- **`src/sds/orchestrator/stage_contract.py`**:
  - New `RoundBranch` and `Given.round_branches()`, the one home of the branches a work's record
    names: one per `Made` of this work whose candidate holds a commit, named by `round_branch`, in
    round order.
  - `Given.named()` includes those branches at Watch and report only.
  - The `release_part` and module docstrings say what's true now: the conveyor passes the part in
    only at Release, and Watch and report reads it when it's given.
  - Nothing else in the contract changed.
- **`src/sds/watch_and_report/__init__.py`**: its docstring says what the area takes in and gives
  out, and that it isn't joined.

Release's `after_retries` wasn't moved or copied. `Retried` refuses any stage but Release
(`entries.py`, "the Warden retries only at Release"), so a Watch and report helper for the Warden's
retries would be dead code (build quality 6). Release's code is untouched.

## Tests and checks run

- `tests/watch_and_report/`: 41 tests, all pass.
  - `test_rule_6.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, and `test_rule_30.py`
    hold the rule tests.
  - `test_the_branches.py` covers D-141 and D-148, `test_the_read_again.py` covers D-149, and
    `test_the_contract.py` covers the contract.
- Collected: **11105** at `origin/main` `daf3cf9` and **11146** on this branch: +41, which is only
  the new tests. Recorded failures: 0.
- `make check` locally: lint, format, types, areas, words, secrets, secret files, pins, exception
  text, and recorded failures all **passed**. Tests: 10120 passed and 15 failed, with 1011 errors.
  Every error and failure except one is on this host's `pg_hba` (`fe_sendauth: no password supplied`)
  in tests that log in as their own roles:
  - `tests/record/**`;
  - `tests/instance/web/**`, including `test_health.py`'s four migration-state tests;
  - `tests/intake/*` on the record, and `tests/decide/*` on the record;
  - `tests/orchestrator/cancel/test_with_the_login_checker.py`;
  - `tests/record/test_migrations.py`, `test_engine.py`, and `test_rule_29.py`.

  The one other failure is `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. It failed
  because the tree was uncommitted during that run, and the committed tree has nothing uncommitted.
  CI is the proof for all of these.
- `/code-review` (medium) on the diff gave three nits:
  1. `_deployed` doesn't check order. Release can't write its done line and then call in the same
     round, so this isn't a defect. The docstring was reworded to say exactly what the record shows.
  2. A reply with no commit could loop. It can't: `RunningCommitAnswer` reported always holds a
     commit.
  3. Two `Made` entries in one round. They can't exist: the record holds one `Made` per round, and a
     second conflicts on its key.
- `code-standards risk --repo .`: **normal**, so no vendor review was needed.

## Proof

- CI run **48787544857** on `f993533` (the code, merged with `origin/main` `daf3cf9`): success,
  `tests: passed (11146 tests collected, 11146 passed …)` and `all checks: passed`. CI passed the
  PostgreSQL role-login tests that fail on this host. The push that adds this report starts a new
  run on the same code.
- Collected line: `11146 tests collected` (branch), `11105 tests collected` (`origin/main` `daf3cf9`).

## Files changed

- `src/sds/orchestrator/stage_contract.py`
- `src/sds/watch_and_report/__init__.py`, `stage.py`, `branches.py`, `read_again.py`, `calls.py`
- `tests/watch_and_report/conftest.py` and eight test files
- `docs/superpowers/reports/p2-s4-watch-and-report-stage-report.md`

## Self-review

- The stage is pure: it reads `given.entries` and `given.release_part`, and never the time or a
  model's words.
- A branch is named only from a `Made` of this work (`entry.work == given.work`), through
  `round_branch`, the one home of the name. A delete of any other branch is refused by the contract,
  and a test proves it.
- No reply text reaches a line or an error. Lines hold branch names, commits, and heads. Errors
  hold the call module's fixed reasons.

## Concerns

- **Duplication with Release (build quality 1).** `calls.asked` follows the same pattern as Release's
  `deploy._asked`, and its three errors mirror `release/calls.py`'s with Watch and report's words. A
  single shared asker would need changes to `release/deploy.py` and new call signatures for Release's
  errors. The handoff allows only moves in `release/calls.py` and import updates, so I didn't share
  them. That could be a follow-up with its own scope: move the asker and errors to one home in
  `orchestrator/`, keyed by the stage.
- **The deploy is detected from Release's call, not from Release's line text.** The record holds no
  structured fact on Release's done line that says "deployed". The stage infers a deploy from a
  `Called` at Release, in this round, to the running-commit module, together with Release's done
  line. That's structured, but it's an inference. A fact on Release's done line would be more direct,
  but it would change Release, which is out of scope.

## Follow-ups for piece B (the join)

- The conveyor passes `release_part` only at Release (`conveyor.py`, the `merged_in_this_round`
  branch). For deployed work at Watch and report, piece B must read the part and pass it in, or the
  stage raises `NoReleasePartError`. Piece B can call `read_again._deployed`'s test (it may want a
  public name) to decide when to read it.
- The stage's errors (`CouldntCheckError`, `NotByTheModuleError`, `ActedOnError`,
  `NoReleasePartError`, `NothingMergedError`) are raised out of `run`. The conveyor's `_as_the_stage`
  wraps them as it does Release's. Piece B decides which ones leave the work waiting (and so past
  Watch and report's limit, an alert).
- The numbered reads have no upper bound. Like Release, the time limit is what raises the alert, so
  piece B's limit is the only stop.
- The set-time wait before the read isn't in the stage, because it needs the time. Piece B can hold
  the work before running the stage, or gate the read on the wait.
- `Given.named()` adds the round branches only at `Stage.WATCH_AND_REPORT`. The scripted Watch and
  report stage in `tests/orchestrator/conftest.py` is unaffected.

## Rules followed

- **5 (the flow runs one way):** the stage never names a stage or moves work. It gives back a call or
  a line.
- **6 (every stage is accounted for):** it gives a done line, or "nothing was needed" with its reason
  when there's no branch and no read (`test_rule_6.py`).
- **9 (a change that breaks the app can be rolled back):** this piece builds no rollback (house rule 3
  isn't settled). Another commit only keeps the work waiting, with a new read, and nothing stands in
  for a rollback.
- **11 (the record names who acted):** every reply is read only when it's by the module itself
  (`NotByTheModuleError` otherwise). The conveyor writes the lines by the instance.
- **21 (work never waits silently; a retry is safe):** a re-run before a reply gives the same call,
  and after a reply asks nothing new. The module's couldn't check is asked again up to the tries,
  then raised, never a done line (`test_rule_21.py`). The time limit is piece B's.
- **23 (a secret never appears):** no reply text reaches a line or an error. The app's address stays
  in the read's ask (`test_rule_23.py`).
- **25 (a module acts only on what its work names; a delete says what it deletes first):** the call's
  name and ask name the branch and SDS's commit. Only this work's `Made` branches are asked, and the
  contract refuses any other branch. A reply that acted on or deleted more than its answer is refused
  (`test_rule_25.py`, `test_the_contract.py`).
- **28 (SDS only adds to the record):** the stage adds nothing itself. Each try and each read has a
  name of its own, so every call and reply is kept.
- **30 (everything from outside is checked):** replies about another branch, commit, host, or path,
  and text that can't be read, raise `CouldntCheckError` (`test_rule_30.py`).
- **35 (the Warden's stop outranks everything):** the stop is the conveyor's, and this piece has no
  path around it.
- **36 (a rolled-back change is held):** no rollback or hold is built (house rule 3 isn't settled).

## Build qualities

1. **One home:** `Given.round_branches` is the one home of the branches a work names, and it uses
   `round_branch`. The merged commit is read through it too. The concern above covers the asker
   mirrored from Release.
2. **Couldn't check is never fine:** after the tries, couldn't check raises and never gives a done
   line.
3. **One part, one job:** four small modules, each of which reads in one sitting.
4. **A stated contract:** `contract_problems` checks each call and line (`test_the_contract.py`).
5. **Tests prove behavior and run:** there are 41 tests, all collected and passing.
6. **Nothing dead:** no retry-name helper was built for a stage the Warden can't retry at.
7. **Documents say what the code does:** the area's, the stage's, and each module's docstrings, and
   `Given.release_part`'s, were updated.
8. **Checked by a machine:** the rule tests run in `make check`.

## Standards followed

- **Code Brain 5 (no secrets in logs):** no log lines, and no reply text beyond branch, commit, and
  head ids reaches a line or an error.
- **Code Brain 4 (never swallow an exception):** `CouldntCheck` from a read is raised again as
  `CouldntCheckError`, and nothing is caught and passed over.
- **Code Brain 3 (structured logs):** no log line was added.
- **Linting and formatting, CI gate, testing strategy:** ruff, format, and pyright pass, and the gate is
  `make check` in CI. I wrote the tests in `tests/watch_and_report/` before the stage's code. The
  `stage_contract.py` change (`round_branches`, `named()`) went in just before its tests in
  `test_the_contract.py`, not after them as the handoff asks. The tests were written against it
  before anything used it.
- Not covered by the handoff's standards: none found.
