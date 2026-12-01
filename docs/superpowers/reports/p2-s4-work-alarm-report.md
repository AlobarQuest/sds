Outcome: done

# Report: p2-s4-work-alarm

Worker W-377, branch `hq/p2-s4-work-alarm`, from `34d729f`, with `origin/main` merged at `0192994` (#20, docs
only). PR #21 is open against `main` and isn't merged.

## What I built

The work alarm, in `src/sds/instance/alarm.py`. It uses the standard library only, plus `sds.orchestrator` and
`sds.modules.alert_hub` as they are.

1. **Which work needs an alert now** (point 1). `Alarm.raised(work, now, step)` asks the orchestrator's
   `past_limit` and gives "past its limit" or nothing. Given a `Step` whose `alert` is true, it gives refused
   or stopped (`condition_of`, which matches `StepKind.REFUSED` and `StepKind.STOPPED` by name, and refuses
   an alert step of any other kind). The step holds no stage, so the alarm reads it from the record with
   `where_it_stands`. A stop is said from the record's `Stopped` entry: its stage and reason, which the
   record screened. A stopped step for work that the record doesn't hold as stopped raises
   `StepNotInRecordError`, so the work gives couldn't check. A refusal isn't in the record, so it's said from the step. The caller passes the work ids,
   and the alarm lists no work.
2. **The alert it sends** (point 2, rule 25). `Alarm.run` sends one firing `Alert` for each work and condition
   through the caller's `AlertSender`. The key and the severity come from the caller's `AlertSetup`
   (`key(work, condition)`, `severity(work, condition)`), from the work and the condition alone. Each title
   and message name the work, the stage, and the condition, and a stop's or a refusal's message holds its
   reason. The past-limit message is built from `PastLimit.since` and `limit`, never from the pass's time, so
   two passes send byte-for-byte the same request, and alert-hub counts the second as a repeat.
3. **Answers** (point 3, build quality 2). `run` gives a tuple of `WorkAnswer`: one for each work and
   condition. Each is alerted (only `Send.SENT`), nothing to raise, couldn't check (the record or
   `past_limit` raised, or the step disagrees with the record; the reason is "the work couldn't be checked:"
   and the error's type), or couldn't send (the sender's `refused` or
   `couldn't send` answer with its reason, a caller's key or severity function that raised, or a sender that
   raised, each named by type). `Answer.__bool__` raises, as `Send`'s does. `WorkAnswer.__post_init__`
   holds each answer to its shape. A work whose read raises gives couldn't check and sends nothing, even
   when another of its conditions was already found. One bad work never stops the pass.
4. **Firing only** (point 4). The alarm sends `status: "firing"` and nothing else. The area's statement in
   `src/sds/instance/__init__.py` says that it never resolves, and why: knowing what's open needs a place to
   remember it, which isn't settled (ORCH-046). It also says that the Warden's stop doesn't silence an alert.

A pass refuses as a whole, before anything is sent, for a time with no time zone, a step for work it wasn't
given, `works` given as one string, or an object that isn't a `Step`. These are caller errors, not one bad
work.

### Small choices the model leaves open

- **One answer per work and condition, not per work.** Stopped work is still past its limit
  (`TimeLimits.past`), so one work can hold two conditions with two keys. One answer per work would let an
  "alerted" hide a "couldn't send".
- **A work named twice is checked once** (`dict.fromkeys`), so it sends one alert for each condition.
- **Severity is the caller's.** Severity in the tests is made up: critical for a stop, warning otherwise.
- **`works` is a required `Iterable[str]`**, and `steps` is an optional `Mapping[str, Step]`.
- **A stop's reason comes from the record's `Stopped` entry**, where the handoff says "the step's reason".
  For a step straight from the conveyor the two are equal: `_stop` adds the entry and returns its reason, and
  a later step on stopped work returns `place.stopped.reason`. The record's copy is the screened one, and a
  step that's out of date can't send a reason the record doesn't hold.
- **The `AlertSender` is the concrete class.** The tests use the real one over `Outbound`, with a made-up
  alert-hub in place of the HTTPS sender, so the sender's own screen and its limits are what a test meets.

### Version 1: what I moved, and from where

Read at orchestrator `6d63d245`; I edited nothing there.

- From `src/work_watcher/alerts.py`: one alert held per failed work under a key of its own, and "a key is
  never resolved by a pass that couldn't read it". Here that becomes: work whose read raises gives couldn't
  check and sends nothing. Resolving isn't carried at all (point 4), so the hold-all and held sets aren't
  needed.
