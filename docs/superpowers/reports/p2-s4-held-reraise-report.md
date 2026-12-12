Outcome: done

# Report: held work is raised to the Warden again after a set time (step 4; D-156, rule 21; piece H4c)

Worker W-539. Branch `hq/p2-s4-held-reraise`, base `84814bc`, with `origin/main` (`0204383`, #181) merged.

## What I built

1. **The setting.** `src/sds/instance/held_reraise.py` declares `RAISE_HELD_AGAIN_AFTER`
   (`raise_held_again_after`), a `WholeNumber` in seconds: lowest 60, highest 2,592,000 (30 days,
   `THIRTY_DAYS`), zero not allowed, no default. It's registered in `THE_INSTANCES_SETTINGS`, after
   `WAIT`, and the module docstring says what's in the tuple now. HQ's calls, within the model: it has
   no default because no setting has one yet (a defaults mechanism is its own piece); zero is refused
   because rule 21 says a held change never waits silently, and a zero period has no meaning.
   `check_period` gives the period as a `timedelta`, or raises a `ValueError` naming the setting. It's
   modelled on `wait.py`'s `check_wait`, without the `assert` that `wait.py` uses for narrowing.
2. **The count.** `periods_held(held_at, now, every)` gives `max((now - held_at) // every, 0)`. It's
   the one home of that sum.
3. **The alarm.** `Alarm(orchestrator, sender, setup, held_every)` takes the setting's value and
   checks it with `check_period` when built. Nothing in `src/` builds an `Alarm` today; only tests
   do. So the caller gives the period, and the caller is meant to read it with
   `settings.value_of(RAISE_HELD_AGAIN_AFTER)`.
   - For `HELD` only, `_held` gives a `Raised` whose new `count` field is `periods_held` measured from
     `place.held.at`, the current round's `Held`. `_send` passes it to
     `AlertSetup.key(work, condition, count)`.
   - Every other condition passes `count=None`. The `AlertSetup` docstring and the module docstring
     now say what the key holds.
   - The alarm still only reads, and adds nothing to the record.
4. **The sender (scope widened by HQ, option B).** A key may end in one raised-again segment,
   `:r<n>`, where n is a whole number from 1 with no leading zero.
   - The first raise carries no segment, and the count starts at zero. So a count of 0 means the key
     as before: `r0` is never written, and it's refused.
   - `raised_again(key, count)` in `alert.py` is the one home of the segment's shape. A count of 0 or
     None leaves the key as it is.
   - `_check_fields` strips one valid final segment, then refuses any remaining `:r<digit>` segment by
     name ("raised-again segment"). That covers a leading zero, `r0`, a segment that isn't last, two
     segments, and letters or other characters after the digits.
   - It then runs the time-or-counter check on the rest of the key, so a time or a counter anywhere
     else is still refused. The whole key is still held to `KEY`'s 200 characters.
   - The docstring says that the same condition has the same key except for this segment, and why
     (rule 21).

Nothing else changes. After a lift, the conveyor gives no held step, so the re-raise ends by itself.
A later round's hold counts from its own `Held`.

## Scope

- **Widened by HQ's answer to my question (option B):** `src/sds/modules/alert_hub/alert.py`, and the
  tests that hold its key check: `tests/modules/alert_hub/test_rule_30.py`, the new
  `tests/modules/alert_hub/test_raised_again.py`, and `tests/instance/test_rule_21.py`. Source: HQ's
  answer, which said "B. Your touch list widens to src/sds/modules/alert_hub/alert.py and the tests
  that hold its key check … a key may end in one re-raise segment ':r<n>' …". The question asked
  about a conflict: alert-hub's sender refuses any key with a run of four digits, so a count of 1000
  or more would be refused, which is about 16.7 hours into a hold at the 60-second lowest.
- Also touched, as the handoff allows:
  - `src/sds/instance/held_reraise.py` (new), `the_instances_settings.py`, and `alarm.py`.
  - Tests under `tests/instance/`: the `Setup` doubles in `conftest.py`, `test_alarm.py`, and
    `test_rule_21.py`; `stuck/test_on_the_conveyor.py`, for the new `Alarm` argument; and
    `start/conftest.py` and `start/test_the_instances_settings.py`, for the new setting.
- None of W-538's files are touched.
- HQ's renamed copy of my question (`…-question-answered.md`) appeared in the worktree and was swept
  into my first commit. I removed it before pushing, as the handoff says no question file goes in the
  PR. The answer is quoted above.

## Tests and checks

Each rule's test was written before its code.

- **The sender's segment** (`test_rule_30.py`), run at the base: 8 failed on behavior. A key ending
  `:r1001` or `:r43200` was refused as a counter, and the malformed forms were sent or refused for
  the wrong reason. All pass after the change.
- **The alarm's tests and the setting's tests** failed at the base on import (`raised_again`,
  `held_reraise`) and on `Alarm`'s missing argument. The alarm code exists, but its new behavior
  can't be reached without the new argument, so the first failure at the base is a signature or
  import error, not a behavior one. The behavior is held by the tests listed below, which pass.

Tests by rule:

- **Rule 21** (`tests/instance/held/test_rule_21.py`):
  - The same key within a period: at the hold, at half a period, and a second before one period.
  - A new key at one period (`:r1`) and at two (`:r2`).
  - A re-raised alert has the same title and message, saying it's held.
  - A pass run twice in one period sends identical alerts.
  - A hold of 1001 periods is still sent (`:r1001`).
  - A second round counts from its own `Held`.
  - The record is unchanged after three passes.
  - Only the held alert is raised again; `past_limit`'s key is unchanged.
- **Rule 21, after a lift** (`tests/instance/held/test_on_the_conveyor.py`): on the conveyor with
  Watch and report's real hold, the Warden lifts through `lift_the_hold`. The next steps aren't held,
  and no held alert is sent, even a period later.
- **Rule 20** (`tests/instance/start/held/test_rule_20.py`): the setting missing, `0`, `59`, `-60`,
  above 30 days, `60.5`, or a string refuses at start, naming the setting. `60` and `2592000` read.
- **Rule 32**:
  - `tests/instance/start/held/test_rule_32.py`: the declared range is the code's (60 to 30 days, no
    zero). `check_period` takes in-range values and refuses out-of-range or wrongly typed ones by
    name. A value that can't be read (`[60]`, `true`, `"sixty"`, `{}`) refuses.
  - `tests/instance/held/test_rule_32.py`: the alarm refuses a period the setting doesn't allow,
    naming it. At each end, 60 and 30 days, it raises held work again after exactly one period.
