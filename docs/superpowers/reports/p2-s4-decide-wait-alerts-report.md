Outcome: done

# Report: waiting for the client's approval at Decide raises an alert (rule 2)

Worker W-416. Branch `hq/p2-s4-decide-wait-alerts`, from `origin/main` at `e6aa603` (sds #53 merged). PR: AlobarQuest/sds#55,
not merged.

## What I built

- **`Step` carries the alert as a field** (`src/sds/orchestrator/conveyor.py`). `waits_for_the_client: bool = False` is
  refused on any kind but `WAITING` (`ValueError`). `alert` is true for the three kinds it covered before, or when the field is
  set. A `Step(kind, reason)` built anywhere else answers as it did. There's no new `StepKind` (choice 1).
- **The conveyor decides it from the `Called`** (choice 2). `_ask`'s `reply is None` branch sets the field from
  `asks_the_client_at_decide(called)`. That function is `place._asks_the_client_at_decide`, made public in `place.py`. It's the
  one home for "this call asks the client at Decide", and `_unanswered` and the alarm use it too. `_go_on`'s `Wait` (waiting for
  acceptance) is unchanged and doesn't alert (choice 3).
- **The work alarm knows the new alert** (`src/sds/instance/alarm.py`, choice 4):
  - The new condition is `Condition.WAITING_FOR_THE_CLIENT = "waiting for the client's approval"`.
  - `condition_of` maps it from the step's field, ahead of the `STEP_CONDITIONS` lookup by kind. `StepKind.WAITING` isn't
    added to `STEP_CONDITIONS`.
  - `_from_step` says it from the record. `place.unanswered` must be a call that asks the client at Decide. If it isn't, the
    step raises `StepNotInRecordError`, as a stop or a request that came to the Warden does.
  - The title is `Work waiting for the client's approval at Decide: <work>`, and the message is
    `<work> waits at Decide for the client's approval.` Both are said from the work and the stage alone. Neither names the
    call's ask, the step's reason, or the time of the pass.
  - The module docstring and `StepNotInRecordError`'s docstring name the new condition. Nothing else enumerates `Condition`: I
    searched `src`, `tests`, `README.md`, and `docs` for its members.
- **`Place`'s docstring** says that a call asking the client at Decide is also ended by the client's answer in its round.
- **Rule 2's entry is off `recorded_failures.toml`** (choice 6). The list is empty.

## Tests and checks

I wrote the tests before the code and saw each fail first. Before the code, the Decide test and the changed conveyor test
failed, rule 2's listed test failed, and the alarm test failed at collection with a `TypeError` (`Step` took no `waits_for_the_client`).

