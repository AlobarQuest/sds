Outcome: done

# The Warden can retry a request whose drafts failed

## What was built

- **The retry at Propose is on.** The Warden may retry a request past its time limit when its drafts used every try
  since the last retry and no reply is kept. It gets its tries and its time limit again, and the tries' numbers go on.
- **The entry** is a `Retried` at Propose that names the Warden and the round's last `DraftTried`.
- **One home for the tries:** `propose/tries_used.py` counts them for the draft station and the retry alike. Both are
  given the value of the one setting, `propose_draft_tries`.
- **The Warden's page** offers the retry only where the instance would take it.
- **An act whose re-read gives no work** says that nothing was sent: login refused, read refused, or no such work.

## Checks

- `make check`: no local run ended with `all checks: passed`. The best gave `all checks: failed: tests`, with 24,724 of
  24,725 tests passed and every other check passed. The one failure, below, isn't in this change's code.
- `/code-review`: no findings. A review by Claude and Codex (a third seat is off): one finding, the first concern below.
- Three other full runs had failures from the machine: too few database connections in one, and pyright stopped by its
  memory or time limit in two. Every test passed in at least one run. CI's result is on the PR.

## Changed assertions

- `propose/retried/test_the_act.py`: failed drafts past the limit were refused as `AT_PROPOSE`; now they're retried.
- `orchestrator/waiting/test_who_may_act.py`: late work at Propose with no request in its record is
  `NOT_STUCK_OR_WAITING`, where it was `AT_PROPOSE`. That refusal's text now names Propose.
- `orchestrator/retry/test_retrying.py`: the list of refusals loses `AT_PROPOSE`, gains `TRIES_LEFT` and
  `A_REPLY_IS_KEPT`, and has the same new text.
- `change_manager/acts/test_from_the_page_to_the_record.py`: a test is renamed, with the same assertions.
- `change_manager/acts/test_rule_30.py`: an act on no work also has to say nothing was sent.
- Other tests changed only to pass the new `draft_tries` argument.

## Concerns

- **A retry names its work and round, not the try,** as at every stage. Naming the try too needs a new field in the
  request, which the handoff rules out, so I left it for HQ.
- **A landlord test can fail by timing:** `landlord/state_backup/test_state_files.py`, a file replaced while it's copied.
  It failed in one of four full runs, and passed 33 times of 33 alone. This change doesn't touch that code.
- Files outside the handoff's list: `instance/serving.py` (one argument, from the setting), `tests/instance/run/` (its
  test), and `tests/release/retried/` (the new argument).
- The handoff's standards covered the task, and no rule disagreed with `CLAUDE.md`.

## My calls

- `draft_tries` is a required argument, like the time limits, so nothing can judge by a default.
- A request that already has Propose's line, such as a refused one, can't be retried: it isn't waiting for a draft.
- A call for a draft with no reply doesn't refuse the retry, since that's how every such request stands.
- Work no client asked for is refused as not stuck or waiting: no model drafts it.

## Rules followed

- **1, 2, 7, 8, 31:** the retry is the Warden's own act, and adds no approval, answer, or directive.
- **5, 6:** the work stays at Propose, in its round, and its line is still written there.
- **21:** a retry sent twice, or two at once, adds one entry; the time limit starts again and still raises the work.
- **30:** the login, the fields, and the round are checked first; the new draft is read by the same reader.
- **11, 28:** the entry names the Warden the login check names, and entries are only added.
- **37:** this is Make's budget, and it's unchanged. Each retry gives a draft the setting's fixed number of tries.
- **35:** the Warden's stop is unchanged. **14, 33:** no setting or dependency is new.
- **23:** no token, body, or reply is logged or shown. **26:** a login that isn't the Warden's is refused.
- **9, 10, 16, 27, 34, 36:** nothing at Make or later changed. **15, 18, 19, 24:** not touched.

## Standards followed

- **Code Brain 3, 5:** logging is unchanged, and nothing new is logged. **4:** no exception is swallowed.
- **Infra Brain 2, 591, 593:** no secret or token is in the change; tests make theirs. **6:** no migration or image.

Outcome: done