- **Rule 35** (`tests/instance/held/test_rule_35.py`): with the Warden's stop on at every stage, held
  work is still raised, and raised again after a period. The alarm never reads the stop (a read
  count of 0).
- **The count** (`tests/instance/held/test_the_count.py`): 0 at the hold, 0 just before one period, 1
  at one period exactly, 2 at two and a half periods, and 0 for a `Held` after `now`.
- **`raised_again`** (`tests/modules/alert_hub/test_raised_again.py`): 0 or None leaves the key as it
  is; a count adds `:r<n>`; a negative count, a bool, or a float is refused.

Checks run:

- `uv run pytest tests/instance tests/modules` without a database: everything that doesn't need one
  passes.
- The database-backed tests, with `SDS_TEST_DATABASE` pointed at `sds_test_hq_w_539`, run over
  `tests/instance tests/watch_and_report tests/orchestrator tests/modules`: 6092 passed, 4 failed, 444
  errors. At the base `84814bc`, the same run gave 4 failed and 444 errors.
  - All 444 errors are `fe_sendauth: no password supplied`: the record tests that log in as their own
    roles, which this host's `pg_hba` refuses. They're the record-role fixtures under
    `tests/instance/web/...`, `tests/orchestrator/held_updates/...`, and others. CI is the proof for
    those.
  - The 4 failures are in `tests/instance/web/test_health.py` (`couldn't check` in place of
    `not ready`), which reads the migrations through a role login. They're the same at the base.
  - No fixture-shadowing setup error appeared.
- `make check`: see the final result below.
- `code-standards risk --repo .`: **normal**, so no vendor review is needed.
- `/code-review` (medium): five findings. I fixed one, the `assert` used for narrowing in
  `check_period`. The others are under concerns, or were rejected: the `round` parameter name is the
  name every entry uses for that field, and Ruff passes.

## Files changed

- `src/sds/instance/held_reraise.py` (new)
- `src/sds/instance/the_instances_settings.py`
- `src/sds/instance/alarm.py`
- `src/sds/modules/alert_hub/alert.py`
- `tests/instance/conftest.py`
- `tests/instance/test_alarm.py`
- `tests/instance/test_rule_21.py`
- `tests/instance/stuck/test_on_the_conveyor.py`
- `tests/instance/held/conftest.py`
- `tests/instance/held/test_on_the_conveyor.py`
- `tests/instance/held/test_rule_21.py`
- `tests/instance/held/test_rule_32.py` (new)
- `tests/instance/held/test_rule_35.py` (new)
- `tests/instance/held/test_the_count.py` (new)
- `tests/instance/start/conftest.py`
- `tests/instance/start/test_the_instances_settings.py`
- `tests/instance/start/held/test_rule_20.py` (new)
- `tests/instance/start/held/test_rule_32.py` (new)
- `tests/modules/alert_hub/test_rule_30.py`
- `tests/modules/alert_hub/test_raised_again.py` (new)
- this report

## Self-review

- The held branch returns its own `Raised`, built in `_held`, so the count is computed where the
  `Held` entry is already in hand. There's no second read of the record and no `assert`.
- The segment's shape lives in one place (`alert.py`): `raised_again` writes it, and `_check_fields`
  reads it. The test `Setup` builds keys through `raised_again`, so the alarm's tests and the
  sender's check agree.
