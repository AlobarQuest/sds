Outcome: done

# Report: p2-s4-make-update-after-install (W-568, piece L5b2c3a)

Branch `hq/p2-s4-make-update-after-install`, based on `origin/main` at `c693157` (#209). `origin/main`
had nothing new when I merged before the final push.

## What I built

- **Make after the install (`make/stage.py`).** An install that finishes with exit code 0 now goes
  on through these calls:
  1. The close of the launch's network, asked of the secret store module.
  2. The round's write, asked of the GitHub module with `RoundAsk(work, round, launch, base=<the head
     Make read>, message="SDS's update for <work>, round <round>")`. The message is fixed words, the
     work, and the round, nothing else.
  3. On `WRITTEN` or `ALREADY_THERE`, the stage gives back `Returned(Outcome.MADE, ...,
     made=Making(reply=<the write's reply's call name>, candidate=Candidate(commit, base=head)))`.
  4. On the next run, with the round's candidate in the record, the launch's removal, asked of the
     secret store module.
  5. Then `Outcome.DONE` with `Make made the candidate <commit>, on the base <head>, and the launch
     was removed` (or `was already gone`). That's the outcome Verify's and Release's done lines use.
- **Call names (`make/names.py`, new).** Each call has a fixed name, and `in_round(given)` gives the
  names each call has in this round. They come from `this_round.chain_after_retries` in two steps:
  (head, spec form) and (start, install asks, close, write asks, remove). So a Warden's retry of the
  start, the install, the close, or the write starts a new launch, with the launch number and the
  start's name moving together, as #209 set.
- **Asked again while running (`make/still_running.py`).** `latest(...)`, shared by the install and
  the write, asks again under a name that counts the asks, and the ask isn't a try.
- **Stuck lines (`make/stuck.py`, new).** This module is the one home for which answers make the work
  stuck, and the line for each:
  - New lines: close `GONE` and write `GONE` give `the launch was gone before the round's commit was
    written`; write `REFUSED` gives `the round's write was refused`; write `UNWRITABLE` gives `the
    launch's files couldn't be written as a commit`. Close `REFUSED` gives the existing `the landlord
    refused the launch`.
  - `stuck_line(given, stuck_on)` reads the line again for the close account. It reads the stuck
    call's kept ask and its reply strictly.
- **Not-built errors (`make/errors.py`).** `NothingChangedNotBuiltError` is raised on
  `NOTHING_TO_WRITE`. `LaunchLeftNotBuiltError` is raised when the remove answers `REFUSED`, or
  couldn't check in all `TRIES` tries. `RestNotBuiltError` is removed.
- **Couldn't check.** At the close and at the write, couldn't check is asked again up to `TRIES`
  tries through `asking.answered`, then raises `CouldntCheckError`. A write reply that `read_reply`
  can't read (`CouldntCheck`) is caught with a comment and goes the same way.
- **The remove (HQ's answer B).**
  - The remove's call has `may_act_on=(member, launch)` and `may_delete=(launch,)`.
  - `Ask` gained a `may_delete` field.
  - `Given.named()` now also names, at Make only, the launches this round's starts gave
    (`Given.launches`). It reads only the work's own `Called` and `Replied` entries at Make in the
    current round. The call must be to the secret store module and its kept ask must be a start's.
    The reply must be the module's own, read strictly against that ask at the time it was recorded.
    Only the checked launch name is kept.
  - Importing `identity_and_secrets.launch_call` into `stage_contract` made no import cycle.
- **The close account (`orchestrator/stage_account.py`).** At Make, for work that's stuck there, the
  account reads `<what was made>; <the stuck line>`. Otherwise it's unchanged, and its docstring line
  for Make says so.
  - **Small choice, which HQ accepted:** when the stuck call can't be placed or read again, the
    account says `SDS couldn't read again why the work is stuck at Make` instead of raising. So the
    Warden's close of stuck work is never refused for it, and it's never a guess (build quality 2).
- **Docstrings:**
  - `make/__init__.py` now covers `MADE` and the removal.
  - Item 7 now names stuck at Make in these docstrings:
    - `retry_the_work.py`, the opening paragraph and the round line.
    - `close_the_work.py`, the opening paragraph.
    - `record/errors.py`, `RefusedRetriedError`.
    - `wardens_paths.py`, `/closes` and `/retries`. These are module docstring text and aren't
      served to a person.

## Tests and checks run

