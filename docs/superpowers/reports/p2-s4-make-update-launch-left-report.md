Outcome: done

# Report: a launch left after the round's commit is written goes on with an alert (D-165 A; piece L5b2c3b)

Worker W-569. Branch `hq/p2-s4-make-update-launch-left`, based on `origin/main` at `62d1b74` (#210).
`origin/main` hadn't moved when I merged it before the push.

## What I built

- **The entry.** `LaunchLeft` in `orchestrator/entries.py` records that the launch was left for the
  landlord's time limit. It holds `why: WhyLeft`, either `REFUSED` ("refused") or `COULDNT_CHECK`
  ("couldn't check"). SDS picks those words from the landlord's answer and never uses the reply's
  text. The entry is taken only at Make. Its key has no name, so a round holds one, and a different
  `why` in the same round is a conflict. `said` gives the stage, the round, and why, in SDS's own
  words, from the one `BECAUSE` map.
  - **Actor:** by the instance (`ActorKind.INSTANCE`). The record's actor rules give a stage's own
    entries to the instance: `StageLine` and `Stuck` are `{INSTANCE}`. `Made` is the module's only
    because the module's reply is the candidate. HQ confirmed this choice.
  - **Body:** `{"why": <value>}` (`record/bodies.py`), read back with `WhyLeft(...)`. Words that
    aren't one of the two make the row unreadable.
  - **No table version.** No kind has one: `record/table.py` says adding a kind rewrites no row, and
    an empty version would be dead code. The handoff was wrong here (HQ answer 1, item 2).
- **The stage.** In `make/stage.py` `_removed`, `REFUSED` or a `CouldntCheckError` after `TRIES` now
  gives `Returned(DONE, …, left=WhyLeft.…)`. The done line names the candidate's commit and base and
  says "the launch was left for the landlord's time limit". `REMOVED` and `ALREADY_GONE` are as
  built. `LaunchLeftNotBuiltError` is removed from `make/errors.py`.
- **The contract.** `Returned.left: WhyLeft | None`. `_left_problems` refuses it with any outcome or
  stage but Make's done line (`LEFT_NOT_MAKES_DONE`), and refuses anything that isn't a `WhyLeft`
  (`LEFT_NOT_A_WHY`). The rest of `contract_problems` is unchanged; I only moved it into
  `_outcome_problems`.
- **The conveyor.** Given `left`, `_keep_what_it_gave_back` adds the `LaunchLeft` by the instance
  through `record.add` (the record's one path, via `_keep`), then Make's line. A step run again after
  the entry adds only the line. The step is `RAN`; the next step moves the work to Verify, as after
  any done line. The work isn't stopped and doesn't wait.
- **The place.** `Place.launches_left` holds the work's `LaunchLeft` entries in round order, wherever
  the work stands now. It's the one home the alarm reads.
- **The alarm.** It has a new condition, `Condition.LAUNCH_LEFT` ("a launch was left").
  - `raised` adds one `Raised` for each entry in `Place.launches_left`. It reads that from the
    record, not from the step's kind, and the time limit doesn't gate it.
  - `count` is the round, so `AlertSetup.key(work, condition, count)` keys the alert by work,
    condition (which fixes the stage, Make), and round. That uses the alarm's existing key with no
    new storage (HQ answer 1, item 3). `AlertSetup`'s docstring now says what `count` means for each
    condition.
  - Title: `Launch left at Make: <work>, round <n>`. Message:
    `<work> left a launch at Make, round <n>, for the landlord's time limit, which removes it: <its removal was refused | its removal couldn't be checked in any try>.`
- **Docstrings.** `make/stage.py`, `make/__init__.py`, the conveyor's module docstring, `Returned`,
  `Place`, and the alarm's module docstring say what now happens.

### Scope amendments from HQ (2026-12-13)

1. One sample `LaunchLeft` (at Make, by the instance) in `every_kind` in `src/sds/record/samples.py`.
   `tests/record/test_rows.py` requires every kind to have a sample.
2. No table version (above).
3. `Raised.count` is the round for the new condition, `AlertSetup.key`'s parameters are unchanged,
   and `AlertSetup`'s docstring says what `count` means for each condition.
4. `WhyLeft` is added to the enumeration tuple of `FIXED` in `tests/record/test_rule_23.py`, with its
   import. The row's body holds `WhyLeft`'s value, as `CameToTheWarden`'s holds `CaseForTheWarden`'s
   (#46). That's one name and one import line, and no assertion changed.

## Tests, written before the code (`c017248`, before `d4f33da`)

- **`tests/make/stage/made/test_the_stage.py`:**
  - `REFUSED`, and `COULDNT_CHECK` in each of the 3 tries, each give the done line with `left` set,
    and pass the contract.
  - `REMOVED` and `ALREADY_GONE` give `left is None`.
  - The two tests that expected `LaunchLeftNotBuiltError` now assert the new behavior.
- **`tests/make/stage/test_rule_23.py`:** the refused done line, and the line and `left` after three
  couldn't-checks whose replies hold the marker, hold no marker or dependency. The test of the
  not-built error now covers `NothingChangedNotBuiltError` alone.
- **`tests/make/stage/test_on_the_conveyor.py`:** the real stage on the conveyor. A refused removal
  adds a `LaunchLeft` by the instance and the done line, the step isn't an alert, and the work moves
  to Verify and Verify runs.
- **`tests/orchestrator/make_part/test_rule_11.py`:** a scripted Make in `MakingFlow` gives the done
  line with each `why`. The record gets the `LaunchLeft` by the instance, the work reaches Verify's
  next step, a repeated run adds it once, and a done line with nothing left adds none.
- **`tests/orchestrator/launch_left/test_the_contract.py`:** `left` is allowed with Make's done line.
  It's refused at every other stage, with every other outcome (`NOTHING_NEEDED`, `FAILED`, `CALL`,
  `STUCK`, `HELD`, `MADE`), and when it isn't a `WhyLeft`.
- **`tests/orchestrator/launch_left/test_the_place.py`:** `launches_left` is empty with none, is
  still said at Verify, and gives one per round in order.
- **`tests/record/launch_left/`:**
  - Kept and read back on PostgreSQL and in memory; the body and the empty name; words that aren't
    a `WhyLeft` make the row unreadable.
  - Refused at every stage but Make and for a `why` that isn't one; the samples hold one.
  - `test_rule_11.py`: only the instance writes one.
  - `test_rule_28.py`: a repeat adds nothing, a different one in a round is a conflict, each round
    has its own, and the database refuses `UPDATE` and `DELETE`.
- **`tests/instance/launch_left/test_the_alarm.py`:**
  - Raised from the record while the work is at Verify with a `RAN` step, for each `why`, with the
    exact title, message and key (`…:launch_left:r1`).
  - Raised with no step and before any limit.
  - Two passes send the same alert and the one key.
  - Two rounds give two alerts, `r1` and `r2`.
  - No launch left raises nothing.
  - A record that fails on the alarm's read of launches left gives couldn't check, and sends nothing
    (build quality 2).
- **`tests/orchestrator/test_rule_11.py`:** the count went from 21 to 22 (pre-authorized).

## Checks run

- `ruff check` and `ruff format`: clean.
- Pyright on `src` and `tests`: one error in a new test (an optional `.left` read), fixed with an
  `assert`.
- Words and areas checks on the tree: no problems.
- `code-standards risk --repo .`: **normal**, so no vendor review was needed.
- **The four touched areas, locally** (`tests/make`, `tests/orchestrator`, `tests/instance`,
  `tests/record`): 4,934 passed. Every failure and error but one was this host's
  `fe_sendauth: no password supplied`: `pg_hba` admits only the `devon` role over TCP, so the record
  tests' own logins fail, as earlier workers reported. The one other failure was the record's rule 23
  `FIXED` set, fixed under amendment 4.
- `/code-review` (medium) on `origin/main...HEAD` gave five findings.
  1. **"A launch-left alert never stops firing"** (marked important): left as built, and raised under
     concerns. The alarm re-sends every condition it finds on each pass, under the same key, and
     alert-hub counts that as a repeat. Held work does the same. The handoff keeps "how alerts are
     set up" out of this piece.
  2. **Three record reads per work per pass** (nit): left. `past_limit` and the step's condition
     already read separately. Any read that fails gives the work couldn't check, which is the
     alarm's existing catch.
  3. **`REMOVED[...]` could raise `KeyError`** (nit): it can't. `answered` never returns a couldn't
     check (its reader maps it to None), and `REFUSED` is handled just above. `Remove` has exactly
     these four members.
  4. **A rerun conflicts on a different `why`** (nit): it can't. The stage is a function of the
     record, so a rerun on the same replies gives the same `why`, and an entry's `at` isn't part of
     its equality.
  5. **`_done` has no docstring** (nit): fixed in `4174a3c`.
- Final `make check`: see "Final check" below.

## Final check

- **CI on PR #211**, run 49081201211, `make check`: **pass**, on `78d16b0` (the report commit; the
  code is unchanged since). From its log:
  - `tests: passed (16177 tests collected, 16177 passed)`: 16,177 collected, against 16,109 on
    #210's head (+68).
  - `recorded failures: 0 failed`
  - `areas: passed (1243 files of code)`
  - `words: passed (1252 files)`
  - `secrets: passed (1483 files, and 3067 versions of files and 244 commits)`
  - `all checks: passed`
- **Local `make check` on `78d16b0`:** `all checks: failed: tests`. Every other line passed:
  - `recorded failures: 0 failed`
  - `areas: passed (1243 files of code)`
  - `words: passed (1252 files)`
  - `secrets: passed (1483 files, and 3067 versions of files and 243 commits)`
  - secret files, pins, and exception text: passed

  The test failures shown are this host's `fe_sendauth` login error (see Checks run). I deleted the
  local log before reading its count line, so the collected count above is CI's.
- The test database `sds_test_hq_w_569` is dropped.

## Files changed

- `src/sds/make/stage.py`, `src/sds/make/errors.py`, `src/sds/make/__init__.py`
- `src/sds/orchestrator/entries.py`, `stage_contract.py`, `conveyor.py`, `place.py`
- `src/sds/record/bodies.py`, `src/sds/record/samples.py` (amendment 1)
- `src/sds/instance/alarm.py`
- Tests:
  - changed: `tests/make/stage/made/test_the_stage.py`, `tests/make/stage/test_rule_23.py`,
    `tests/make/stage/test_on_the_conveyor.py`, `tests/orchestrator/test_rule_11.py` (21 to 22),
    `tests/record/test_rule_23.py` (amendment 4)
  - new: `tests/orchestrator/make_part/test_rule_11.py`,
    `tests/orchestrator/launch_left/test_the_contract.py`,
    `tests/orchestrator/launch_left/test_the_place.py`, `tests/record/launch_left/` (`conftest.py`,
    `test_launch_left.py`, `test_rule_11.py`, `test_rule_28.py`),
    `tests/instance/launch_left/test_the_alarm.py`

## Self-review

- **One home for each fact:** why lives in the entry; the words for why live in `BECAUSE`; what's
  left lives in `Place.launches_left`; the meaning of `count` lives in `AlertSetup`'s docstring.
- **Safe to run again:** the conveyor writes the entry before the line, so a step run again repeats
  the entry and adds the line.
- **What text gets out:** nothing from a reply reaches a line, an entry, or an alert. Only `WhyLeft`'s
  fixed words, the work id, the stage, and the round do.
- **Clean-up:** no suppression comments were added, and the dead error is removed.

## Concerns

1. **The alert is re-sent on every pass and never resolved.** For one work, stage and round the key
   stays the same, so alert-hub keeps one alert and counts repeats. But nothing sends `resolved`
   once the landlord's time limit has removed the launch, and the alarm keeps raising it for as long
   as its caller names the work, even after the work finishes. That's how held work behaves too.
   When it stops is part of "how alerts are set up", which the handoff leaves to L7. It should be
   settled there, for example by raising only until the launch's time limit has passed, or by
   resolving it.
2. **Couldn't check on one read hides the other alerts.** The alarm reads the record more than once
   for each work. If one read fails, the work's only answer is couldn't check, and any alert already
   built for it that pass isn't sent. This is the alarm's existing behavior; this piece adds one
   more read.
3. **PostgreSQL tests can't log in on this host.** They only run in CI (see Checks run).

## Rules followed

- **5. The flow runs one way:** a launch left moves the work forward to Verify and returns nothing
  to an earlier stage.
- **6. Every stage is accounted for:** Make still gets its done line. It names the candidate and
  says the launch was left.
- **21. Work never waits silently:** the work isn't stopped or waiting. The left launch is raised to
  the Warden from the record on every pass, whatever the step, and running a step again repeats
  the entry.
- **25. A module acts only on what its work names:** the removal still names the launch as what it
  may delete. Nothing new acts.
- **30. Everything from outside is checked:** the removal's reply is read strictly by its reader, and
  only the checked answer picks `why`. Couldn't check after `TRIES` is its own answer.
- **34. Make can't change what Verify checks:** nothing here touches Verify's checks.
- **11. The record names who acted:** `LaunchLeft` is by the instance only, enforced by `by_whom`,
  and tested in the record and on the conveyor. The count went from 21 to 22.
- **28. SDS only ever adds to the record:** a new kind, added and never changed. A repeat adds
  nothing, a different one is a conflict, and the database refuses `UPDATE` and `DELETE` (tested).
- **37. A model's work has a budget:** not touched. No model is called.
- **19. A member's app can't reach its instance:** not touched.
- **23. A secret never appears in the record or a log:** no reply text reaches a line, the entry, or
  an alert. Tested with the marker in the replies.
- **26. Each part has only the access it needs:** the alarm only reads the record, and the stage
  only reads what it's given.
- **14, 15, 33. Instance sameness, creation, and pinning:** not touched. There's no setting and no
  new dependency.
- **35. The Warden's stop outranks everything:** the conveyor's stop check runs before any step, as
  before.

## Build qualities

1. **One home for each fact:** `Place.launches_left` is the one read; the words live in
   `WhyLeft`/`BECAUSE`; `count`'s meaning lives in `AlertSetup`.
2. **Couldn't check is never fine:** a record that can't be read gives couldn't check (tested), and
   a removal that couldn't check is said as such, never as removed.
3. **One part, one job:** the contract check, the conveyor write, the place read and the alarm
   condition are each a small function.
4. **A stated contract, checked:** `Returned.left` is checked by `_left_problems` and tested against
   every other outcome and stage.
5. **Tests prove behavior, and they run:** stage, conveyor (real and scripted), contract, place,
   record and alarm.
6. **Nothing dead stays:** `LaunchLeftNotBuiltError` is removed, and no empty migration was added.
7. **Documents say what the code does:** every docstring that described the old raise is updated.
8. **A standard is checked by a machine:** the contract check and the record's `by_whom` and stage
   checks enforce the new rules.

## Standards followed

- **Code Brain 4 (never swallow an exception):** the caught `CouldntCheckError` becomes the named
  answer `WhyLeft.COULDNT_CHECK`, with a comment saying why. The alarm's existing catch-and-name
  covers the new read.
- **Code Brain 5 (never log or echo secrets):** no line, entry or alert repeats a reply's text.
- **Code Brain 3 (structured logs):** no log line was added.
- **Linting and formatting, CI gate, testing strategy:** ruff and pyright are clean, tests are
  committed before the code, and `make check` is the gate.
- Not covered by the Standards section: none found.