- The count comes from the record's `Held.at` and the pass's `now`, never from a clock the alarm
  reads, so a pass run again at the same `now` is identical (rule 21's retry safety).

## Concerns

1. **Earlier held alerts aren't resolved** (from `/code-review`). Each period sends a new key, so
   `held`, `held:r1`, … stay firing in alert-hub after a lift, a close, or a cancel. The handoff keeps
   the alarm read-only and firing-only, and asks for nothing else to change. Whether alert-hub's
   lifecycle ages them out, or a later piece sends `resolved` for each key, is HQ's call. Today, past
   its limit and every other condition behave the same way: nothing resolves them either.
2. **The `:r<digit>` refusal is key-wide.** As HQ specified, a `:r` followed by a digit, anywhere
   except as one valid final segment, is refused by name. So a key for any condition whose work id
   holds a segment like `r2d2` would now be refused. No caller builds keys from such ids today, and
   the only callers are test `Setup`s. A real caller's key scheme should keep work ids out of that
   form, or the check should look only at whole `:r<digits>` segments. Say which, if it matters.
3. **Length.** `raised_again` adds up to about 10 characters. A base key near 200 characters would be
   refused at its first re-raise, as `couldn't send` with the length reason. That's reported, not
   silent, and no base key comes near that.
4. **No caller builds an `Alarm` from the settings yet**, so `settings.value_of(RAISE_HELD_AGAIN_AFTER)`
   isn't called anywhere in `src/`. The setting is read and checked at start, and the alarm checks the
   value it's given again.
5. **Rule tests were first seen failing on a signature or import error**, not a behavior failure,
   because the alarm's new argument and module didn't exist at the base. The sender's tests did fail
   on behavior.

## Rules followed

- **5:** The flow runs one way. Nothing here moves work; the alarm only reports.
- **6:** Every stage is accounted for. Not touched; no stage's record changes.
- **21:** Work never waits silently. Held work is raised again once each period passes, from its
  round's `Held`. A retry within a period sends the identical alert, and the tests above prove both.
- **30:** Checked before it's used. The period given to the alarm is checked by `check_period`. The
  alert's key, including its segment, is checked by the sender before it's sent.
- **9:** Not touched; the rollback and its hold are unchanged.
- **36:** A rolled-back change is held. The hold is unchanged; it's now raised again while it lasts.
- **11:** The record names who acted. No entry is added.
- **28:** SDS only adds to the record. The alarm adds nothing, and a test checks the record is
  unchanged.
- **19:** Not touched; no app connection.
- **23:** A secret never appears in a log or the record. The key and messages hold no secret. The
  sender's secret screen still runs first, and a refusal names the field, never its text.
- **26:** Each part has only the access its job needs. The alarm reads the record and sends alerts,
  as before.
- **14:** Instances differ only in settings. The period is a setting, not code.
- **15:** Not touched.
- **20:** An instance checks its settings when it starts. The setting is in `THE_INSTANCES_SETTINGS`,
  so a missing or bad value refuses the start by name.
- **32:** A setting can only narrow. The declaration fixes the code's range of 60 to 30 days, with no
  zero. A value outside it, or one that can't be read, refuses. The alarm checks the value it's given
  against the same declaration.
- **33:** No dependency added.
- **35:** The Warden's stop outranks everything. It holds acts, not alerts: the alarm never reads the
  stop, and held work is still raised under it (test above).

## Build qualities

1. **One home for each fact.** The setting is in `held_reraise.py`. The count is `periods_held`. The
   segment's shape is `raised_again` and `RAISED_AGAIN` in `alert.py`.
2. **"Couldn't check" is never "fine".** A key that can't be sent gives couldn't send, as before. A
   bad period refuses.
3. **One part, one job.** The setting and count live in their own small module; the alarm only passes
   the count along.
4. **Stated contracts, checked.** `AlertSetup.key`'s contract states the count, and the sender's
   docstring states the segment. Both are held by tests.
5. **Tests prove behavior.** See the list above.
6. **Nothing dead stays.** The old `_held` that returned a tuple was replaced, not kept.
7. **Documents say what the code does.** The docstrings for the alarm, `AlertSetup`, `alert.py`, and
   `the_instances_settings` were rewritten to match.
8. **Machine-checked standards.** `make check` runs every test above.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** the alert, its key, and every refusal carry no
  secret. Refusals name the setting or the field, never a value.
- **Code Brain 4 (never silently swallow an exception):** a bad period raises `ValueError` naming the
  setting, and nothing is caught and dropped. The alarm's existing handlers still turn an error into
  couldn't check or couldn't send, named by the error's type.
- **Code Brain 3 (structured JSON logs):** no log line added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff check and format are clean, and
  `make check` is the gate (result below). Behavior tests cover each rule, with no skips and no
  suppression comments added.

## Final make check

Run on the committed tree, with this report committed and `origin/main` merged. These checks
passed: lint, format, types, recorded failures (0 failed), areas, words, secrets, secret files,
pins, and exception text. `all checks: failed: tests` (exit 2), and the tests answer failed on one
test only, `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. That test runs
`make check` again in a clean copy of the tree, and its inner `tests` answer is `couldn't check`
because of this host's PostgreSQL role logins (`fe_sendauth`; one example is the setup error in
`tests/decide/test_decide_on_the_record.py::test_an_approval_on_postgresql_...`). Earlier reports
record the same host limit. It has no cause in this change. CI is the proof for it and for the
role-login record tests listed under Tests and checks.