- Tests were committed before the code they guard:
  - `f40487c` and `c649337` (tests), then `c82d445` (code).
  - `52218dd` (tests for HQ's answer B), then `7d7ed20` (code).
  - `3afd7fb` came from a review finding.
- New and changed tests:
  - `tests/make/stage/made/test_the_stage.py`: each new call's exact ask; `MADE` on `WRITTEN` and on
    `ALREADY_THERE`, which passes `contract_problems`; the remove, then done, on `REMOVED` and on
    `ALREADY_GONE`; both not-built errors.
  - `stuck/`: each new stuck case and its `stuck_on`.
  - `asking_again/`: close and write couldn't check, asked again to three tries and then waiting; a
    running write asked under counting names, never using a try.
  - `retried/`: a retry of the close or the write, or of a write's ask, gives a new launch and fresh
    names through to the write.
  - `test_rule_21/23/25/30` extended for each new call.
  - `test_on_the_conveyor.py`: a work from the install to Make's done line, with `Made` by the GitHub
    station's module actor, then Verify's step.
  - `tests/orchestrator/closed_entry_text/test_stuck_at_make.py`: the stuck account on the conveyor,
    after a retry, and the couldn't-say case.
  - `tests/orchestrator/launches_named/test_rule_25.py`: the launch is named at Make for this round's
    start. It isn't named at another stage, round, or work, nor from an unreadable reply, a start
    that gave no launch, a person's reply, or a reply to a call that isn't a start.
- The pre-authorized changes were used: the two `RestNotBuiltError` tests now assert the new
  behaviour. No other existing assertion changed. In `AtMake.reply`, the test fixture's
  call-and-reply builder, `ask` and `module` are now optional; the defaults are unchanged.
- Pyright on `src`, `tests/make` and `tests/orchestrator`: 0 errors. Ruff check and format pass.
- `code-standards risk`: **normal**, so I didn't run `vendor-review`.
- `/code-review` (medium) on `origin/main...HEAD` gave four findings:
  - A start reply that the reader rejects could raise out of `named()`. **Fixed** in `3afd7fb`.
  - A launch from an earlier try isn't removed after a retry. Out of scope by the handoff: "removing
    a launch when the work is stuck (the landlord's time limit removes it, D-163)".
  - `stuck_line` catches only `ValueError` and `CouldntCheck`. I checked that every reader raises
    only those two types, so I made no change.
  - The ask-name count uses all of the round's replies. That's #209's existing design, unchanged.
- **Local `make check`** (`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_568`):
  - The first run, on the report's commit, found two of my mistakes. The words check refused
    "package" in a test path, so the path is now `<marker>/app/menu.json` (`84e8ac5`). The
    whole-copy run's lint found an import grouping in `tests/make/stage/stuck/test_the_stage.py`
    (`d0dc776`).
  - After those fixes, lint, format, and types pass, including in the copy run. Areas, words,
    secrets, secret files, pins, and exception text pass. Recorded failures: 0 failed.
  - Only `tests` fails locally: 16,109 collected, 14,957 passed. The failing tests aren't counted
    out one by one; every failure I looked at was the PostgreSQL login refusal
    (`fe_sendauth: no password supplied`, concern 1). `tests/make`, `tests/orchestrator/launches_named`,
    and `tests/orchestrator/closed_entry_text` pass when run on their own.
- **Final `make check` in CI** on PR #210, commit `d0dc776` (run 49073408741): `all checks: passed`.
  It gives `tests: passed (16109 tests collected, 16109 passed`, `recorded failures: 0 failed`,
  `areas: passed (1235 files of code)`, `words: passed (1244 files)`, and
  `secrets: passed (1475 files, and 3052 versions of files and 247 commits)`. That's 16,109 tests,
  up from 16,011 on #209's head.

## Files changed

- Code:
  - `src/sds/make/`: `__init__.py`, `asking.py`, `errors.py`, `names.py` (new), `stage.py`,
    `still_running.py`, `stuck.py` (new).
  - `src/sds/orchestrator/stage_account.py` and `src/sds/orchestrator/stage_contract.py` (HQ's
    amendment: `Given.named()`, its docstring, and `launches`).
  - Docstrings only: `src/sds/orchestrator/retry_the_work.py`, `close_the_work.py`,
    `src/sds/record/errors.py`, `src/sds/instance/web/wardens_paths.py`.
- Tests: `tests/make/stage/` (conftest, made/, stuck/, asking_again/, retried/, rule tests,
  conveyor), `tests/orchestrator/closed_entry_text/test_stuck_at_make.py`, and
  `tests/orchestrator/launches_named/test_rule_25.py`.
- I didn't need to change `tests/orchestrator/make_part/conftest.py`. I extended the shared `Making`
  stations in `tests/make/stage/conftest.py` instead.

## Self-review

- Every stuck line, the done line, and the commit message are fixed words. Only the work, the round,
  and checked 40-hex commits are filled in. Tests show that no marker put in the dependency, the
  repository, a reply, a path, or the install's output reaches any of them.
- Each stuck line has one home (`stuck.py`), shared by the stage and the account.
- The close and the remove asks have the same JSON shape. The stage and `stuck_line` tell them apart
  by call name, through `names.in_round`, never by parsing. `Given.launches` takes only a start's ask
  shape.
- A start's reply is read at its recorded time everywhere: in the stage, in `stuck_line`, and in
  `Given.launches`.

## Concerns

1. **Local PostgreSQL record tests can't run on this machine.** The server asks for a password over
   TCP, and the record tests need a host. The same gap is in earlier reports. CI is the proof for
   those tests.
2. **A launch started before a Warden's retry isn't removed.** Only the landlord's time limit removes
   it (D-163). That's by the handoff, but every retry at Make leaves one launch until its limit.
3. **Two close and remove asks in one round** look alike apart from their names. A later station
   that tells them apart by shape would need the name too. The test station in
   `tests/make/stage/conftest.py` uses the name.

## Rules followed

- **5 (the flow runs one way):** Make gives back `MADE`, then done. Nothing returns to an earlier
  stage. The conveyor test runs from Make on to Verify.
- **6 (every stage is accounted for):** Make's done line names the candidate and the removal. Work
  stuck at Make and then closed gets an account with the stuck line (`test_stuck_at_make.py`).
- **21 (work never waits silently):**
  - Couldn't check is asked again to `TRIES`, then raises and waits at Make under its time limit.
  - A running write is asked again under new names until Make's limit raises it.
  - The same given gives the same call (`test_rule_21.py`, `asking_again/`).
- **25 (a module acts only on what its piece of work names):**
  - Every call's `may_act_on` is within `given.named()`.
  - The remove names the launch in `may_delete`, and the work names that launch at Make
    (`tests/make/stage/test_rule_25.py`, `tests/orchestrator/launches_named/test_rule_25.py`).
- **30 (everything from outside is checked):**
  - Each new reply is read strictly by its own reader, and malformed or wrong-launch, base, branch,
    or commit replies are couldn't check (`test_rule_30.py`).
  - A reply not by the module is refused.
  - `Given.launches` reads only module replies, strictly.
- **34 (Make can't change what Verify checks):** doesn't apply. No model runs a command here, and the
  install command and the checks are unchanged.
- **11 (the record names who acted):** the conveyor records `Made` by the GitHub module's actor
  (`test_on_the_conveyor.py`), and the done line is by the instance.
- **28 (SDS only adds to the record):** each ask again is a new call name. Nothing is edited or
  removed in the record.
- **37 (a model's budget):** doesn't apply. No model is called.
- **23 (a secret goes only from the store to its user):** no line, error, account, or commit message
  holds a reply's text, the install's output, or a path (`test_rule_23.py`, `test_stuck_at_make.py`).
- **35 (the Warden's stop outranks everything):** doesn't apply. The conveyor's stop is untouched.

## Build qualities

1. **One home for each fact:** the call names are in `make/names.py`, and the stuck answers and lines
   are in `make/stuck.py`.
2. **Couldn't check is never "fine":** the close account says SDS couldn't read again why the work is
   stuck, and couldn't check is never read as a launch or a line.
3. **One part, one job:** the stage, the names, the stuck lines, and asking while running are each a
   small module.
4. **A stated contract, checked:** `MADE` and done pass `contract_problems`, and `may_delete` passes
   the contract's check.
5. **Tests prove behaviour, and they run:** see above.
6. **Nothing dead stays:** `RestNotBuiltError` is removed, and the stage's old `_chain` and
   `_after_the_install` are gone.
7. **Documents say what the code does:** the module docstrings for the stage, `make/__init__.py`, the
   account, `Given.named()`, and the item 7 docstrings are updated.
8. **Machine-checked standards:** ruff, pyright, and `make check`.

## Standards followed

- **Code Brain 4 (never swallow an exception):**
  - Each caught `CouldntCheck` and `ValueError` has a comment, and becomes a named answer: asked
    again, couldn't say, or no launch.
  - The remove's `CouldntCheckError` becomes `LaunchLeftNotBuiltError`.
- **Code Brain 5 (never echo secrets or bodies):** no line, refusal, error, or commit message repeats
  a reply's text or the install's output.
- **Code Brain 3 (structured logs):** no log line was added.
- **Linting, CI gate, testing strategy:** ruff, pyright, and `make check`. Tests were committed
  before code.
