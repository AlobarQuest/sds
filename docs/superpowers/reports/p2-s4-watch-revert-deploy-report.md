Outcome: done

# Report: Watch and report deploys the revert and checks the app runs it (D-154, the rollback, piece R3)

Worker W-531. Branch `hq/p2-s4-watch-revert-deploy`, based on `origin/main` at `45a3201` (sds #174). `origin/main`
hasn't moved since, so the merge before the push found nothing new.

## What I built

- **`src/sds/watch_and_report/revert_deploy.py`** (new). `revert_deployed(given, part, member, commit)` returns one
  call per run, and each call is asked until this round has its reply:
  1. **Head read** (`REVERT_HEAD`). This is `head_call.ask(revert_commit)` to the GitHub module, read with
     `head_call.read_reply`. If the head isn't the revert commit, it raises `RevertHeadMovedError(work, round,
     commit, head)` and asks for no deploy. The error's text says nothing was deployed and that stuck work at Watch
     and report isn't built yet.
  2. **Deploy** (`REVERT_DEPLOY`). This is `deploy_call.ask(part.app, revert_commit)` to `landlord_replies.MODULE`,
     with `may_act_on=(member,)` and `may_delete=()`, read with `deploy_call.read_reply`.
     - Started goes on to the read.
     - Refused raises `RevertDeployRefusedError(work, round, commit, refusal)`. The refusal is the landlord's
       `Refusal` as the reply holds it. The text says the revert is on the default branch and wasn't deployed, and
       that stuck work isn't built yet.
     - Couldn't check is asked again under `this_round.TRIES`. After the last try it raises `CouldntCheckError`
       with `DEPLOY_TRIES_USED` and `DEPLOY_WHAT`.
  3. **Running-commit read** (`REVERT_READ`, then `…, read N`). If the app reports the revert commit, it raises
     `RevertLiveError(work, round, commit)`, whose text says the hold isn't built yet. Any other commit gives
     read N+1 on the next step.
- **`revert.py`**. `reverted(given, part)` now goes on to `revert_deployed` with the revert commit from the
  rollback's done or already-there reply, read from the record on each run. `RevertWrittenError` is no longer
  raised, so I removed it. `RevertRefusedError` and every path to `HealthFailedError` are unchanged.
- **`read_again.py`**. The merged commit's read and the revert's read share one home for the running-commit read:
  - `numbered(name, number)` gives a read's numbered name.
  - `running_commit_read(part, name, what, line)` builds the `Ask`.
  - `reported(given, data, part, what)` is the strict reply reader. It was `_reported`, and now takes `what` so
    each read's errors name their own read.

  The merged commit's read behaves exactly as before, and its existing tests are unchanged.
- **`health_after.py`** passes `part` to `reverted`.
- **Docstrings** (build quality 7) are updated in `__init__.py`, `stage.py`, `revert.py`, `health_after.py`,
  `read_again.is_a_read`, and in `conveyor.py`: the module docstring, `_read_waits`, and `_ended_read`. The
  `conveyor.py` changes are docstrings only.

### The conveyor check (item 4), and ended work (item 6)

**Nothing outside `watch_and_report/` needed a change.**

- **`is_a_read`** matches the revert's read, because it goes to `running_commit.MODULE`.
- **`_read_waits`** holds a matching read only until `arrived_at + wait`. The revert's read comes after the merged
  commit's read has already waited, so it's never held. That matches the merged commit's reads 2 and later.
  `test_the_revert_read_doesnt_wait_again_after_the_merged_commits_read` (wait = 600) shows it.
- **`_ended_read`** drops a revert read that is still out when the work ends, as it drops the merged commit's.
  Ended work reads nothing (D-152), and a read acts on nothing, so dropping it does no harm.
- **The head read and the deploy** go to the GitHub and secret store modules, so `_ended_read` never matches them.
  A deploy still out when the work ends is asked again like any other call, not dropped and not blocked. After
  that, the stage gives its branches-only line. `tests/orchestrator/close_waiting/test_the_revert_deploy.py` proves
  this.
- **The `stage_account.py` account** for a close or cancel at Watch and report reports the latest read reply of
  any running-commit call, as "Watch and report read that the app runs the commit {commit}". After the revert's
  read, that's the revert commit, named as such. That's true, and it never claims to be the merged commit, so it
  doesn't count the revert's read as a read of the merged commit. No change was needed.

## Tests and checks run

- `tests/watch_and_report`, `tests/orchestrator/watch_and_report`, `tests/orchestrator/close_waiting`: 247 passed.
- **Collected count:** 12,147 at the base, measured in a throwaway worktree at `45a3201`, and 12,206 now (+59). A
  diff of the collected test IDs shows that every added or removed ID is in a file this change touches. Nothing is
  skipped.
- **Database-backed fixture tests**, with `SDS_TEST_DATABASE` set to my own `sds_test_hq_w_531`. These are
  `tests/decide/`, `tests/record/reading/`, `tests/instance/web/client_paths/`, `tests/watch_and_report/`,
  `tests/orchestrator/watch_and_report/`, and `tests/orchestrator/close_waiting/`.
  - Here: 404 passed and 351 errors. At the base `45a3201`, run the same way: 345 passed and 351 errors.
  - All 351 errors are this host's `fe_sendauth: no password supplied`, raised when a fixture logs in as its own
    role. CI is the proof for those. They're in `tests/decide/` (on the record, something-happened on PostgreSQL,
    the login checker), `tests/record/reading/`, and `tests/instance/web/client_paths/`.
- **`make check`**, the final run after committing this report: ruff lint, format, pyright, areas, words, secrets,
  secret files, pins, exception text, and recorded failures all pass. Its tests answer fails locally only on the
  same host-caused `fe_sendauth` errors, across `tests/record/`, `tests/instance/web/`, `tests/intake/`,
  `tests/decide/`, `tests/orchestrator/cancel/test_with_the_login_checker.py`, and
  `tests/change_manager/acceptance`. It also fails on these, which a full run showed fail the same way for the
  database login:
  - `tests/record/test_engine.py`
  - `tests/record/test_migrations.py`
  - `tests/record/test_rule_29.py`
  - `tests/instance/web/test_health.py`
  - `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. It runs `make check` inside itself, and that
    inner run's tests answer hits the same login errors. It fails the same way at the base `45a3201`.

  None of these is in an area this change touches. The final run collected 12,206 tests, and 11,166 passed; every
  test that didn't pass is one of the above.