- From `src/execution_watch/decide.py`: conditions kept apart from the alert text, a key from the condition
  and the subject, and one alert for each key. Its `Condition` became three conditions that the
  orchestrator already gives. Its message builders became `_past_limit` and `_from_step`.
- From `src/execution_watch/cli.py`: a pass that can't read never reports all clear; its exit code 2 for
  "couldn't read" became couldn't check, for each work.
- **Not carried, as the handoff says:** the `owned_elsewhere` deferral table, the `known.json` seeding
  silence, first-sighting clocks and their state files, `execution-watch-unread`, links to `/review`, and
  each lane's own thresholds. Rule 21's single limit for each stage takes their place.

### Detail rule 52

Detail rule 52 is ADR-0021, with OA-99 to OA-102. It says that signals needing a decision and facts that
happened go to separate ledgers, that outcome alarms report the lanes, and that the server alerts on its own
unhandled exceptions. **Here it's kept as a stated contract:** the alarm reports and adds nothing to the
record. Its alerts go to alert-hub, not to the record, and carry no decision lifecycle. The module's
docstring says so. A test isn't possible yet, because the instance has no record of its own to watch. The
server-error part (OA-102, ORC-057) **belongs to a later piece**, as the handoff says: sds has no HTTP app at
`34d729f`. The split between Change Manager and the record **belongs to** "how Change Manager joins the flow".

## Tests and checks

- **`make check` on `d68a1d6`, locally:** `all checks: passed`. Lint, format, and types passed on 190 Python
  files. Tests passed with 2,714 collected and 2,713 passed; the one is the listed recorded failure
  `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`. Areas
  passed (191 files of code), `words` passed (199 files), and `secrets` passed (225 files, 317 versions of
  files, and 27 commits). `SDS_TEST_DATABASE` named my local test database `sds_test_hq_w_377`, which I
  created.
- **CI:** the `make check` job on `d68a1d6` (run 46638686161) passed: `all checks: passed`, with 2,714 tests
  collected and 2,713 passed. The run on `3751188` (run 46638304686) also passed. The commit after
  `d68a1d6` changes only this report.
- **Collected tests:** 2,666 at `34d729f` and 2,714 here, 48 more: `test_alarm.py` 14, `test_rule_21.py` 15,
  `test_rule_23.py` 15, and `test_rule_25.py` 4, all in `tests/instance/`.
- **Time.** The tests check doesn't print its own time, so I compared whole `make check` runs on this
  machine. A clean detached worktree of `34d729f` under `/tmp` took 5 min 55 s, and this branch took 5 min
  51 s at `d1df708` and 5 min 45 s at `d68a1d6`. The difference is noise. `tests/instance` runs in about
  0.2 s with the 48 new tests.