| What | Result |
|---|---|
| `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`, unchanged | passes |
| `tests/orchestrator/decide/test_rule_2.py` (real `DecideStage`): steps at 1, 30, and 300 minutes are all `(WAITING, alert True)`; after the client answers, the steps to Make are `RAN`, `MOVED`, and none alerts | 2 pass |
| `tests/instance/test_rule_2.py`: the new condition and its exact key, title, and message, with no ask or reason in what's sent; the same wait twice sends the same alert; a wait the record doesn't hold gives couldn't check; `Step` refuses the field on another kind; the existing conditions are unchanged | 5 pass |
| `tests/orchestrator/test_conveyor.py`: `test_a_call_waits_for_its_reply` now asserts `(WAITING, True)` (choice 5). A wait on a model's, a module's, or the Warden's call at Decide, a client's call at Make, and a wait for acceptance at Verify stay `alert False` | 6 pass |
| Collected tests | 5,042 before (on a `git archive` of `origin/main`), 5,054 after |
| `make check`, local, at `50b78a8`, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_416` | `lint`, `format`, `types`, `tests` (5,054 collected, 5,054 passed), `areas`, `words`, `secrets`, and `secret files` passed; `recorded failures: 0 failed`; `all checks: passed` |
| `code-standards risk --repo .` | `normal`, so I didn't run `vendor-review` |
| CI, run 47288438667 at `50b78a8` | `all checks: passed` (see the following section) |

### Mutations

I ran each mutation on `Step.alert`, then put the file back from a copy.

1. Alerting on every `WAITING` (`... or self.kind is StepKind.WAITING`) failed 6 tests:
   `tests/instance/test_rule_21.py::test_rule_21_a_step_that_isnt_an_alert_sends_nothing`, the four
   `test_a_wait_on_any_other_call_isnt_an_alert` cases, and `test_a_wait_for_acceptance_isnt_an_alert`.
2. Never alerting on a wait (`return self.kind in alerts`) failed 6 tests: the three alarm tests in `tests/instance/test_rule_2.py`
   that send or check, the Decide `every_step` test, `test_a_call_waits_for_its_reply`, and rule 2's listed test.

### CI

Run [47288438667](https://github.com/AlobarQuest/sds/actions/runs/47288438667) on PR #55, at `50b78a8`, passed. `lint`,
`format`, `types`, `tests` (5,054 collected, 5,054 passed), `areas`, `words`, `secrets`, and `secret files` passed;
`recorded failures: 0 failed`; `all checks: passed`. The `make check` step took 9 minutes 56 seconds. The tests check ran from
07:21:21 to 07:31:04 UTC, which is about 9 minutes 43 seconds, under the 15-minute revisit line. This report's commit runs CI
again; it changes no code.

## Files changed

- `src/sds/orchestrator/conveyor.py`: `Step`, `_ask`, and the import.
- `src/sds/orchestrator/place.py`: `asks_the_client_at_decide` is public, and `Place`'s docstring is updated.
- `src/sds/instance/alarm.py`: the new condition, its mapping, its text, and the docstrings.
- `src/sds/checks/recorded_failures.toml`: rule 2's entry is removed.
- `tests/orchestrator/test_conveyor.py`: choice 5's assertion and its negatives, and
  `test_a_wait_for_acceptance_isnt_an_alert`, which guards choice 3 (see Concerns).
- `tests/orchestrator/decide/test_rule_2.py` and `tests/instance/test_rule_2.py` are new.
- This report.

## Self-review

`/code-review` (medium) gave three nits. I left the code as it is for each, for the following reasons:

1. **A wait that ends before the alarm's pass gives couldn't check, not nothing to raise.** HQ chooses this one. A stop can't
   end, so a stopped step the record doesn't hold is the caller's mistake. A wait can end. If the client answers between the
   step and the alarm's pass, the record no longer holds the wait, and the work gives couldn't check in normal running. I kept
   the stop's and came-to-the-Warden's behavior (raise `StepNotInRecordError`), and
   `test_rule_2_a_wait_the_record_doesnt_hold_is_couldnt_check` tests it. If HQ wants nothing to raise there, the change is one
   branch in `_from_step` and that test's assertion.
2. **Two paths map a step to a condition: the field, then the kind.** Choice 4 asks for a mapping keyed on more than the kind,
   and the field is that key. `Step.__post_init__` holds the field to `WAITING`, so the paths can't overlap.
3. **The wait alerts on every step, from the first one.** Rule 2 says SDS "waits and raises an alert", and the alarm's key comes
   from the work and the condition alone. A repeated pass is a repeat of the same alert in alert-hub, not a new one.

## Concerns

- **The stage's raise-on-every-step cases aren't steps** (left out by the handoff). A refusal at Decide (D-119), and Decide's
  stage raising when a station's reply is there, raise `StageRaisedError` from `flow.step()`. No `Step` is given, so the alarm
  has nothing to raise for them. Only `past_limit` (rule 21) raises that work.
- **The alarm's text names a stage taken from the record.** `asks_the_client_at_decide` makes that stage Decide, so the stage in
  the text is always Decide. I said it from the record so the text has one source with the other conditions.
- **Throwaway files.** `/tmp/w416-base.aW5m` (a `git archive` of `origin/main`, used for the before count) and
  `/tmp/w416-check.DadS` (`make check` logs) are mine. The permission settings denied `rm -rf`, so they're still there. The local
  database `sds_test_hq_w_416` is mine too, and I left it in place.
- **A test for choice 3 sits in `test_conveyor.py`,** which the handoff gave me for choice 5 only.
  `test_a_wait_for_acceptance_isnt_an_alert` checks that `_go_on`'s wait for acceptance stays `alert False`. It changes no
  existing assertion. If HQ wants it elsewhere, it moves as it is.
- The Standards section covers every concern this change touches.

## Small choices made

- The field's name: `Step.waits_for_the_client`.
- The condition: `Condition.WAITING_FOR_THE_CLIENT`, with the value `"waiting for the client's approval"`.
- The alert's wording: title `Work waiting for the client's approval at Decide: <work>`, and message
  `<work> waits at Decide for the client's approval.`
