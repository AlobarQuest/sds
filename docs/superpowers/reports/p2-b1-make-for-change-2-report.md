Outcome: done

# B1, Make for a change (continues W-596)

W-596 built most of B1 and stopped on the usage limit with nothing committed. I brought its tree over
(patch plus untracked files), finished it, fixed what the reviews found, and committed with the tests
first.

## What was built
- **Model station** (`src/sds/modules/model_station/`): one contract (`contract.TalksToAModel`, send a
  conversation and get the reply and its cost) and two adapters. `AnthropicApi` is the client's own key:
  one POST to `/v1/messages` through the outbound guard, with the key only in `x-api-key`, and the cost
  in cents from usage × the price settings. `ClaudeSubscription` is the Warden's subscription:
  `claude -p` with JSON output, `--tools ""`, `--strict-mcp-config`, `--safe-mode`, no slash commands
  and no session, in an empty temporary HOME. The token goes only in the child's environment, and the
  cost is counted in tokens. Each adapter reads its secret (`identity_and_secrets/model_secret.py`)
  from the client's other project at every send.
- **Model loop** (`src/sds/make/model_loop.py`, `model_actions.py`, `attempt.py`, `change.py`,
  `launch_calls.py`): each attempt runs in its own launch at the round's base, after the network is
  closed. Each model reply is read strictly as one action: write, run, or done. A path that isn't one
  the change may touch, and a command `allowed_commands` refuses, are both turned away before anything
  reaches the landlord. A malformed reply ends the attempt. On "done", the GitHub module writes the
  round's one commit.
- **Rule 37:** the conveyor's `Budget` checks attempts and cost before each model call, using
  `model_attempts` and either `model_cost` (cents) or `model_token_limit` (tokens). The loop also holds
  itself to the cost it's told is left.
- **Settings** (`run_settings.py`): `model_way`, `model_name`, `model_input_price`,
  `model_output_price`, `model_token_limit`, `model_secret`. A bad value refuses start and names the
  setting (rule 20).
- **Image:** the instance image pins the `claude` CLI 2.1.348 by sha256 (`ADD --checksum`).
- The `recorded_failures.toml` entries for rules 13 and 37 are removed; both tests pass.

## Fixes after W-596's tree
- Checks: two long lines, the listed word "unit" (×3), and a pyright error in the test flow. I added a
  `joined` map to `tests/orchestrator/conftest.py`'s flow so a real `MakeStage` can be joined.
- Vendor review (Claude + Codex; agy off by configuration), all reproduced, then fixed:
  - Command output with a secret's shape reached the model. It is now replaced with fixed words, and
    the whole output is checked before it's cut (the cut-before-check case came from `/code-review`).
  - A run that answered with the network open was accepted.
  - A usage with no input or output count was costed as free.
- `/code-review`: a retry's first launch number could equal the number of the extra launch from the
  attempt after the budget's last one. Retries are now spaced by `MODEL_ATTEMPTS.highest + 1`.

## Checks
- **CI on PR #236: `make check` passed** (9m27s, database tests included), and the `sds-instance`
  image built, which verifies the `claude` CLI's sha256.