- **`code-standards risk`**: `normal`, so `vendor-review` wasn't needed.
- **`/code-review` (high)**: four nits.
  - Fixed: `is_a_read`'s and `_read_waits`'s docstrings now name the revert's read.
  - Fixed: the `health_after` docstring is rewrapped.
  - Two are concerns, below.

## Files changed

- Source:
  - `src/sds/watch_and_report/revert_deploy.py` (new)
  - `src/sds/watch_and_report/revert.py`
  - `src/sds/watch_and_report/read_again.py`
  - `src/sds/watch_and_report/health_after.py`
  - `src/sds/watch_and_report/stage.py` (docstring)
  - `src/sds/watch_and_report/__init__.py` (docstring)
  - `src/sds/orchestrator/conveyor.py` (docstrings only)
- New tests:
  - `tests/watch_and_report/test_the_revert_deploy.py`
  - `tests/watch_and_report/test_rule_18.py`
  - `tests/orchestrator/close_waiting/test_the_revert_deploy.py`
- Existing test files I changed, and why:
  - `tests/watch_and_report/conftest.py`. It gains head and deploy replies and answers, `deploy_due`, and
    `revert_read_due`. The station now also answers head reads and secret store deploys. Its existing branches
    keep their behaviour.
  - `tests/orchestrator/watch_and_report/conftest.py`. `Watching` gains `heads`, `deploys`, a secret store station,
    and `asked_of`. Nothing existing changed.
  - `tests/watch_and_report/test_the_revert.py`, `test_rule_9.py`, `test_rule_21.py`, `test_rule_36.py`, and
    `tests/orchestrator/watch_and_report/test_the_revert.py`. These used `RevertWrittenError`, which is gone. Done
    and already there now go on to the head read. I rewrote those cases and extended them to the new path.
  - `tests/watch_and_report/test_rule_25.py` and `test_rule_30.py`. Rule tests for the deploy and the revert's
    reads were added.

## Self-review

- **One home.** Every call goes through the module-level call layer: `head_call`, `deploy_call`, `running_commit`,
  and `landlord_replies.MODULE`. The running-commit read's `Ask` and its strict reader now have one home in
  `read_again`, used by both reads. Nothing is copied from `release/deploy.py`.
- **Errors.** Every ending raises by name. No exception is caught except the head read's `CouldntCheck`, which is
  raised again by name, as `revert.py` does. Nothing branches on exception text.
- **A rerun asks nothing again.** Every call name is fixed, and every value comes from the record, so a rerun after
  any reply gives the next call or the same error.

## Concerns

1. **Ended after the revert is written, before its deploy is asked.** Item 6 covers work ended before the revert is
   written, and a deploy already out. There's a gap between them. The rollback's reply is in, and the head read
   hasn't been placed yet, or its reply is in and the deploy hasn't been placed. If the Warden closes the work
   then, the next step runs the stage with `ended` set, and it never gets to `revert_deploy`. The revert stays on
   the default branch, undeployed, and the line names only the branches. This was already true after #174: the
   rollback was asked again, then the line was given. This change doesn't make it worse, and the handoff doesn't
   name it, so I didn't build anything for it. HQ may want it to be part of D-158, or a note in the ended line.
2. **Unpaced re-reads after the revert's deploy.** As item 4 specifies, another commit gives read N+1 on the next
   step, with no pause between reads. The landlord's deploy runs in the background, so the app may report the
   merged commit for a while. Each step until then adds a numbered read until the time limit raises it. Release's
   own reads and the merged commit's reads 2 and later work the same way, so this is consistent, but a pacing
   rule may be worth deciding.
