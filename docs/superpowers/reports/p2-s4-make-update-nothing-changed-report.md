Outcome: done

# Report: an install that changes nothing ends the work quietly, or makes it stuck (piece L5b2c3c)

Worker W-570. Branch `hq/p2-s4-make-update-nothing-changed`, from `origin/main` at `bfdd612` (sds #211),
which was still `origin/main` when I merged it before the final push.

## What I built

Each numbered point of the handoff's "What to build" is done as written.

1. **The lock read.** `make/names.py` has a new call, `LOCK` ("the dependency's locked version at the
   head"). It sits in step 2 after `WRITE` and before `REMOVE`. On `RoundWrite.NOTHING_TO_WRITE`, the
   stage (`make/stage.py` `_nothing_changed`, `_locked`) asks `locked_version_call.ask(name, head,
   head)` of the GitHub module's `MODULE`, with `may_act_on=()`, and reads side `[0]` of `read_reply`.
   A couldn't-check side counts as couldn't check, and so does a reply that can't be read, since
   `read_reply` gives couldn't check on both sides for one. Either is asked again under the stage's
   tries by `answered`, and the last try raises `CouldntCheckError`, as every Make call does.
2. **Stuck.** `make/stuck.py` has a new fixed line, `LOCK_STUCK_LINE`: "the install changed nothing,
   and the starting commit's lock file doesn't hold the approved version, so the work is stuck at
   Make". It reuses `STUCK`. Make gives it for `NOT_THERE`, and for any version that isn't exactly
   `dependency.new` by string compare. `READS[LOCK]` is a new reader, `_lock`, so `stuck_line` can
   compose the line again from the record.
3. **Already there.** When the lock holds exactly `new`, Make removes the launch with the same call
   and handling as after `Made`. `_removed` now returns `(what became of the launch, WhyLeft | None)`
   and takes no `Candidate`. Both paths share it, and `_done` folded into `run`. Make then gives back
   `Outcome.NOTHING_NEEDED` with this line: "the install changed nothing, since the dependency was
   already at the approved version at the base <head>, and the launch was removed / already gone /
   left for the landlord's time limit". It carries the new fact, and also `left` when the removal was
   refused or couldn't check in every try.
4. **The fact.** `orchestrator/kind_of_work.py` has `WhyMakeEndsTheWork` (one member,
   `ALREADY_AT_THE_APPROVED_VERSION` = "the dependency was already at the approved version") and
   `WHY_MAKE_ENDS_THE_WORK` ("why Make ends the work", Make, only with `NOTHING_NEEDED`). Both are
   in `KIND_FACTS` and the `FactValue`/`FactValues` unions.
5. **The contract.** `orchestrator/stage_contract.py` `_left_problems` now also accepts `left` with
   Make's `NOTHING_NEEDED`. The error constant is renamed `LEFT_NOT_MAKES_DONE` → `LEFT_NOT_MAKES_LINE`,
   and its text names both outcomes. I also updated the `Returned.left` docstring to say the same.
6. **The end.** `orchestrator/next_move.py` has `AFTER_MAKE` beside the other `AFTER_*` constants.
   Propose's ending (`_why_propose_ends_it`) is generalized into `_ends_it`, driven by one table,
   `_ENDS_WHEN_IT_SAYS_WHY` (Propose → its fact, `AFTER_PROPOSE`; Make → its fact, `AFTER_MAKE`). It
   gives `MoveTo(LAST, round, accounts_for=..., because=why.value)` in any round. The rebuilt-round
   rule and `ALREADY_LIVE` are unchanged, and a Make `NOTHING_NEEDED` without the fact still goes to
   Verify. The module docstring has a new paragraph for this ending.
7. `NothingChangedNotBuiltError` is removed, along with its uses and tests. The docstrings in
   `make/stage.py`, `make/__init__.py`, `make/names.py`, and `make/stuck.py` say what the stage does now.

Small choices I made:
- **Make's quiet line includes the head's commit**, as the done line does with its base. It holds no
  version, dependency name, or reply text.
- **The stuck reader returns the line for any readable answer that isn't couldn't check.** The reader
  can't see the approved version, and Make names the lock read as `stuck_on` only when the answer
  wasn't exactly that version. So any answer the record holds there is the stuck line's case.
- **The lock read's reply is read from the base's side only.** Both sides name the head, and the code
  has a comment saying so.
- **`stage_account.py` is unchanged.** Make's quiet line needed nothing from it.

## Tests and checks run

Tests were written first and committed alone in `05feaa5`. The code followed in `09b416b`.

- New: `tests/make/stage/nothing_changed/test_the_stage.py`. It covers:
  - the lock read's ask, module, and acting on nothing;
  - the removal call;
  - `NOTHING_NEEDED` with the fact, for removed, already gone, refused (`left` REFUSED), and couldn't
    check in all three tries (`left` COULDNT_CHECK), each accepted by `contract_problems`;
  - stuck on the lock read's reply for not there, another version, a `v` prefix, and a build part;
  - the stuck line's words, and `stuck_line` reading it again from the record;
  - couldn't check asked again; an unreadable reply asked again; three tries raising `CouldntCheckError`.
- Replaced: the `NothingChangedNotBuiltError` tests in `made/test_the_stage.py` and `test_rule_23.py`.
  The new `test_rule_23` tests check that no line or fact holds the marker (which is in the
  dependency's name, a couldn't-check reason, and a build part), the dependency's name, or a version:
  for the quiet ending, the stuck line, and the lock read's last error. The rule 23 call-line
  parametrization adds two cases, the lock read and the removal after it.
- `test_rule_25.py` adds the lock read to the acts-on-nothing cases. It also adds a new test: the
  removal after an install that changed nothing deletes only the launch.
- Contract: `tests/orchestrator/launch_left/test_the_contract.py`. `left` with Make's
  `NOTHING_NEEDED` is accepted, and it's still refused at every other stage with `DONE` or
  `NOTHING_NEEDED`, and with every other outcome. A `left` that isn't a `WhyLeft` is refused with
  either outcome. The one assertion I changed, beyond removing the not-built tests, is the
  pre-authorized one: Make's `NOTHING_NEEDED` came out of the "refused" list.
- Fact: `tests/orchestrator/test_why_make_ends_the_work.py`. It checks the name and value, that only
  Make says it, only with `NOTHING_NEEDED`, only once, and only with the contract's value.
- Next move: `tests/orchestrator/test_next_move_after_make.py`. With the fact, Make's
  `NOTHING_NEEDED` goes to Watch and report with Verify and Release accounted for, in rounds 1, 2,
  and 3. With no fact, the fact twice, or Propose's fact, it goes to Verify, in rounds 1 and 2.
- Conveyor: `tests/orchestrator/make_part/test_rule_6.py` runs Make's own stage and Watch and
  report's own stage. When the base's lock holds the approved version:
  - the work finishes, with Make's line and fact;
  - Verify and Release each get "nothing was needed, because the dependency was already at the
    approved version" and never run;
  - Watch and report gives `NOTHING_LINE`, since no round branch was written;
  - there's no `Stopped`, no `Stuck`, no wait, and no alert on any step.

  A refused removal records `LaunchLeft`, and the work still ends. When the base's lock doesn't hold
  it, the work is stuck at Make on the lock read, with an alert.
- Targeted runs while building: `uv run pytest tests/make tests/orchestrator` passed (3,618 passed).
  The 23 errors were the PostgreSQL cases, since no database was set for that run.
- `code-standards risk --repo .`: `normal`, so no vendor review.
- `/code-review` (medium) gave three nits:
  - The `stage.py` docs said "no alert", but a launch left on this path is still raised by the alarm.
    Fixed: the docs now say "no alert about the ending; a launch left is raised by the alarm".
  - The lock read uses one side of the reply. Fixed: a comment now says why.
  - The `conveyor.py` and `entries.py` docstrings say a `LaunchLeft` comes with Make's done line and
    the work goes on to Verify. Not fixed, because those files are outside what I own. See concerns.
- Final `make check`: see "Final check" below.

## Files changed

- `src/sds/make/`: `stage.py`, `names.py`, `stuck.py`, `errors.py`, `__init__.py`
- `src/sds/orchestrator/`: `kind_of_work.py`, `next_move.py`, `stage_contract.py` (the one condition,
  its error text, and the `left` docstring)
- `tests/make/stage/`: `conftest.py`, `made/test_the_stage.py`, `test_rule_23.py`, `test_rule_25.py`,
  `nothing_changed/test_the_stage.py` (new)
- `tests/orchestrator/`: `launch_left/test_the_contract.py`, `make_part/test_rule_6.py` (new),
  `test_why_make_ends_the_work.py` (new), `test_next_move_after_make.py` (new)
- This report.

## Self-review

- Make's stage still has one path per write answer. `_written` gives back the answer for a write
  that holds files or has nothing to write, and anything else is stuck. The quiet ending is one
  function, `_nothing_changed`, and the removal is shared.
- The comparison is `locked.answer != dependency.new`, the same exact string compare Verify uses.
  `None` (not there) never equals a version.
- `_ends_it` replaces Propose's helper. Propose's tests in `tests/orchestrator/test_next_move.py`
  and `tests/orchestrator/propose/fact/` still pass unchanged.
- Nothing matches on exception text. The only caught exception, `CouldntCheckError` in `_removed`,
  keeps its comment.

## Concerns

- **Out-of-date docstrings in files I don't own.** The `conveyor.py` docstrings (about lines 106-110
  and 538-540) and the `LaunchLeft` docstring (`entries.py` about line 507) say a launch left comes
  with Make's done line and the work goes on to Verify. With this piece, it can also come with
  Make's "nothing was needed" line, and the work ends there. The code is right; only those words
  are stale (build quality 7). They need a follow-up by whoever owns those files.
- **A launch left on the quiet path still raises the alarm.** The handoff asked for this
  ("so the conveyor writes `LaunchLeft` and the alarm raises it"). The model's "no alert goes to the
  Warden" is about the ending, and the launch's alert is separate. I worded the docstrings that way.
  HQ should confirm the model means the same.
- **The local database needs a password.** Local `make check` can't run the PostgreSQL half, as
  described under "Final check". CI is the full proof here.

## Rules followed

- **5 (the flow runs one way):** the quiet ending moves forward to Watch and report. Nothing returns
  to Decide.
- **6 (every stage is accounted for):** Make gives its own line. Verify and Release each get a
  "nothing was needed" line that says why, and Watch and report runs and gives its line. The rule 6
  conveyor test proves it.
- **21 (work never waits silently):** each new call is given back until its reply is in. Couldn't
  check is asked again up to the tries, then raises, so the work stays at Make under its time limit.
  The stuck case alerts. Running a step again gives the same call or outcome.
- **25 (a module acts only on what its work names):** the lock read acts on nothing. The removal
  names the launch as what it deletes, and the work names that launch at Make. Both are tested in
  `test_rule_25.py`.
- **30 (everything from outside is checked):** the lock reply is read strictly by
  `locked_version_call.read_reply`. A reply for another name, base, or commit is couldn't check and
  is asked again, as tested. A reply not by the module itself is refused by `answered`.
- **34 (Make can't change what Verify checks):** the lock read only reads. Nothing here touches
  Verify's checks.
- **11 (the record names who acted):** the line and `LaunchLeft` are the instance's, and the
  replies are the module's, all through the existing conveyor paths.
- **28 (SDS only adds to the record):** nothing is edited or removed. The new entries are additions.
- **37 (a model's work has a budget):** doesn't apply. This path calls no model, and the ending
  starts no round.
- **23 (a secret never appears in the record):** the lines, fact, and errors are fixed words plus
  the head's commit. `test_rule_23.py` proves no marker, dependency name, or version reaches them.
- **35 (the Warden's stop outranks everything):** unchanged. The conveyor checks the stop before any
  stage runs.

## Build qualities

1. **One home per fact.** The removal is one function for both paths. The stuck line is one
   constant, used by the stage and by `stuck_line`. Each ending fact appears once, in the
   `_ENDS_WHEN_IT_SAYS_WHY` table.
2. **Couldn't check isn't fine.** A couldn't-check or unreadable lock reply is asked again, then
   raises. It's never taken as the approved version.
3. **Small parts.** The new pieces are `_nothing_changed`, `_locked`, `_lock`, and `_ends_it`, each a
   few lines.
4. **Stated contract.** The new fact goes through `KindFact` and `kind_fact_problems`, and the `left`
   condition through `_left_problems`. Both are tested.
5. **Tests prove behavior.** They cover the stage directly, the contract, the next move, and the
   conveyor end to end with the real Watch and report.
6. **Nothing dead.** `NothingChangedNotBuiltError`, `_done`, and `_why_propose_ends_it` are gone.
7. **Docs say what the code does.** The Make and next-move docstrings are updated. Two stale ones
   outside my files are listed under concerns.
8. **Checked by machine.** `make check` covers it all.

## Standards followed

- **Code Brain 4 (never swallow an exception):** the only catch is `CouldntCheckError` in
  `_removed`. It becomes a named answer (`WhyLeft.COULDNT_CHECK`) with a comment saying why.
  `CouldntCheck` inside `read_reply` is the module's own handling.
- **Code Brain 5 (never echo secrets or bodies):** no line, fact, or error repeats a reply's text.
  The rule 23 tests prove it.
- **Code Brain 3 (structured logs):** no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff check and format are clean.
  `make check` is the gate. Tests came first and are behavioral.
- **Not covered by the handoff's standards:** none of the concerns this change touches.

## Final check

**CI, PR #212, on `30d9b52`** (the branch merged with `origin/main`, which was still `bfdd612`, and
the tree's final code): `make check` passed, ending `all checks: passed`.
- `tests: passed (16244 tests collected, 16244 passed …)`: 16,244, up from 16,177 on #211.
- `recorded failures: 0 failed`.
- `areas: passed (1247 files of code)`.
- `words: passed (1256 files)`.
- `secrets: passed (1488 files, and 3085 versions of files and 244 commits)`.
- `secret files: passed`, `pins: passed`, `exception text: passed (1246 files of Python)`, and lint,
  format, and types passed.

**Locally**, my first full `make check` showed one type error in `tests/make/stage/conftest.py`
(`LOCK_ANSWERS` wasn't typed). It's fixed in `30d9b52`. Every non-database check passed locally.
The database half couldn't run: this machine's PostgreSQL asks for a password over TCP, and
`tests/record/conftest.py` needs a TCP host. The earlier worker on `p2-s4-deploy-call` hit the same
thing. I created `sds_test_hq_w_570` with `createdb`, couldn't log in to it, and dropped it. I didn't
change the server's auth.

Without a database, `pytest` gave 15,083 passed and 1,160 errors, all at PostgreSQL setup. The one
failure, `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, fails because it runs
`make check` itself and hits the same missing database. CI, which has the database, passed all of
them.

I made no throwaway paths that are still around. A log I first wrote to `/tmp` and one under the
worktree are both deleted.