- `make check` locally (`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_599`): passed for
  lint, format, types (1436 files), areas, words, secrets, secret files, pins, image pins, and
  exception text. Tests: failed, but only in tests that log in to PostgreSQL over TCP:
  2352 × `fe_sendauth: no password supplied` at 127.0.0.1 (record, web, intake, decide,
  `test_start`, and `test_make_check`'s clean-tree copy). This machine's PostgreSQL wants a password
  there. No failure is outside those. CI's database runs them.
- Make, the model station, and rules 13/37: `pytest tests/make tests/modules/model_station
  tests/orchestrator/make_for_a_change` gives 424 passed. `recorded failures` lists only the
  landlord's rule 33 entry, which belongs to another worker.
- `code-standards risk`: high-risk (secrets: `instance_secrets.py`, `secret_store/station.py`,
  `model_secret.py`), so I ran both `vendor-review` and `/code-review`.

## Concerns
- **One launch past the budget.** When the budget is used up, the next attempt still starts a launch
  before the conveyor refuses its model call. Make never uses that launch, and the landlord's time
  limit removes it. A fix needs the stage to see the model's spend, but `Given` drops each reply's
  cost (`stage_contract`, W-594's area). Documented in `change.py`.
- **A send can overspend.** The budget is enforced before each send, so one send can go past it.
  The conveyor's `is_overspent` then stops the work. Codex rated this high.
- **Restarts.** Replies from the model loop are cached in memory. After a restart mid-attempt, the
  sends made before the restart aren't counted.
- Files outside the listed areas: `src/sds/instance/outside.py` (builds the adapter) and
  `src/sds/modules/secret_store/station.py` (passes the write and run asks on to the landlord). The
  areas are the same ones the handoff names. `tests/orchestrator/conftest.py` got the `joined` hook.
- Not covered by the handoff's standards: the CLI's download URL and checksum come from Anthropic's
  release manifest. CI's image build checked the checksum.

## My calls
- Rule 37's cost is in cents on the client's key and in tokens on the subscription. `budget_cost`
  picks one, so the budget holds one unit.
- Cache tokens are priced at the input price. The handoff gives two prices.
- An off-list path or a refused command is told back to the model and doesn't end the attempt. The
  60-turn cap and the cost cap bound it.
- Each command's time limit is the install time-limit setting. No new setting.
- The model name has no code default (no setting has one). Instance settings should set
  `claude-sonnet-5-5`.

## Rules followed
- 5: Make goes on to Verify only. Nothing returns to Decide.
- 6: Make's done line names the candidate and what happened to the launch.
- 11: replies are recorded as the model actor named by `model_name`, and module replies by module.
- 12: the model secret is read from this client's own other project.
- 13: the model gets only the version, fixed words, paths and output with secret shapes held back.
  `test_rule_13` covers this in both test locations.
- 14: both ways are chosen by settings. No code is specific to one instance.
- 15: no change to instance creation beyond settings.
- 19: the loop reaches into the launch. Nothing reaches back.
- 20: a bad model setting refuses start and names it (`test_rule_20`).
- 21: each step is safe to run again: landlord steps are numbered, and reply caching makes a call idempotent.
- 22: the loop only writes to and runs commands in the launch. The GitHub module writes the commit,
  and Verify judges it.
- 23: the key goes only in its header and the token only in the child's environment. Neither appears
  in argv, logs, or the record (`test_rule_23`).
- 25: removal names its launch. Writes are limited to the paths the change may touch.
- 26: only the secret store station holds the landlord caller.
- 28: the work only adds entries.
- 30: model replies, vendor replies and CLI output are all read strictly. Anything else is couldn't
  check, or the attempt is malformed.
- 32: every new setting narrows the code's range.
- 33: the CLI is pinned by version and sha256 (`test_rule_33`).
- 34: commands are limited to the member's allowed ones and run only with the network closed.
  Writes are limited to the change's paths.
- 35: the conveyor's stop still applies before each step.
- 37: attempts and cost are enforced before each model call (`test_rule_37`). See the concerns
  above.

## Standards followed
- Code Brain 5: no secret, header or request body is logged. Each reason is fixed words.
- Code Brain 4: every `except` returns couldn't check or malformed, with a comment saying why.
- Code Brain 3: structlog with fields only, the repo's JSON logging.
- Infra Brain 2, 591–593: no secrets or env files. Test secrets are built at run time.
  The secrets check passed.
- Infra Brain 211: the PR targets `main`.
- linting-formatting / ci-gate / testing-strategy: ruff, pyright and pytest pass through `make check`.
- Secrets quickstart: each secret is read from the store at use and never placed in a file or argv.
