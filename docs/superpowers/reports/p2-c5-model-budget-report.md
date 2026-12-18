Outcome: done

# C5: rule 37's budget holds across a crash and before every send

## What I built

1. **Started sends.** There is a new entry kind, `ModelSendStarted` (`call_name`, `number`, `most_cost`), in `orchestrator/entries.py`. The record gets its body and sample in `record/bodies.py` and `record/samples.py`. Before each send, the model loop adds a start through `make/sends.py`. Once the reply comes, it adds a `ModelSent` with the same number, which settles the start (rule 28: nothing is edited). `place.sends_cost` is the one count, used by both the budget and the loop. It counts each settled send's cost, plus the `most_cost` of each start that was never settled.
2. **A spent budget refuses a round.** `Budget.refuses_a_round` now looks at cost whatever the number of model calls, so unsettled sends count too. It still skips only when there are no calls and nothing has been spent.
3. **Overspend.** A reply that costs more than its `most_cost` is counted in full and ends the attempt with `Ended.OVERSPENT`. Nothing it said is used. The record's count is then over the budget, so the conveyor's `is_overspent` stops the work for the Warden (D-150). The model station contract gains a typed `ModelAnswer.cost_unread`, built with `cost_unread(reason)`. Both adapters return it when a successful reply's usage can't be read. The loop counts `most_cost` for such a send and ends the attempt as couldn't check.
4. **No silent resend.** On each call it has no reply cached for, the loop reads the call's sends from the record:
   - If one is settled, it doesn't send again. It replies `Ended.CUT_SHORT`, with the cost the record counts.
   - If every start is unsettled, it starts the attempt again as new sends. The `cost_limit` the conveyor gives already counts those starts' `most_cost`.

No schema change: an entry's kind is a text column and its body is JSON, so no migration was needed (rule 29). There are no new settings.

## Checks

- Rule 37's new cases, in `tests/make/change/test_rule_37.py` and `tests/orchestrator/test_rule_37.py`, failed before the code and pass now. They cover four things: a crash after the provider call counts `most_cost` on restart; zero calls with a spent cost refuses a round; an over-`most_cost` reply stops the work with its full cost counted; and a restart doesn't resend a settled attempt. Also added: contract tests for `cost_unread`, and adapter assertions.
- Local, without PostgreSQL: `tests/make`, `tests/orchestrator`, `tests/modules/model_station` and `tests/propose` all pass (4,360 tests). So do the non-database tests in `tests/instance`, `tests/record` and `tests/end_to_end`.
- The database tests need PostgreSQL. A server is reachable here, but the fixture's test roles have no password, and the server asks for one over TCP. That leaves 2 end-to-end tests and the record's database tests, including rule 29's. **CI's `make check` on PR #271 passed: 19,905 tests collected and 19,905 passed, the database tests included.**
- Every `make check` step except tests passed locally: lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and secret names.
- The `code-standards risk` verdict is `normal`. `/code-review` (medium) gave 4 findings; I fixed 1 (the `CUT_SHORT` rename) and answered the others under my calls and concerns.
- Scratch: I created the `sds_test_hq_w_634` database and dropped it. Nothing was left in `/tmp`.

## Concerns

- **Unreadable cost is marked only on success.** `cost_unread` applies only to a success-shaped reply (Anthropic 200, CLI exit 0) whose usage can't be read. A non-200 reply or a CLI non-zero exit without usage still counts 0, as before. Anthropic doesn't bill errored requests, but a failed CLI run may have used tokens. HQ may want those counted at `most_cost` too.
- **Timeouts count 0.** `NO_ANSWER` (Anthropic) and `DIDNT_FINISH` (CLI timeout) still give a cost of 0, though a send that times out may have been billed.
- **Propose's draft station ignores `cost_unread`.** It sends with no `most_cost`, so it has no figure to count. Propose is outside this handoff.
- **Areas outside the handoff's list.** I touched `orchestrator/place.py` (the budget's count), `record/bodies.py` and `record/samples.py` (the new kind's body), and `modules/model_station` (the typed field fix 3 needs). Each change is the smallest one that does its job.

## My calls

- **The entry's name.** It is `ModelSendStarted`; its name is "call: send N", the same as its `ModelSent`, so the two pair by number.
- **A zero cost budget.** A budget of cost 0 with nothing spent still allows rounds that call no model. Run settings document that cost 0 "allows no model spend", and the existing test bounds work with no model by attempts. So the round check skips only when calls and spend are both zero.
- **A settled attempt can't go on.** Rule 23 means the model's words aren't kept, so after a restart the conversation can't be rebuilt. The reply is `Ended.CUT_SHORT`, and Make reads that as not done.
- **Same treatment in process.** An attempt that raised and is asked again in the same process is treated the same way. That's why the name is `CUT_SHORT`, not a restart-only name.
- **A send that raises counts its whole `most_cost`.** The adapters never raise for a vendor outage, so a raise is a crash, which HQ asked to count conservatively.
- **The unread-cost flag.** It is a typed bool, not `cost: int | None`, so the draft station keeps compiling unchanged.

## Rules followed

- 5: The flow is unchanged. An overspend or a spent budget stops the work; nothing goes back to Decide.
- 6: Each attempt still ends with a reply and Make's line; `CUT_SHORT` says what happened.
- 11: Both send entries are by the model's actor (`by_whom` = MODEL).
- 13: Neither entry holds a credential, and the model sees nothing new.
- 21: A step run again after a restart does no harm: settled sends aren't resent, and unsettled ones are counted.
- 22: Nothing an overspent reply said is used; the loop ends before reading its action.
- 23: The entries hold numbers only, never the model's text or a secret.
- 25: Not touched. The loop acts only in the launch its call names.
- 28: The loop only adds entries; a `ModelSent` settles its start.
- 30: The loop checks a reply's cost against `most_cost`, and treats unreadable usage as couldn't check.
- 34: Not touched; no checks Verify runs were changed.
- 35: Not touched; the Warden's stop still outranks everything.
- 37: The budget counts unsettled sends, refuses spent rounds, stops overspend, and doesn't pay twice after a restart. Tested.

## Standards followed

- Code Brain 3: the loop's only log is the existing structlog line, to stdout.
- Code Brain 4: no exception is swallowed. A send that raises propagates, and its start stays counted.
- Code Brain 5: logs hold the work, round, how the attempt ended, and its cost; no secrets or bodies.
- BWS: no secrets touched.
- Memory: I ran the touched areas' tests locally, not the full suite.
