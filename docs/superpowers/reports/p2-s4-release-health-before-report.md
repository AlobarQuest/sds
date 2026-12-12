Outcome: done

# Report: Release reads the app's health address before it merges (D-154, piece 2)

Branch `hq/p2-s4-release-health-before`, from `origin/main` at `5b4e8f3`. `origin/main` hadn't moved
when I merged it before the final push.

## What I built

1. **The conveyor gives Release the footprint part on every step** (`orchestrator/conveyor.py`
   `_needs_the_release_part`). At Release it reads the part for any work whose first entry names its
   member. Work with no first entry reads no part, because Release's own stage refuses that work by
   name (`NO_MEMBER`) and the reader's member check needs the entry. I updated `NO_RELEASE_PARTS`,
   the conveyor's docstring, the `Orchestrator` docstring, and `stage_contract.Given`'s docstring so
   they say what the code does. Nothing that reads the part after the merge changed.
2. **Release asks the health read before the write** (new `release/health_before.py`, called from
   `ReleaseStage.run`). When the write has no reply yet at the current naming, the stage needs the
   part:
   - If no part is given, it raises `NoReleasePartError`. Its message no longer says "after the
     merge".
   - `DoesntDeploy` gives `None`, and the write goes out exactly as before.
   - `Deploys` asks the health module for `health_host` and `health_path`, under
     `after_retries(given, HEALTH)`.

   Passed and failed both go on to the write, and a failed read adds no line or fact. Couldn't check
   is asked again under `this_round.TRIES`. After the last try, Release raises `CouldntCheckError`
   with `HEALTH_TRIES_USED`, `of=HEALTH_WHAT`. A person's reply, an unreadable reply, and an acted-on
   reply raise `NotByTheModuleError`, `CouldntCheckError`, and `ActedOnError`, as the other calls'
   replies do.

   **Once per naming:** once the write has a reply at this naming, the read isn't asked again. The
   conveyor runs the stage only when no call is out, so a write that has been asked always has a
   reply when the stage runs. After the Warden's retry, the names take the suffix, so the read is
   asked again before the renamed write.
3. **The asking pattern has one home.** `_Ask`, `_ReadReply`, and `_asked` moved out of `deploy.py`
   into the new `release/asking.py`, as `Ask`, `ReadReply`, and `asked`. Both `deploy.py` and
   `health_before.py` use them; nothing is copied.
4. **One home for "the app was failing before the merge"** (new `release/failing_before.py`,
   `failing_before_the_merge(entries, work, round) -> bool | None`). It reads the record alone:
   - It takes the round's Release entries in the record's order.
   - It finds the first module reply that is the write landing: the call's module is GitHub, its ask
     reads with `put_call.asked`, and its reply reads strictly with `put_call.read_reply` as done or
     already there.
   - It takes the latest health call placed before that write's `Called`, and re-reads that call's
     reply strictly with `health.asked` and `read_reply`, as `stage_account._reported` does.

   It gives `True` for failed by the module itself, `False` for passed, and `None` otherwise. A later
   "already there" after a retry never moves the read that counts. Its docstring says that Watch and
   report's health read, a later piece, reads it.
5. **Docstrings** now say what the code does: `release/__init__.py`, `stage.py`, `deploy.py` (a
   retry asks the health read and the write first again), `modules/health/__init__.py`,
   `modules/health/reader.py`, and `modules/__init__.py`. The last one now lists the health read in
   its Takes in and Gives out, because it lists the module calls and the health read was missing.

## Tests and checks run

- New tests in `tests/release/health_before/` (52 tests):
  - `test_the_stage.py`: the first step gives the health call and never the write. Passed or failed
    gives the write. A failed read adds no line or fact. Couldn't check is asked again under the next
    try's name, and after the last try raises with this read's names. A person's reply, an
    unreadable reply, and an acted-on reply each raise. A write asked again doesn't repeat the read.
    After the Warden's retry the read comes before the renamed write. `DoesntDeploy` gives the write
    first.
  - `test_failing_before.py`: `True` (after done and after already there), `False`, and `None` for
    each of these cases: no write, a write that couldn't check, a refused write, no health read, a
    read with no reply, a person's reply, an unreadable reply, another host, and the module's couldn't
    check. Also another round, the last try counting, the retry case (the read before the write that
    merged counts), a read after the merge had already landed never counting, another module's reply
    never being `True`, and a person's reply to the write not being a merge.
  - `test_on_the_conveyor.py`: the part is given before the merge and the health call is placed
    first. A failed read goes on to the write and the done line, and the reader then gives `True`.
    An app that doesn't deploy places the write first.
  - Rule tests: `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_27.py`, and
    `test_rule_30.py`.
