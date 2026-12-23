Outcome: done

# Make waits a pause between asks while a launch's step runs

## What it does

- While an install, or the round's write, answers that it's still running, each ask after the first
  waits `make_step_ask_pause` seconds, 30 in the example, before it reaches the module. The first ask
  never waits.
- `src/sds/make/step_ask_pause.py` holds the setting, its start check, and the filter. The filter
  reads names through `is_a_later_ask`, beside `ask_names` and made from the same text.
- The wiring puts a `PausedReads` with that filter in front of the secret store's and GitHub's
  stations. Their own pauses are inside it, unchanged.
- **The bound:** one step has at most one ask, and one more for each pause, or part of one, in its
  time limit: 21 for a 600-second install at 30 seconds. Couldn't-check tries of the first ask can
  add two.

## Checks

- `make check`, with `main` merged: `all checks: passed`, 22,803 tests. An earlier run failed on a type
  error in a new test, now fixed, and on a timing test in `tests/checks/test_secret_files_check.py`,
  which this change doesn't touch. That one passed alone three times and in the final run, so the
  machine's load is the likely cause.
- With the filter turned off, 24 of the new tests fail, so they do hold the pause.
- `code-standards risk`: normal, so no vendor review. A code review found two problems, both fixed:
  the launch check didn't count every try's pause, and a docstring gave the bound without saying
  that a pause of zero has none.

## Concerns

- **Before an existing server takes this release, its settings file needs `make_step_ask_pause`.**
  It has no default, like the other pauses, so an instance without it refuses to start and names it.
- `deploy/server/server.example.toml` belongs to other work, and has one new line, since its test
  reads the example whole. The settings table in `docs/operations/` has the matching row.
- A command a model runs never had this problem: the model loop asks every 5 seconds off the runner's
  loop and adds no entry for an ask. It's unchanged.

## My calls

- 30 seconds: one pass of the runner. The code gave no reason for another value.
- Each couldn't-check try of a later ask waits too, as the deploy's tries do, so a brief outage can't
  spend them all at once. The first ask's tries don't wait, as before.
- Zero is allowed, like the other pauses, and then only Make's time limit bounds the asks.
- The ceiling is 300 seconds, so a finished step is never held back longer than that by one pause.
- The start check counts 6 pauses, 3 tries for each of the two calls, against Make's time limit.
- It also refuses when those pauses and the install's limit aren't below the launch's limit, which
  the handoff didn't ask for: the launch could be removed during a pause and its work lost.

## Rules followed

- 5, 6: the flow and each stage's record are unchanged.
- 11, 28: each ask made and its reply are entries, by the same actors as before. A held ask is a call
  with no reply yet, and reaches no module (tested).
- 14, 15: the pause is a setting every instance has, and the server kit's example gives it.
- 19, 26: no new access; no path from an app.
- 20: a missing or bad pause, or one that doesn't fit, refuses at the start and is named (tested).
- 21: another work moves on during a pause, a restart only waits longer, and Make's time limit still
  raises work that's stuck (tested).
- 23, 25, 30: no secret is touched; what a call may act on, and its strict reader, are unchanged.
- 32: the range is 0 to 300, and one that can't be read refuses.
- 33, 34, 37: nothing new is run or installed; a model's commands and budget are unchanged.
- 35: the stop is read on each pass during a pause, and no ask is made under it (tested).

## Standards followed

- Code Brain 3, 5: no new logging, so no secret or body is logged; a refusal names settings only.
- Code Brain 4: no exception is swallowed.
- Infra Brain 2, 591-593: no secret or token in any file.
- Code standards: the existing `PausedReads` is reused, and there's no suppression comment.
