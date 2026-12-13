Outcome: done

# Report: Make for Update's stage, up to the install's reply (piece L5b2c2b)

Worker W-567. Branch `hq/p2-s4-make-update-to-install`, based on `origin/main` at `483f82a` (sds #208).

## What I built

- `src/sds/make/stage.py`: `MakeStage`, a frozen, `kw_only` dataclass with `stage = Stage.MAKE` and
  `run(given) -> Returned`. It has five fields: `image`, `cpu_millicores`, `memory_mib`,
  `launch_time_limit_s`, and `install_time_limit_s`. `__post_init__` refuses each one with fixed words
  wherever `StartAsk` or `RunAsk` would refuse it. It uses the contract's own `is_a_pinned_image` and
  `check_whole` with the contract's bounds, so the check isn't copied. The chain is:
  1. The head read with no commit (GitHub, `head_call.ask_no_commit`, `read_reply_no_commit`).
  2. The spec form at that head (toolchain, `spec_form_call.ask(name, head)`, `read_reply(text, ask)`).
  3. The start (secret-store). Its `StartAsk` holds the work, the round, `number = retry_count + 1`,
     the image, `given.make_part.repository`, the head, the CPU and memory, and the launch time limit.
     The reply is read with `read_start_reply(text, asked, replied.at)`.
  4. The install (secret-store). Its `RunAsk` holds the launch, `step=1`,
     `npm.install_command(dependency, form)`, and the install time limit. The reply is read with
     `read_run_reply`.

  The dependency comes from `proposed_here(entries, Stage.PROPOSE, PROPOSED_IN).version.dependency`.
- Stuck, on the reply's own call name: the spec form's `NO_MANIFEST` or `REFUSED`; the start's `ENDED`
  or `REFUSED`; the run's `GONE` or `REFUSED`; and `FINISHED` with a non-zero exit code or timed out. The
  six lines are fixed and all end "so the work is stuck at Make". None says the update can't be
  applied.
- `src/sds/make/asking.py`: `Ask` and `answered`. Each reply is read only when it's by the module
  (`this_round.by_the_module`, otherwise `NotByTheModuleError`), and only by the call's own reader. Two
  things count as couldn't check: the module's own couldn't check, and a reply the reader can't read
  (`CouldntCheck` caught, with a comment saying why). Couldn't check is asked again through
  `tried.asked_again(...)` up to `TRIES` tries. After the last try, `CouldntCheckError` is raised.
- `src/sds/make/still_running.py`: `ask_names(name, count)`, the helper only the stage uses. It names a
  running run's asks: the first keeps the name, and later ones are `"<name>, ask <n>"`. Each ask has
  `TRIES` tries of its own, so `RUNNING` never uses up a try.
- `src/sds/make/errors.py`: `CouldntCheckError`, `NotByTheModuleError`, `NotAnUpdateError` (no version,
  or a version with no dependency: Make for a change isn't built), `NoMakePartError`, and
  `RestNotBuiltError` (a finished install with exit code 0).
- `src/sds/orchestrator/this_round.py`: one public function, `retry_count(given)`, which is
  `len(_retries(given))`. It's used only for the launch's number.
- `src/sds/make/__init__.py`: the "Takes in" line (item 8).
- `tests/orchestrator/stuck_at_make/conftest.py`: the docstring line (item 9) now says those tests don't
  run Make's stage. The next line was rewrapped to stay within 100 columns. No assertion changed.

### Small choices the handoff left open

- **The chain's steps.** `CHAIN = ((HEAD, SPEC_FORM), (START, INSTALL and each of its asks))`.
  - A retry that names the spec form, or the head read, reads the head again. The same commit gives
    the same refusal, so a retry only helps once the head has moved. This applies D-141: Make rebuilds
    on the new commit.
  - A retry that names the start, the install, or any ask of the install starts a new launch at the head
    already read (D-158: the kept replies stand).
  - The start sits in the same step as every install name, so every retry renames it. The record only
    lets a retry name a stuck entry or a reply at Make, and every call Make makes is in `CHAIN`, so
    every retry matches a step. So the start's name changes exactly when `retry_count` changes, and the
    launch's number and its call name always agree.
  - To make that hold, the install's step lists one ask name more than this round has replies. That
    lets `chain_after_retries` match a retry that names a running ask such as `"<install>, ask 3"`, or a
    try of one.
- **What a call may act on.** The two reads may act on nothing. The start and the install may act on
  the work's member (`part.member.name`). The conveyor already refuses a reply that acted on more than
  its call names (`reply_problem`). The handoff names no per-answer `acted_on` contract for the launch
  replies, so the stage doesn't add one. See Concerns.
- **A reply the reader can't read is couldn't check for every call, not just the head read.** The
  start's and the run's readers already return couldn't check for a malformed reply, so the spec form
  matches them and the head read. Release, by contrast, raises at once on a malformed write reply.
- **The error type for "waiting".** The conveyor doesn't treat any error type as waiting. Every raise
  from a stage becomes `StageRaisedError`, the step adds nothing, and the work stays at Make until its
  time limit raises it (`conveyor._as_the_stage`). So Make has its own `CouldntCheckError` in
  `make/errors.py`, as Watch and report has its own in `watch_and_report/calls.py`. It imports nothing
  from `release/` and changes no file outside this handoff. I read this as the case the handoff
  allowed, not its stop point. See Concerns.

## Tests and checks

Tests were committed before the code (`b88e4fc`, then `759e11c`). A third commit (`d3ceb2b`) rewords
one test's file path: `make check`'s words check refused it. Typing fixes to the tests went in
with the code commit, along with one test I removed. That test wrongly assumed a start's reply names
the commit; the contract names a launch by work, round, and number only.

The new tests are under `tests/make/stage/`:

- `test_the_stage.py`: each call in order, with its ask's exact shape, module, `may_act_on`, and
  `may_delete`; the spec form and the launch at the head read; the install keeping each spec form; the
  same given giving the same call; each named refusal; each field refusal; and the raise for a finished
  install.
- `stuck/test_the_stage.py`: each stuck case and its `stuck_on`, including a later try and a later ask
  of a running run.
- `asking_again/test_asking_again.py`: each call's couldn't check, and a reply that can't be read,
  asked again with the same ask up to 3 tries and then raised. Also: `RUNNING` asked again under a new
  name and never a try, each ask having its own tries, and a later `FINISHED` being read.
- `retried/test_the_stage.py`: a retry of the install, or of any try or ask of it, starts launch 2 at
  the same head under fresh names. A retry of the spec form or the head read reads the head again. A
  second retry starts launch 3. The public count ignores a retry that names a stop. That case is shown
  at Watch and report, since at Make `Retried` refuses a stop's name.
- `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py`: see Rules followed.
- `test_on_the_conveyor.py`: the stage runs through the conveyor. The calls go out in order, each to
  its module, and each is answered through its contract. A finished install raises and adds nothing.
  A failed install adds one `Stuck` by the instance, and the contract checks (`_stuck_problems`) accept
  it. A head read that couldn't check in any try raises. The Warden's retry starts launch 2.

Runs:

- `uv run pytest tests/make tests/orchestrator`: 3,446 passed.
- `pyright` on the changed files: 0 errors. `ruff check` and `ruff format`: clean.
- `code-standards risk --repo .`: **normal**, so `vendor-review` wasn't needed.
- `/code-review` (medium) found three nits and no correctness bugs. See Self-review.
- **Final `make check`, on `6b1d195`.** This was after merging `origin/main`, which was already in
  the branch, so the merge changed nothing. `SDS_TEST_DATABASE` named `sds_test_hq_w_567`. The run
  exited 0 and ended `all checks: passed`:
  - lint, format, types: passed (1229 Python files);
  - **tests: passed (16011 tests collected, 16011 passed)**;
  - `recorded failures: 0 failed`;
  - `areas: passed (1230 files of code)`;
  - `words: passed (1239 files)`;
  - `secrets: passed (1468 files, and 3021 versions of files and 240 commits)`;
  - secret files, pins, exception text: passed.

  After that run, only this report changed: the results were added in a docs-only commit.
- **CI on PR #209** (run 49068073106): `make check` passed in 12m11s. From the log:
  - `tests: passed (16011 tests collected, 16011 passed …)`;
  - `recorded failures: 0 failed`;
  - `areas: passed (1230 files of code)`;
  - `words: passed (1239 files)`;
  - `secrets: passed (1468 files, and 3022 versions of files and 242 commits)`;
  - `all checks: passed`.

## Files changed

- New: `src/sds/make/stage.py`, `src/sds/make/asking.py`, `src/sds/make/still_running.py`,
  `src/sds/make/errors.py`; `tests/make/stage/` (conftest, `test_the_stage.py`, `test_on_the_conveyor.py`,
  `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py`, `stuck/`, `asking_again/`,
  `retried/`).
- Changed: `src/sds/make/__init__.py` (item 8), `src/sds/orchestrator/this_round.py` (`retry_count` only),
  `tests/orchestrator/stuck_at_make/conftest.py` (item 9's docstring only).

## Self-review

`/code-review` gave three nits. I left all three as they are:

1. **The install limit isn't checked against the launch limit.** Only the contract's own checks are
   asked for, so I didn't add one. It's worth considering when L7 makes these settings.
2. **`next()` with no default in `_installed`.** `_chain` in the same module guarantees an unanswered
   ask name, and both docstrings state that.
3. **One `CouldntCheckError` for both a malformed reply and the module's own couldn't check.** The
   handoff asks for exactly that. The error's reason names the call, and the record keeps each reply.

I checked the following myself:

- No line or error repeats a reply, the dependency, its versions, the repository, or the output. The
  rule 23 tests use markers in each.
- Every comparison of an answer uses `is`.
- No suppression comments were added.
- The words check passes.

## Concerns

- **The handoff's description of the waiting error.** The handoff describes "the error type the
  conveyor treats as waiting" and tells me to stop if Make can't use Release's type without importing
  from `release/`. Make can't use it without that import, but no error type is treated specially:
  every stage raise is `StageRaisedError`. So I gave Make its own type, following Watch and report's
  precedent. If HQ wanted a shared type, the right home is outside this handoff's files, for example
  in `orchestrator/`.
- **Duplication.** `make/asking.py` repeats the shape of `release/asking.py` and
  `watch_and_report/calls.py` (build quality 1). A shared helper would need changes to files this
  handoff doesn't own. It's a candidate for a later consolidation piece.
- **Per-answer `acted_on` for the launch replies isn't stated anywhere.** The conveyor's check is the
  only one: a reply acts on nothing beyond the call's `may_act_on`.
- **Two quirks of the readers' contracts, both by design.**
  - A start's reply names a launch by work, round, and number, not by commit.
  - The run's reply doesn't echo the command. The module that answers is the one that compares it.
- **Test database.** Local PostgreSQL refuses password-less TCP, and I used no credential. Instead I
  ran a throwaway trust-auth cluster under the worktree, on port 55467, with `SDS_TEST_DATABASE`
  naming `sds_test_hq_w_567`. I stopped it and deleted it when I finished, and it was never committed.
  - I first put the cluster at `.tmp-pg/`. There, `make check`'s tree walk read its files: the areas,
    words, and secrets checks failed on them.
  - I moved it under `.superpowers/`, which is gitignored and skipped by the tree walk.
  - Future workers should put a local cluster there, or anywhere the walk skips.
- **Standards.** The handoff's section covers the concerns this change touches. Nothing was left
  uncovered.

## Rules followed

- **5 (the flow runs one way):** The stage gives back a call, stuck, or a raise. It never names
  another stage or moves work. `Returned` carries no stage.
- **6 (every stage is accounted for):** Make's line isn't written in this piece. Work that's stuck
  goes to the Warden through the conveyor's `Stuck`, and the next piece (L5b2c3) writes the done line.
  The conveyor test shows no Make line is written while the work is stuck.
- **11 (the record names who acted):** The conveyor records each call by the instance and each reply
  by the module, and `Stuck` by the instance (`test_on_the_conveyor.py`). A reply by anyone but the
  module is refused (`test_rule_30.py::test_rule_30_a_reply_not_by_the_module_is_refused`).
- **21 (work never waits silently; a retry is safe):** `test_rule_21.py` shows three things. The same
  given gives the same call. A last try's couldn't check raises each time with no call. A run still
  running is asked again on the conveyor and raised past Make's limit. The `asking_again/` tests show
  each call's tries, and the `retried/` tests show that a retry renames its calls.
- **23 (a secret never appears in a log or the record):** `test_rule_23.py`. No stuck line, call line,
  refusal, or error holds the marker in the dependency's name, the repository, a reply, or the install's
  output, or the dependency's versions.
- **25 (a module acts only on what the work names):** `test_rule_25.py`. Each call's `may_act_on` is
  within `given.named()`, and `may_delete` is empty. Nothing is deleted.
- **28 (SDS only ever adds to the record):** Each try and each ask has its own call name, so every
  reply is kept and none is replaced. On the conveyor, a raise adds nothing
  (`Making.raised` asserts the record is unchanged). No rule test was written for it, since this piece
  adds no write path.
- **30 (everything from outside is checked before use):** `test_rule_30.py` shows these cases:
  - Replies of other shapes, for every call.
  - A head reply in the commit shape, and one with a head that isn't a commit.
  - A spec form reply for another commit or another dependency.
  - A start reply about another launch number, and one read at its recorded time when expired.
  - A run reply about another launch.
  - A reply not by the module.
- **34 (Make can't change what Verify checks):** Doesn't apply. No model runs a command here. The one
  command is `npm.install_command`'s fixed argument list.
- **35 (the Warden's stop outranks everything):** Doesn't apply. The conveyor's stop is untouched,
  and the stage runs only when the conveyor runs it.
- **37 (a model's work has a budget):** Doesn't apply. No model is called.

## Build qualities

1. **One home for each fact:** The landlord's bounds and the image check come from `landlord_launch`.
   The install command comes from `npm`. The call names and lines are constants in one place. The
   duplicated asking pattern is noted under Concerns.
2. **Couldn't check is never "fine":** It's asked again, then raised. It's never read as an answer.
3. **One part, one job:** `stage.py` holds the chain, `asking.py` the ask-and-read, `still_running.py`
   the running asks' names, and `errors.py` the raises.
4. **A stated contract that's checked:** Each reply goes through its module's strict reader. The
   conveyor's contract checks run on the stage's returns in `test_on_the_conveyor.py`.
5. **Tests prove behaviour, and they run:** 196 tests in `tests/make/` run in the suite.
6. **Nothing dead stays:** `RestNotBuiltError` is the named placeholder the handoff asks for, and L5b2c3
   replaces it.
7. **Documents say what the code does:** The module docstrings, `make/__init__.py`, and the
   `stuck_at_make` conftest line are updated.
8. **Checked by a machine:** `make check` runs it all.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** Each caught `CouldntCheck` becomes couldn't
  check, which is asked again and then raised. Each catch has a comment saying why (`_read_head`,
  `_read_form`).
- **Code Brain 5 (never log or echo secrets or request bodies):** No line, refusal, or error repeats a
  reply's text or the install's output, as `test_rule_23.py` shows.
- **Code Brain 3 (structured JSON logs):** No log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff and Pyright are clean, and
  `make check` is the gate. Tests were written first, and they test behaviour through the stage and
  the conveyor.