- **Mutations**, each made on `src/sds/instance/alarm.py` at `d68a1d6`, running `tests/instance` (391
  tests, all passing unmutated), then restored with `git checkout`:

  | # | Mutation | Result |
  |---|---|---|
  | 1 | Couldn't check reported as nothing to raise | 5 failed, including `test_rule_21_a_record_that_raises_gives_couldnt_check_and_sends_nothing` |
  | 2 | Couldn't send reported as alerted (`is Send.SENT` changed to `is not None`) | 17 failed, including `test_rule_21_alert_hub_failing_is_couldnt_send` and every `test_rule_23` reason case |
  | 3 | `status="resolved"` sent | 8 failed, including `test_rule_21_work_past_its_limit_sends_one_firing_alert` |
  | 4 | The key ignores the condition (always `PAST_LIMIT`) | 3 failed, including `test_rule_21_stopped_work_past_its_limit_gives_an_answer_for_each_condition` |
  | 5 | A finished work alerted (the limit worked out from the place, without `past_limit`'s finished test) | 1 failed: `test_rule_21_finished_work_long_past_its_limit_sends_nothing` |

- **`code-standards risk`:** `normal`, so I didn't run `vendor-review`.
- **`/code-review`** (medium) ran twice: on `78378e1` (six findings), and on `78378e1..8076bc3`, the
  later commits that changed code (four findings). The "Self-review" section says what I did with each.

## Rule tests: what each holds, and what's left

- **Rule 21** (`tests/instance/test_rule_21.py`):
  - Work past its limit sends one firing alert.
  - Work within its limit sends nothing, and finished work 30 days past its limit sends nothing.
  - A stopped step sends one alert and a refused step sends one. A step that isn't an alert sends nothing.
  - Stopped work past its limit gives an answer for each condition, under two keys.
  - Running a pass twice, five hours apart, gives the same answers and the same requests.
  - The alarm never sends resolved.
  - A record that raises gives couldn't check, names only the type, and sends nothing. Work that hasn't
    entered the flow gives couldn't check. One work that couldn't be checked leaves the others alerted.
  - Alert-hub giving no answer, alert-hub's 503, and a key that alert-hub's rules refuse each give couldn't
    send.

  Left for later: a timer or lane that runs the pass at each stage's limit belongs to the instance's schedules.
  Resolving an alert, and knowing what's open, belong to "how alerts are set up".
- **Rule 23** (`tests/instance/test_rule_23.py`): a stop's or refusal's reason holding each of the seven
  secret shapes never reaches alert-hub. The answer names the kind, never the text. A record error's message
  holding a shape never reaches the answer. Left for later: a secret in the work id itself is Intake's to keep
  out (rule 30, as the conveyor's `_stop` says).
- **Rule 25** (`tests/instance/test_rule_25.py`): nothing is sent for work the pass wasn't given, even when
  the record holds other work past its limit. A step for work the pass wasn't given refuses the pass and sends
  nothing. Work named twice is alerted once. A pass given no work sends nothing.
- **Rule 35** has no test here. The test fixtures make the Warden's stop and the stations raise
  `AssertionError` if asked, so every test would fail if the alarm read the stop. The statement says that the
  stop doesn't silence an alert. A rule 35 test belongs with whatever runs the pass.

No rule test that can't pass yet was written, and nothing was added to `recorded_failures.toml`.

## Files changed

- `src/sds/instance/alarm.py`: new. The alarm, its conditions, its answers, and `AlertSetup`.
- `src/sds/instance/__init__.py`: the area's statement covers the alarm.
- `tests/instance/conftest.py`: the existing fixtures, plus a small record, a made-up alert-hub, the real
  orchestrator and sender, and the caller's made-up `Setup`.
- `tests/instance/test_alarm.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`: new.
- `docs/superpowers/reports/p2-s4-work-alarm-report.md`: this report.

## Self-review

The first `/code-review`, on `78378e1`, found six problems. This is what I did with each:

- **A sender that raises aborted the pass.** Fixed: `send` is wrapped, and the work gives couldn't send with
  the error's type. A test covers it.
- **A stopped step was trusted without the record.** Fixed: a stop is said from the record's `Stopped`, and a
  stopped step that the record doesn't hold gives couldn't check. Two tests cover it.
- **One id passed as a string was split into characters.** Fixed: it refuses the pass. A test covers it.
- **A redundant test and an unused `Raised.stage`.** Fixed. The first fix of this left `step` typed as
  optional; the types check caught it, and the next commit fixed it.
- **Answers compared with `==` in tests.** Fixed: each answer is compared with `is`.
- **Found alerts dropped when another read fails.** Kept as written. The handoff says that a record that
  raises gives couldn't check and sends nothing for that work.

A final review then asked for three changes, which I made in `8076bc3`. A test now proves that a value in
`steps` that isn't a `Step` refuses the pass. A stopped step the record doesn't hold raises a named
`StepNotInRecordError`. The couldn't-check reason no longer says the record couldn't be read when it was.

The second `/code-review`, on `78378e1..8076bc3`, found four problems. I changed nothing for them:

- **`where_it_stands` keeps the first `Stopped`, not the last.** Stopped work is terminal: `step()` returns
  `STOPPED` before it acts, so the conveyor adds at most one `Stopped` for a work.
- **The record might lag a stopped step.** `_stop` adds the `Stopped` entry before it returns the step, and
  a failed add raises instead of returning one. A step that says stopped with no entry is an out-of-date or
  made-up step, and couldn't check is the honest answer.
- **`bytes` passed as `works`.** `works` is typed `Iterable[str]`, and Pyright refuses `bytes`. The string
  guard covers the case the type can't, a single id.
- **A test matches the message "not a step".** It keeps the match, so the test proves which refusal fired.

## Concerns

- **A work id that alert-hub's key rules refuse can't be alerted.** A run of four digits, or a character
  outside `[A-Za-z0-9._:/-]`, makes the key refuse, so that work gives couldn't send every pass. Key naming
  is the caller's ("how alerts are set up", not settled), so I didn't encode or hash ids. That choice is
  where to fix it.
- **No limit on a reason's length.** A stop's reason over 4,000 characters makes the message too long, and
  the sender refuses it as couldn't send. I didn't cut the reason, because a cut can split a secret's shape
  and let part of it past the sender's screen. Conveyor reasons are short today.
- **A stopped alert's stage is the `Stopped` entry's, and a refused alert's is the work's place when the pass
  reads it.** A step that's out of date for a refusal is still sent with the step's reason.
- **The `Step` type has no stage.** Reading it back from the record costs a second read for each work that
  has a step. A `Step.stage` would remove it, but that's a change to `src/sds/orchestrator/`, which this
  piece doesn't touch.
- **The tests' made-up alert-hub duplicates part of `tests/modules/alert_hub/conftest.py`.** Fixtures don't
  cross areas, and that file is outside this piece. It's about 20 lines.
- **Leftovers:** the local database `sds_test_hq_w_377` is mine and is still there. The baseline worktree
  under `/tmp` is removed. `/tmp/w377-*.txt` hold check logs and are mine.

## Rules followed

- **5** (the flow runs one way): the alarm moves no work and never steps it.
- **6** (every stage is accounted for): doesn't apply. The alarm adds no line to the record.
- **21** (work never waits silently): past-limit, refused, and stopped work each send a firing alert, and a
  pass is safe to run again. Couldn't check is never nothing to raise. See the rule 21 tests.
- **25** (a module acts only on what its piece of work names): the sender is called only for work the
  caller names. See the rule 25 tests.
- **30** (what arrives from outside is checked): the sender checks alert-hub's reply. The alarm checks
  each step's type before anything is sent, and a test proves it. Its refusal of an alert step of an unknown
  kind can't be reached with today's `StepKind`, so no test reaches it.
- **9 and 36** (rolling back, holding a rolled-back change): don't apply. The alarm reports; it doesn't roll
  back or retry anything.
- **11** (the record names who acted): doesn't apply. The alarm adds nothing to the record.
- **28** (SDS only adds to the record): the alarm only reads it.
- **19** (a member's app can't reach its instance): doesn't apply. Nothing here faces an app.
- **23** (a secret never appears in a log or the record): the sender screens every field. The alarm puts an
  error's type in a reason, never its message, and a stop's reason is the record's screened one. See the
  rule 23 tests.
- **26** (only the access a job needs): the alarm needs only the orchestrator's reads and one sender.
- **14** (instances differ only in settings and secrets): key naming and severity come from the caller, not
  from code for one instance.
- **15 and 33** (one repeatable process, pinned code): don't apply. No setup or dependency changes.
- **35** (the Warden's stop outranks everything): the alarm reports and doesn't act, so it doesn't read the
  stop. The statement says so, and the fixtures fail if it's read.
- **Build qualities:** one home for each fact, because `STEP_CONDITIONS` holds the step-to-condition map and
  the record holds a stop's reason (1). Four answers, none of them reading couldn't check as fine (2). One
  module of 226 lines (3). `AlertSetup` and `WorkAnswer` are checked contracts (4). Every reachable behavior
  has a test, and five mutations each fail one (5). No dead code; the review's unused field was removed (6). The
  statement matches the code (7). Ruff, Pyright, the words check, and the secrets check passed (8).

## Standards followed

- **Code Brain road `notifications`:** every alert goes through the alert-hub sender. The key comes from the
  caller, from the work and the condition alone, and holds no time; the sender refuses one that looks like
  one. Resolving is left out (point 4), and the statement says so.
- **Code Brain 4 (never silently swallow):** each `except Exception` turns the error into couldn't check or
  couldn't send, with its type and a comment saying so.
- **Code Brain 5 (never log secrets):** nothing is logged. Reasons name an error's type, never its message.
- **Code Brain 3 (structured logs):** no logging was added.
- **Code Brain 6 and 68:** no `print()`. `condition_of` asks one question and refuses an alert step of an
  unknown kind explicitly. That branch can't be reached with today's `StepKind`.
- **Infra Brain 591, 592, and 593:** no token in any file. The made-up token is the sender tests' shape, and
  the secret samples are joined from pieces at run time, so the secrets check passes on the tree and history.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff and Pyright passed, and `make check`
  passed. The tests run the real orchestrator and the real sender, with only alert-hub faked.
- **Not applicable:** Infra Brain 212 (no domain) and Infra Brain 1032 (no credential exposed or rotated).
