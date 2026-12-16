Outcome: done

# B1, Make for a change (continues W-596)

W-596 stopped on the usage limit with its B1 work uncommitted. I applied its tree here, finished it, fixed what the reviews found, and committed tests before code.

**Built.** The model station (`modules/model_station/`) has one contract and two adapters. `AnthropicApi`: the client's key goes only in `x-api-key`, and cost is cents (usage × the price settings). `ClaudeSubscription`: `claude -p`, JSON output, `--tools ""`, strict MCP, `--safe-mode`, an empty HOME; the token goes only in the child's environment, and cost is tokens. Each adapter reads its secret through `model_secret.py` at each send. The model loop (`make/model_loop.py`, `model_actions.py`, `attempt.py`, `change.py`) runs one launch per attempt, closes its network before the first command, and reads each reply strictly as one action: write, run, or done. It refuses an off-list path or a disallowed command before the landlord is asked. A malformed reply ends the attempt. On done, the GitHub module writes the round's commit. Rule 37: `Budget` holds `model_attempts`, plus `model_cost` (cents) or `model_token_limit` (tokens). New settings: `model_way`, `model_name`, both prices, the token limit, and `model_secret`. The image pins `claude` 2.1.348 by sha256. The recorded failures for rules 13 and 37 are removed.

**Fixed after W-596.** Two long lines, the listed word "unit" (×3), and a pyright error: `tests/orchestrator/conftest.py` gets a `joined` map. The reviews found more, each reproduced, then fixed: secret-shaped command output reached the model (now replaced, and the whole output is checked before the cut); a run answered with the network open was accepted; usage with no input or output count was costed as free; retry launch numbers could collide.

## Checks
- **CI on PR #236: `make check` passed** (database tests included); the `sds-instance` image built, which checks the CLI's sha256.
- Locally, `make check` passed for lint, format, types, areas, words, secrets, pins, and exception text. Tests that log in to PostgreSQL over TCP failed on `fe_sendauth: no password supplied`; this machine's setup, not this change. No other test failed. Make, model station, and rules 13 and 37: 424 passed.
- `code-standards risk`: high-risk (secrets), so I ran `vendor-review` (Claude and Codex; agy off by configuration) and `/code-review`.

## Concerns
- When the budget is used up, the next attempt still starts a launch before the conveyor refuses its model call. The landlord's time limit removes it. A fix needs model spend at the stage, and `Given` drops each reply's cost, which is W-594's area. `change.py` documents it.
- One send can overspend; it's checked before the send. `is_overspent` then stops the work.
- Model-loop replies are cached in memory, so sends made before a restart mid-attempt aren't counted.
- Touched outside the listed files: `instance/outside.py` (builds the adapter) and `secret_store/station.py` (the write and run asks passed on).

## Calls
- Cost is counted in the way's own unit, cents or tokens; `budget_cost` picks which.
- Cache tokens are priced at the input price, since the handoff gives two prices.
- A refused path or command is told back to the model; the 60-turn and cost caps bound it.
- A command's time limit is the install time-limit setting.
- No code default for the model; instance settings name `claude-sonnet-5-5`.

## Rules followed
- 5, 6: Make goes on to Verify. The done line names the candidate and what happened to the launch.
- 11, 28: replies come from the named model or module actor; the work only adds entries.
- 12, 13: the secret comes from the client's own other project. The model sees no secret, and secret-shaped output is held back (`test_rule_13`).
- 14, 15, 32: a model way is a setting; every setting narrows.
- 19, 26: the loop reaches into the launch; only the secret store station holds the landlord caller.
- 20: a bad model setting refuses start and is named (`test_rule_20`).
- 21: landlord steps are numbered; a call's reply is cached, so a retry is safe.
- 22: the model acts only in the launch; GitHub writes the commit and Verify judges it.
- 23: the key goes only in its header, and the token only in the child's environment (`test_rule_23`).
- 25: removal names its launch; writes are limited to the version's paths.
- 30: model, vendor, and CLI replies are all read strictly.
- 33: the CLI is pinned by version and sha256.
- 34: only allowed commands run, with the network closed, and only the listed paths are written.
- 35: the conveyor's stop applies before each step.
- 37: attempts and cost are checked before each model call (`test_rule_37`); see the concerns.

## Standards followed
- Code Brain 5: nothing secret is logged; every reason is fixed words.
- Code Brain 4: each `except` maps to couldn't check or malformed, with a comment saying why.
- Code Brain 3: structlog with the instance's JSON renderer.
- Infra Brain 2, 591–593: no secrets; test secrets are built at run time; the secrets check passed.
- Infra Brain 211: the PR targets `main`.
- Roads (lint, CI gate, testing): ruff, pyright, and pytest pass through `make check`.
- Secrets quickstart: each secret is read from the store when it's used, never from argv or a file.