- Existing end-to-end tests pass with the health call ahead of the write:
  `tests/release/after_the_merge/deploys/test_on_the_conveyor.py` and `test_rule_21.py`, which run
  the whole deploy path on the conveyor; `tests/release/asking_again/test_on_the_conveyor.py`; and
  `tests/release/not_deployed/` (its replay runs only once the write has a reply, so it never reaches
  the health read).
- **Collected count:** 11,836 = 11,784 at the base + 52 new tests. No existing test was added or
  removed.
- `make check` with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_526`:
  - ruff, types (pyright, 0 errors), areas, words, secrets, secret files, pins, exception text, and
    recorded failures all pass.
  - `tests` fails locally on the record tests that log in as their own roles, with `fe_sendauth: no
    password supplied`. That's this host's `pg_hba` (it trusts only `devon` over TCP), as the
    handoff says, and CI is the proof for those. They are under `tests/record/` (the PostgreSQL
    record and the conveyor on the record), `tests/instance/web/` (client paths, Warden's paths,
    `test_health.py`), `tests/change_manager/`, and
    `tests/orchestrator/cancel/test_with_the_login_checker.py`.
  - Every non-database test passes. The last run's output is in the PR's CI.
- `code-standards risk --repo .`: **normal**, so `vendor-review` wasn't needed.
- `/code-review` (medium): three findings. The important one is a design question I've put under
  concerns; the two nits are also covered there.

## Files changed

Source:
- `src/sds/release/asking.py` (new: `Ask`, `ReadReply`, `asked`, moved from `deploy.py`)
- `src/sds/release/health_before.py` (new)
- `src/sds/release/failing_before.py` (new)
- `src/sds/release/deploy.py` (uses `asking`; docstring)
- `src/sds/release/stage.py` (the health read before the write; `_the_part`; docstring)
- `src/sds/release/__init__.py` (docstring)
- `src/sds/orchestrator/conveyor.py` (item 1: `_needs_the_release_part`, `NO_RELEASE_PARTS`,
  docstrings; it no longer imports `merged_in_this_round`)
- `src/sds/orchestrator/stage_contract.py` (item 1: `Given.release_part` docstring)
- `src/sds/modules/health/__init__.py`, `src/sds/modules/health/reader.py`, and
  `src/sds/modules/__init__.py` (docstrings only)

New tests: `tests/release/health_before/` (`conftest.py`, `test_the_stage.py`,
`test_failing_before.py`, `test_on_the_conveyor.py`, `test_rule_21.py`, `test_rule_23.py`,
`test_rule_25.py`, `test_rule_27.py`, `test_rule_30.py`).

Existing test files I changed, and why:
- **Shared fixtures:**
  - `tests/release/conftest.py`: `given_on` and `AtRelease` pass a `DoesntDeploy` part by default,
    so the stage, which now needs the part before the merge, behaves as before. `reading_flow()` is
    a flow whose footprint reader gives that part. `to_the_reply` steps through every call before
    the write's reply.
  - `tests/release/after_the_merge/conftest.py`: `THE_MEMBER` now comes from the shared conftest, and
    a health station answers passed, so an app that deploys reaches the write.
  - `tests/release/retried/conftest.py`, `tests/instance/stuck/test_on_the_conveyor.py`, and
    `tests/orchestrator/waiting/test_on_release.py`: these pass `reading_flow()` in place of
    `Flow()`.
- **Tests whose case was "no reader or no part after the merge"** now take the reader away, or give
  no part, once the write's reply is in. Each still proves what it proved, at the point it was about:
  `tests/release/test_rule_21.py`, `test_rule_23.py`, `test_the_write_reply.py`,
  `asking_again/test_asking_again.py`, `asking_again/test_on_the_conveyor.py`,
  `retried/test_the_conveyor.py`, and `after_the_merge/test_what_release_gives_out.py`
  (`test_no_part_passed_in_raises_by_name`).
- **Call-name lists** now include the health read's name ahead of the write's:
  `tests/release/after_the_merge/deploys/test_on_the_conveyor.py` (two tests) and
  `tests/release/after_the_merge/deploys/test_rule_21.py` (two tests).
- **Tests whose premise item 1 reverses.** These said the footprint isn't read before the merge; each
  now asserts the new reads and keeps its count:
  - `tests/release/after_the_merge/test_on_the_conveyor.py`: read counts. Three tests were renamed:
    `..._reads_the_part_then_waits_with_no_read`, `..._reads_the_part_and_gives_the_failed_line`, and
    `test_a_persons_reply_raises_as_the_stages_raise`.
  - `tests/release/after_the_merge/test_what_release_gives_out.py`: the "no reply yet" case moved out
    of `test_the_part_changes_no_earlier_case` into
    `test_with_no_reply_yet_only_an_app_that_deploys_is_read_before_the_write`. It is still two cases
    for two parts, so the count is still 8.
  - `tests/orchestrator/watch_and_report/test_the_release_part.py`: the `never_asked` reader is joined
    once the work reaches Watch and report, since Release now reads the part.
  - `tests/orchestrator/release_part/test_before_the_merge.py`: the docstring and one test name now
    say why no part is read there (the shared flow has no first entry).

Report: `docs/superpowers/reports/p2-s4-release-health-before-report.md`.

## Self-review

- `failing_before_the_merge` judges "the write that merged" by reading each write reply strictly
  against its own call's ask. It doesn't replay the stage the way `not_deployed` does, because it
  takes no `Place` and has to read the record alone. The first landed reply in record order is the
  merge. An "already there" after a retry is the same merge answered again, so it never moves the
  read that counts.
- A refusal that isn't a merge (a GitHub refusal, or a moved branch) is passed over, so the reader
  gives `None`.
- `health_before` compares the health reply's `reason` with `health.COULDNT_READ`, the same way
  `deploy.py` compares the deploy and running-commit reasons. That's a typed field of a
  `HealthAnswer`, not an exception's text, and the exception-text check passes.
- No test is skipped or marked, and nothing was added to `recorded_failures.toml`.

## Concerns

1. **A retry after a merge that already landed asks the health read again** (`/code-review`,
   important). The handoff asks for this ("the read is asked again before that write (the app may
   have changed)"), so I built it as written. Here is the consequence for HQ to weigh. The merge
   lands, then the deploy is refused or the head moved, and the Warden retries. If the app doesn't
   answer at that point (the health module's couldn't check, not a status), the read's three tries
   run out and Release raises `CouldntCheckError` before it reaches the write's "already there" and
   the deploy. The work waits at Release and is alerted past its limit (D-145), and a further retry
   asks again with fresh tries. A status other than 200, such as a 503, is failed, and that goes on.
   `failing_before_the_merge` never counts this post-merge read. If HQ wants it, one change would
   skip the read once any write in the round has landed; that is a later piece's decision.
2. **The part is read before the stage's own refusals** (`/code-review`, nit). On a Release step,
   the conveyor reads the footprint before the stage runs. So for work that isn't accepted or isn't
   releasable, a reader that raises or isn't joined gives the refused step ("the footprint Release
   part couldn't be read: …") in place of the stage's `NotAcceptedError` or `NotReleasableError`.
   This is what "give it on every Release step" calls for, and either way the work waits under
   Release's limit.
3. **Once per naming is read from replies** (`/code-review`, nit). The stage treats the write as
   asked when a try has a reply. On the conveyor, a call out with no reply never reaches the stage,
   which only runs once every call is answered, so the two are the same there. A hand-built record
   with a write `Called` and no reply would re-read the health reply; that's harmless, and only
   raises if the stored health reply is itself unreadable.
4. **Standards:** the task touched no concern outside the handoff's Standards section.

## Rules followed

- **5 (the flow runs one way):** acceptance still gates Release first (`_check_accepted` runs before
  the health read), and a failed read adds no line, so it never sends the work back.
- **6 (every stage is accounted for):** Release still gives its done, failed, or stuck line as
  before, and the failed read is kept in the record as its call and reply.
- **21 (work never waits silently; a step can run twice):** the health read's couldn't check is
  asked again under `TRIES` and then raises by name, so the work waits at Release under its time
  limit and is alerted past it. A step run twice gives the same call, and the reader run twice gives
  the same answer (`test_rule_21.py`).
- **25 (a module acts only on what its piece of work names):** the health call goes to the health
  module, its ask holds the footprint's health host and path alone, and `may_act_on=()`,
  `may_delete=()`. A reply that acted on anything raises `ActedOnError` (`test_rule_25.py`).
- **30 (everything from outside is checked before it's used):** the reply is read strictly against
  the asked host and path. Another host or path, another shape, or an unknown answer is couldn't
  check, raised by name, and the reader gives `None` for it (`test_rule_30.py`).
- **9 (a change that breaks the app never successfully rolled out):** this piece only records whether
  the app was failing before the merge, in one place, for the rollback decision a later piece makes.
  Nothing rolls back here.
- **10 (two acceptances):** unchanged; the health read comes after Release's acceptance check.
- **27 (Release puts live the exact candidate Verify checked):** the write after the read still puts
  this round's candidate at Verify's base, whatever the read answered (`test_rule_27.py`).
- **36 (a rolled-back change is held):** not touched; there's no rollback or hold in this piece.
- **11 (the record names who acted):** the health call is kept by the instance, and its reply is
  read only when a module gave it (`by_the_module`); a person's reply is refused.
- **28 (SDS only adds to the record):** the read adds a `Called` and `Replied` through the conveyor;
  nothing is edited, and the reader only reads.
- **18 (no instance holds the full hosting credential):** the health read carries no credential.
- **23 (a secret never appears in a log or the record):** the ask holds only the address, and no
  error holds the reply's text (`test_rule_23.py`). A couldn't check's reason is the call module's
  fixed words.
- **35 (the Warden's stop outranks everything):** unchanged; the conveyor checks the stop before
  any stage runs.

## Build qualities

1. **Every fact has one home:** the asking pattern lives in `release/asking.py` and isn't copied.
   "Was failing before the merge" lives in `release/failing_before.py`.
2. **"Couldn't check" is never "fine":** the read's couldn't check never goes on to the write. The
   reader gives `None`, never `False`, for every case it can't judge.
3. **One part does one job:** `health_before.py` (63 lines) and `failing_before.py` (96 lines) each
   do one thing, and `stage.py` gains three lines in `run`.
4. **Parts talk through a stated contract:** `Given.release_part` is documented as given on every
   Release step, and `contract_problems` still checks every call.
5. **Tests prove behavior, and they run:** 52 new tests, and the existing end-to-end tests still pass
   with the read ahead of the write.
6. **Nothing dead stays:** the moved helpers left `deploy.py`, the conveyor's
   `merged_in_this_round` import went, and the docstrings that said "nothing calls it yet" or
   "nothing reads it before the merge" were rewritten.
7. **A document says what the code does:** the conveyor, `stage_contract`, `stage`, `deploy`, the
   `release` package, the health module, and the modules package docstrings were updated, and so
   was the `test_before_the_merge.py` docstring.
8. **A standard that matters is checked by a machine:** the rule tests and `make check` (ruff,
   pyright, exception-text, and words) cover the change.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** the health call carries no credential. No reply body
  is kept beyond the module's own `Replied`, and errors name fixed reasons, never the reply's text
  (`test_rule_23.py`).
- **Code Brain 4 (never silently swallow an exception):** the last try's couldn't check raises
  `CouldntCheckError` by name. `failing_before` catches only `ValueError` and `CouldntCheck` from the
  strict reads, and each catch is commented as answered by `None` or passed over (not a merge). The
  catch is no broader than the existing Release calls'.
- **Code Brain 3 (structured logs):** no log line was added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** ruff and pyright are clean,
  `make check` is the gate, and the new tests are behavior tests through the stage, the record, and
  the conveyor.

## Fix round 1

Branch `hq/p2-s4-release-health-before-fix-1`, fast-forwarded to #170's head `626bde3`; PR #172
replaces #170. Before the last push, I merged `origin/main`, which had moved to `6523b41` (#171).

**The cause.** HQ's reading holds. `_needs_the_release_part` now needs the part on every Release
step of work whose first entry names its member. Three fixtures run `tests/orchestrator/conftest.py`'s
plain `Flow`, which joins no Release part reader, on work whose first entry (`tests/decide/conftest.py`
`requested`) names `member-1`. So the conveyor refused the work at the first Release step with
`NO_RELEASE_PARTS`, before the client's acceptance was asked or round 2's Verify line was read.
- `tests/decide/conftest.py` `flow` is used by `test_finished_work_is_refused`. Run in memory, the
  flow stopped `REFUSED` at Release in round 1 with `NO_RELEASE_PARTS`, not `FINISHED`.
- `tests/instance/web/client_paths/conftest.py` `make_flow` is used by the read route's
  `test_whether_it_may_be_accepted.py`. On the plain `Flow`, four of its five setups (from
  `tests/release/acceptance/conftest.py` `CASES` and `scripted_rebuild`) failed when run in memory,
  and the fifth, `REBUILT_CHANGE_UNSAID`, was refused for the wrong reason: `NO_RELEASE_PARTS` at
  Release in round 1, not the model's refusal at Verify in round 2. On the reading flow, all five
  reach the state each test expects.
- `tests/record/reading/conftest.py` `make_flow` is used by
  `tests/record/reading/test_read_the_record.py::test_a_finished_work_is_given_and_cant_be_answered`.
  That test was an eighth failure on #170's CI run (11,828 of 11,836 passed, so eight failed), and it
  isn't on HQ's list of seven. On the plain `Flow` the work stopped `REFUSED` at Release; on the
  reading flow it is `FINISHED`. I missed it at first because it's a PostgreSQL test that logs in as
  its own role, so it fails locally with `fe_sendauth` anyway. CI's first run on #172 showed it, and
  the second commit fixes it.
- `test_the_clean_tree_is_passed` failed only because the nested run failed.

`tests/release/acceptance/` itself passed: its flow adds no first entry, so the conveyor needed no
part there.

**The fix.** Each of the three fixtures now builds its flow with `tests/release/conftest.py`
`reading_flow()`. That flow has a footprint reader that gives `member-1`'s part, an app that doesn't
deploy, as the other Release fixtures already do. Nothing under `src/` changed, no assertion
changed, and neither `word_exceptions.toml` nor `recorded_failures.toml` changed.

**Files changed:**
- `tests/decide/conftest.py`: the `flow` fixture and the module docstring.
- `tests/instance/web/client_paths/conftest.py`: `make_flow` and its docstring. Its `flow` fixture
  is left alone, because it runs only to Decide.
- `tests/record/reading/conftest.py`: `make_flow` and the module docstring.

**Commits:** `290dafc` (Decide's and the read route's fixtures), `7f0c33f` (this report), `7036e6c`
(the record read's fixture), `79e3e75` (the merge of `origin/main`), and the report commit after it.

**Checks:**
- Locally against PostgreSQL, `test_finished_work_is_refused` passes. The read route's six tests and
  the record read's test log in as their own roles, so they fail locally with `fe_sendauth`. I
  checked each one's flow setup in memory, as above, and CI is the proof for them.
- Local `make check` (at `290dafc`) with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_528`:
  - lint, format, types, areas, words, secrets, secret files, pins, and exception text all pass, and
    `recorded failures: 0 failed`.
  - `tests`: 11,836 collected and 10,796 passed. Of the 1,040 failures, 1,037 fail with
    `fe_sendauth`. Two are in `tests/instance/web/test_health.py`: they read the database as the
    `running` role, so the app answers couldn't check where the test expects not ready. The last is
    `test_the_clean_tree_is_passed`, through the nested run. All are the host's `pg_hba`, the same
    set the original report lists.
- CI on `79e3e75` ([run 48918138316](https://github.com/AlobarQuest/sds/actions/runs/48918138316)):
  `tests: passed (12064 tests collected, 12064 passed)`, `recorded failures: 0 failed`, and
  `all checks: passed`. 12,064 is `main`'s 12,012 after #171 (11,784 + 228) plus this branch's 52 new
  tests; this round added no test.
- `code-standards risk --repo .`: **normal**.

Rules followed, Build qualities, and Standards followed are unchanged: this round touched only how
three fixtures join the conveyor.