- A wait the record no longer holds gives couldn't check (self-review item 1).
- `Step` refuses `waits_for_the_client` on any kind but `WAITING`.
- `condition_of` maps from the field ahead of the `STEP_CONDITIONS` lookup, and `STEP_CONDITIONS` stays keyed on kind alone.
- The wait for acceptance has its own negative test, in `test_conveyor.py`.

## Rules followed

- **1** (no change without a decision): the client's call at Decide still waits until the client answers. Nothing here moves the
  work on.
- **2** (otherwise it waits and raises an alert): this change. The wait on the client is `WAITING` with `alert` true, and the
  alarm sends it. Rule 2's listed test passes.
- **5** (the flow runs one way): no move is added or changed.
- **6** (every stage is accounted for): no line is added or skipped. The Decide test checks that the answer is followed by
  Decide's line (`RAN`) and the move to Make.
- **7** (only the client approves): only the client's answer ends the wait. The alarm reports and doesn't approve.
- **8** (house rules): not touched. House rules at Decide are D-118, left out by the handoff.
- **9** (a change that breaks the app): doesn't apply, because nothing at Verify, Release, or Watch and report changes.
- **11** (the record names who acted): no entry is added. The alarm adds nothing to the record.
- **14** (instances differ only in settings and secrets): no instance-specific code.
- **15** (one repeatable process creates an instance): doesn't apply.
- **19** (a member's app can't reach its instance): doesn't apply.
- **21** (work never waits silently; a retry is safe): the client's wait is now an alert on every step, not only past its limit. A
  repeated step adds nothing (the existing Decide rule 21 test still passes), and a repeated pass sends the same alert.
- **23** (a secret never appears in a log or the record): the alert names the work and the stage only, never the ask or a reason.
  The test checks that neither the ask nor the step's reason reaches what's sent.
- **24** (an exposed secret is dealt with at once): doesn't apply.
- **25** (a module acts only on what its work names): the alert sender gets one alert for the named work. The pass is unchanged.
- **26** (least access): no access changes.
- **28** (SDS only adds to the record): nothing writes to the record here.
- **30** (outside input is checked before use): a station's `None` reply is the only outside input read. The alarm checks the
  caller's step against the record before saying anything from it.
- **31** (an approval is proven): not changed. The answer path stays as sds #53 left it.
- **33** (everything is pinned): no dependency is added.
- **35** (the Warden's stop outranks everything): `step` reads the stop before `_ask`, as before. A held step is `HELD`, not an
  alert from this change.
- **36** (a rolled-back change is held): doesn't apply.

## Build qualities

1. **One home for each fact:** `asks_the_client_at_decide` is the one test for "this call asks the client at Decide". The
   conveyor, `_unanswered`, and the alarm all use it.
2. **Couldn't check isn't fine:** a wait the record doesn't hold gives couldn't check, never nothing to raise, and that's tested.
3. **One part, one job:** `Step` says whether it's an alert, the conveyor decides the field, and the alarm turns it into an
   alert.
4. **A stated contract:** `Step.__post_init__` refuses the field on any kind but a wait, and that's tested.
5. **Tests prove behavior, and they run:** see the preceding mutations. Each mutation fails tests, and the full suite runs in
   `make check`.
6. **Nothing dead stays:** the recorded-failure entry is removed. The private helper isn't left beside the public one.
7. **Documents say what the code does:** the docstrings for `Place`, `Step`, the alarm module, `_from_step`, and
   `StepNotInRecordError` are updated.
8. **Checked by a machine:** the rule 2 tests run in `make check`, and `recorded failures` holds them to passing.

## Standards followed

- **Code Brain 4 (BLOCK), never silently swallow an exception:** no new `except`. A wait the record doesn't hold raises
  `StepNotInRecordError`. The alarm's existing handler turns it into couldn't check, named by the error's type.
- **Code Brain 5 (BLOCK), never log secrets or request bodies:** the alert's title and message name the work and the stage only,
  never the call's ask or the step's reason. The test checks this.
- **Code Brain 3 (BLOCK), structured JSON logs:** doesn't apply, because no logging is added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format and Pyright pass in `make check`, CI
  runs the same gate, and the tests are behavior tests, with two mutations shown.
- **Road `error-logging`:** no error logging is added.