3. **Where the deploy reply's reading lives.** Turning a deploy reply into started, refused, or couldn't check is
   `deploy_call.read_reply`'s job, and that is one home. Each stage keeps its own adapter of a few lines
   (`_read_deploy`): which reason is the module's own couldn't check, and what started acted on. Release's adapter
   returns `release.asking.ReadReply` and mine returns `watch_and_report.calls.ReadReply`. These are two types,
   so sharing one adapter would mean changing `release/`. I judged this the stated call layer used directly, not a
   copied fact, and didn't stop to ask. HQ may see it differently.
4. **Where I put the tests.** The rule 18 test is in a new `tests/watch_and_report/test_rule_18.py`, because there
   was no existing rule 18 file in that folder. The ended-work deploy test is in `tests/orchestrator/close_waiting/`
   next to its rollback twin, because that folder has the close fixture. Both are under `tests/`, as the stop
   points allow.

## Rules followed

- **5** (the flow runs one way). Nothing here moves the work. Rule 36's conveyor test shows that no `Moved` entry
  comes after the revert path, for every ending.
- **6** (every stage is accounted for). Every ending raises by name, so the work waits at Watch and report under
  its limit. There's no line until the hold exists, and stage accounts are unchanged.
- **21** (never waits silently; a retry is safe):
  - A step run twice gives the same call.
  - After each reply, a rerun gives only the next call or the same error.
  - Couldn't check is asked again up to `TRIES`, then raised.
  - The conveyor test shows the work past its limit is raised as an alert. These are tests in `test_rule_21.py`.
- **25** (a module acts only on what the work names). The deploy has `may_act_on=(member,)` and `may_delete=()`.
  The head read and the running-commit read act on nothing. Any reply that acted on anything other than its answer
  says raises `ActedOnError` (`test_rule_25.py`).
- **30** (outside input is checked). A head reply for another commit, of the wrong shape, or unreadable is refused.
  So is a deploy reply for another app or commit, of the wrong shape, or unreadable, and a revert read for another
  host or path, or unreadable (`test_rule_30.py`). A reply a person gave is refused (rule 16).
- **9** (a breaking change never successfully rolled out). A failed health read never gives a done line, whether
  the revert went live, the head moved, or the deploy was refused (`test_rule_9.py`).
- **10** (two acceptances). Doesn't apply: there's no acceptance at Watch and report.
- **27** (Release puts live the exact candidate Verify checked). Doesn't apply to the revert's deploy, which
  deploys the revert commit the writer made: D-154 names that commit, and it isn't a candidate. The head read
  keeps D-140's guard.
- **36** (a rolled-back change is held). Nothing asks Release or Make again. `test_rule_36.py` checks every ending
  at unit level and on the conveyor: no `Moved` entry, no line. The hold itself isn't built yet, as the handoff
  says (D-156).
- **11** (the record names who acted). Calls and replies go through the conveyor's existing entries. Replies must
  be by the module itself.
- **28** (the record is append only). Nothing edits a row. Each try and each numbered read is a new call.
- **18** (no instance holds the full hosting credential). The deploy goes only to the secret store module's
  landlord ask, and is the only acting call other than GitHub's on the path (`test_rule_18.py`).
- **23** (a secret never appears in a log or the record). The asks hold only the landlord's name for the app, the
  commit, and the host and path the footprint already keeps. Error texts name commits and the `Refusal`'s fixed
  value, never a reply body.
- **35** (the Warden's stop outranks everything). The conveyor's stop check runs before any stage, unchanged.

## Build qualities

1. **One home for each fact.** The running-commit read's ask and reader are shared in `read_again`. The module call
   layer is used directly. See concern 3 about the deploy adapter.
2. **Couldn't check is never fine.** Each call's couldn't check is asked again, then raised by name.
3. **One part, one job.** `revert_deploy.py` is about 180 lines and does one job.
4. **A stated contract.** The stage's calls pass `contract_problems`, as the conveyor tests show.
5. **Tests prove behaviour, and they run.** 59 new tests: unit, rule, and conveyor, including end to end through
   the live error.
6. **Nothing dead stays.** `RevertWrittenError` is removed.
7. **Documents say what the code does.** All the docstrings named in item 7, plus `is_a_read` and the conveyor's
   `_read_waits` and `_ended_read`.
8. **Standards are checked by machine.** `make check`'s checks pass, apart from the host-caused database login
   errors.

## Standards followed

- **Code Brain 5 (never log secrets).** No logging was added. Error texts name only commits, the work, the round,
  and the landlord's `Refusal` value, never a reply body or credential.
- **Code Brain 4 (never swallow an exception).** Every ending raises by name. The only `except` is the head read's
  `CouldntCheck`, which is raised again as `CouldntCheckError` with its fixed reason, as `revert.py` does.
- **Code Brain 3 (structured logs).** No log line was added.
- **The `linting-formatting`, `ci-gate`, and `testing-strategy` roads.** Ruff lint and format and pyright are clean
  through `make check`. No suppression comments were added. Tests prove behaviour, and none is skipped.
