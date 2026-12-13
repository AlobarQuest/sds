Outcome: done

# Report: the round write's reply without the message, and the landlord credential's shape (piece L7b)

Worker W-572. Branch `hq/p2-s4-make-join-screens`, based on `origin/main` at `e207b76`. `origin/main` had nothing new when I
merged before pushing.

## What I built

1. **The reply drops the message.** `modules/github/round_write_call.py`: `ABOUT_KEYS` is the ask's `work`, `round`, `launch`, and
   `base`. `ASK_KEYS = ABOUT_KEYS | {"message"}` and `REPLY_KEYS = ABOUT_KEYS | {"answer"}`. `reply` writes `_about(asked)`, never the
   message. `read_reply` compares `_about_in(body)` with `_about(asked)`, with the same type checks as before (`_text`, `_whole`, so a
   round of `true` is still refused). A reply that holds `message` has keys that aren't the round write's, so it couldn't check. The
   ask is unchanged. The module docstring says the reply never holds the message, because the record holds it once, in the call's ask.
2. **The shape, declared once.** `checks/secret_shapes.py` holds `LANDLORD_CREDENTIAL`: `sdsl_` and exactly 43 characters of
   `[A-Za-z0-9_-]`. Before it is the OpenAI or Anthropic key's lookbehind (`(?<![a-z0-9-])`); after it is a lookahead that refuses any
   further base64url character, so a run of 42 or 44 isn't matched. `identity_and_secrets/landlord_replies.py` imports it, and its
   module docstring says the landlord generates the credential in this shape while it creates the instance (D-126). There is one
   pattern and no cycle: the checks foundation imports nothing from other areas, so the import runs from the landlord contract to the
   foundation, as `landlord_replies` already does for `json_object`.
3. **The screen knows it.** `SECRET_SHAPES` gains `("SDS landlord credential", LANDLORD_CREDENTIAL)` after the kinds copied from
   security-standards. The module docstring now says those kinds are the same as there and that SDS's own kinds follow them.
   `kinds_in`, `redacted`, the record's screen, the conveyor's `KINDS_OF_SHAPE`, and the record's conformance `KNOWN_KINDS` all read
   the list, so each knows the new kind with no further change.
4. **The caller refuses another shape.** `read_credential` returns "the landlord credential isn't of its shape" (fixed words, never
   the value) when the value doesn't `fullmatch` the pattern. Every ask treats it as it treats a credential that isn't there:
   couldn't check, with nothing sent.
5. **The three docstrings.** `orchestrator/kind_of_work.py`, `orchestrator/__init__.py` ("Gives out"), and `orchestrator/conveyor.py`
   (the Make paragraph) now say the following, as `next_move.py` and `make/stage.py` do at the base. When Make's "nothing was needed"
   line says the install changed nothing and the dependency was already at the approved version, the work ends quietly at Make, in
   any round. Verify and Release each get a "nothing was needed" line, Watch and report runs, and there's no alert (D-165). No code
   changed there.

## Scope amendments (HQ, 2026-12-13)

- **Question 1:** I added one line to `src/sds/record/secret_samples.py`, the landlord credential's sample
  `"sds" + "l_" + "b2" * 21 + "A"`, after the BWS sample, in `SECRET_SHAPES` order. Its last character is one a real 32-byte value can
  end in. Every test parametrized over `SECRET_SAMPLES` gained a case with no edit, and none failed. I added one value
  (`"sds" + "l_" + "a1" * 21 + "Q"`) and one id to `tests/checks/test_secrets_check.py`.
- **Question 2:** a credential of the shape can never be a DNS label, or hold a quote, a backslash, or a control character.
  - **Removed:**
    - `tests/identity_and_secrets/landlord/test_github_token.py::test_the_guard_refusing_a_body_that_holds_the_credential_couldnt_check`
    - `tests/identity_and_secrets/landlord/deploy/test_deploy.py::test_the_guard_refusing_a_body_that_holds_the_credential_couldnt_check`
    - `tests/identity_and_secrets/landlord/set/test_set.py::test_the_guard_refusing_a_body_that_holds_the_credential_couldnt_check`
    - `tests/identity_and_secrets/landlord/launch_run/test_rule_23.py::test_rule_23_a_run_whose_launch_name_is_the_credential_is_never_sent`
    - `tests/identity_and_secrets/landlord/launch_run/test_rule_23.py::test_rule_23_a_close_whose_launch_name_is_the_credential_is_never_sent`
    - `tests/identity_and_secrets/landlord/launch_run/test_rule_23.py::test_rule_23_a_remove_whose_launch_name_holds_the_credential_is_never_sent`
    - `tests/identity_and_secrets/landlord/test_github_token.py::test_the_guard_refusing_a_credential_no_header_can_hold_couldnt_check`
  - **Added** to the new test's list of values that aren't of the shape: `"landlord-made-up-x9"` (a launch name's shape) and
    `CREDENTIAL[:-1] + "\x7f"`, both built at run time.
  - **Kept, with the shaped `CREDENTIAL` placed and the quote or backslash mark moved into the free text right after it, with no
    assertion changed:** `launch/test_rule_23.py::…a_work_holding_the_credential…`,
    `launch_run/test_rule_23.py::…a_command_argument_holding_the_credential…`, and
    `set/test_rule_23.py::…a_value_holding_a_credential_json_would_escape…`.
- **Other test changes, all within the handoff's allowance:**
  - `tests/identity_and_secrets/landlord/conftest.py`: `CREDENTIAL` is now of the shape, joined at run time (the placed value).
  - `tests/modules/github/round_write/test_rule_25.py`, `test_round_write_call.py`, and `test_rule_30.py`: the reply's keys. The
    rule-25 test compares the four keys the reply repeats, not a `RoundAsk` built with the reply's `message`. Rule 30's
    "another message" case became "a message", and "the ask's message" was added.

## Tests (written first, committed before the code)

Commits, in order:
- `4365187` (tests)
- `566cf62` (the rule-25 reply-keys test)
- `4509d30` (code)
- `0e9ef17` (docstrings)

The new tests:
- **Rule 23, the record** (`tests/record/test_rule_23.py`):
  - An entry holding a value of the shape is refused, in memory and on PostgreSQL. The refusal names `SDS landlord credential` and
    never the value, and nothing is added.
  - `redacted` replaces the value with `<SDS landlord credential>`.
  - Eight near-misses aren't matched, alone or inside text: another prefix, a prefix in capitals, 42 characters, 44 characters,
    padded, after a letter, after a dash, and before an underscore.
  - The shape is found bare, inside spaces or quotes, after `token=`, and after `MYKEY_` or `MYKEY`.
- **Rule 30 and rule 23, the caller** (`tests/identity_and_secrets/landlord/test_rule_30.py`, `test_rule_23.py`):
  - For each of the caller's 8 asks (GitHub token, deploy, set, start, remove, run, close, read) and 12 values not of the shape, the
    answer is couldn't check with "isn't of its shape", nothing is sent, and the source is read once.
  - The reason, `str`, and `repr` never hold the value.
  - A placed credential of the shape is sent in the Authorization header for each ask.
- **The round write's call:**
  - No reply, for any answer, holds `message` or the ask's message text.
  - `read_reply` refuses a reply holding a `message` (another, or the ask's own), and one whose work, round, launch, or base differs
    (those cases were already there).

## Checks run

- Area and in-memory runs while building: `tests/modules`, `tests/make`, `tests/identity_and_secrets`, `tests/checks/test_secrets_check.py`,
  and `tests/record/test_secret_screen.py` gave 6,672 passed. `ruff check` and `ruff format --check` are clean.
- **PostgreSQL on this host.** I created `sds_test_hq_w_572` and dropped it at the end. This Linux host trusts only `devon` over TCP, and
  each per-test role needs a password, so every PostgreSQL-backed case fails here on `fe_sendauth`. W-533 and W-535 reported the
  same. Those cases are proven by CI.
- **Final `make check`:** see the last section.

## Reviews

- **`code-standards risk`:** `high-risk` (secrets and auth path matches), so I ran both reviews.
- **`/code-review` (high)** gave three findings, and I changed nothing for them:
  1. *Important:* the screen misses a credential glued to further base64url characters, or preceded by a lowercase letter. This is
     the bound the handoff asks for ("bounded so it isn't read inside a longer word … as the OpenAI pattern's lookbehind does").
     It's listed under concerns for HQ.
  2. *Nit:* `test_rule_23.py` imports helpers from `test_rule_30.py`. Moving them into `conftest.py` would make the area's top
     conftest import the sub-conftests, which import it, so that's a cycle. Importing from another test file has precedent
     (`tests/change_manager/test_merged_but_not_deployed.py`).
  3. *Nit:* coverage of the removed tests. HQ approved these removals. The launch-name checks they covered can't be reached now
     (see concerns).
- **`vendor-review`** (Claude and Codex; agy off by configuration) gave two kept findings and no dropped ones:
  - **[high, codex] Stored round-write replies become unreadable after upgrade.** Label: **reproduced**. `read_reply` refuses a
    reply that holds `message`, so a reply written by the previous version is couldn't check. The repro
    `test_a_reply_written_by_the_previous_version_is_read` fails with `AssertionError: refused`. That is the behavior the handoff
    requires (step 1). The upgrade case would only matter if an instance had recorded a round write's reply. The instance's
    `MakeStage` isn't wired yet (out of scope here), and sds isn't deployed. Listed under concerns.
  - **[low, claude] The trailing bound misses a glued credential.** Label: **reproduced**. `test_glued_credential_is_missed` fails:
    `kinds_in('sdsl_' + 'A'*43 + '_retry') == []`. This is the same trade-off as code-review's finding 1.
  - **Verdict:** Codex `needs-attention`, Claude `approve`. **The vendor review didn't approve:** Codex flagged one finding, which
    I've left to HQ because it's the handoff's own requirement.
  - The handoff asked for the review directory to be under the worktree, but `review-prepare` refuses that (`--out must be outside
    the repository`). I used its default, `~/.cache/code-standards/review/vendor-review-ukmclzsu`, with the repros in `repro/` there.
    Nothing from it is in the worktree.
- **Command:** `PYTHONPATH=. uv run pytest -q -p no:cacheprovider <dir>/repro/test_repro.py` gave 2 failed.

## Files changed

Source:
- `src/sds/modules/github/round_write_call.py`
- `src/sds/checks/secret_shapes.py`
- `src/sds/identity_and_secrets/landlord_replies.py`
- `src/sds/record/secret_samples.py` (the one line, by amendment)
- `src/sds/orchestrator/kind_of_work.py`, `src/sds/orchestrator/__init__.py`, `src/sds/orchestrator/conveyor.py` (docstrings only)

Tests:
- `tests/modules/github/round_write/` (`test_round_write_call.py`, `test_rule_25.py`, `test_rule_30.py`)
- `tests/checks/test_secrets_check.py`
- `tests/record/test_rule_23.py`
- `tests/identity_and_secrets/landlord/`: `conftest.py`, `test_rule_23.py`, `test_rule_30.py`, `test_github_token.py`,
  `deploy/test_deploy.py`, `set/test_set.py`, `set/test_rule_23.py`, `launch/test_rule_23.py`, `launch_run/test_rule_23.py`

## Self-review

- **The pattern has one home.** `LANDLORD_CREDENTIAL` is in `secret_shapes.py`. `read_credential` uses `fullmatch` on the same
  object. The screen uses `search`. There is no second copy, and no alias.
- **Test values.** Every test value of the shape is joined at run time, and no tracked file holds a whole one.
- **The caller's refusal** sits after the existing not-there and couldn't-check answers, so a source that fails still names only the
  error's type. The reason is fixed text.
- **Reading a reply** still uses the same type checks for the four keys it compares, so a round of `true` is still refused.

## Concerns

1. **The screen's bounds (for HQ to decide).** A real credential followed directly by `[A-Za-z0-9_-]`, or preceded by `[a-z0-9-]`,
   isn't matched, so the record's screen and `redacted` would let it through. The handoff asked for this bound. The landlord
   caller's exact-value scrub still covers its own replies. Dropping the lookahead would flag 44+ runs that begin `sdsl_`, which
   would be safe and rare.
2. **Replies already recorded with `message`.** These become couldn't check (Codex, reproduced). That's harmless today, because no
   instance records Make's call yet. If any instance has recorded one before this ships, it needs a decision.
3. **Unreachable code in `identity_and_secrets/landlord.py`** (build quality 6; outside my files, as HQ said):
   - The launch-name `_holds` checks at lines 357, 387 (its launch part), 410, and 428 can't be reached by a credential that
     `read_credential` gives. A launch's name is a DNS label, and the shape holds `_`.
   - The JSON-escape comments at 285, 334, and 385 no longer apply, because a credential of the shape holds no quote or backslash.
     Looking at the free text before encoding is still correct.
   - HQ scopes their removal.
4. **No standards gaps.** The handoff's standards covered the concerns this touched (secrets, couldn't check). I added no logs.
5. **HQ's file.** `docs/superpowers/reports/p2-s4-make-join-screens-question-answered.md` is HQ's file in this worktree. I left it
   untracked and out of the PR, so the PR holds no question file.

## Rules followed

- **5 (the flow runs one way):** no change to the flow. The docstrings describe the existing quiet end at Make.
- **6 (every stage is accounted for):** the docstrings now state that Verify and Release each get a "nothing was needed" line when
  Make ends the work quietly, as the code does.
- **11 (the record names who acted):** unchanged. The round write's call is still the GitHub module's reply.
- **12 (an instance holds only its own client's secrets):** unchanged. The shape is the same for every instance; the value is each
  instance's own.
- **18 (no instance holds the full hosting credential):** unchanged. This piece is only about how the landlord credential is placed.
- **21 (work never waits silently):** a credential of the wrong shape is couldn't check, as a missing one is. The caller doesn't
  hang, and the step can be retried safely.
- **23 (a secret never appears on a command line, in a log, or in the record):** the record's screen now refuses the landlord
  credential's shape and names only its kind. `redacted` replaces it. The caller's refusal never holds the value. The round write's
  reply no longer repeats the ask's message, so there is one place for that text, not two. Every test value is built at run time.
- **25 (a module acts only on what its piece of work names):** the reply is still checked against the ask's work, round, launch, and
  base, and its branch against the round's.
- **28 (SDS only adds to the record):** unchanged. A refused entry adds nothing (tested).
- **30 (everything from outside is checked before use):** the placed credential is checked against its declared shape before any
  ask uses it. A reply holding a `message` is refused.
- **34 (Make can't change what Verify checks):** no change.
- **35 (the Warden's stop outranks everything):** no change.
- **37 (a model's work has a budget):** no change.

## Build qualities

1. **Every fact has one home:** one pattern, `LANDLORD_CREDENTIAL`, read by both the screen and the caller. The message has one copy
   in the record, the ask's.
2. **"Couldn't check" is never "fine":** a wrongly shaped credential and a reply holding `message` are both couldn't check.
3. **One part does one job:** the shape is in the shapes list, the refusal is in `read_credential`, and the reply's keys are in the
   call's contract.
4. **Parts talk through a stated contract, and something checks it:** the caller refuses any credential not of the landlord's
   declared shape, so the screen's knowledge is guaranteed (tested for every ask).
5. **Tests prove behavior, and they run:** the tests were written first and failed before the code. The PostgreSQL cases run in CI.
6. **Nothing dead stays:** I removed the tests whose inputs the shape now rules out. The unreachable checks in `landlord.py` are
   listed for HQ, because that file is outside this piece.
7. **A document says what the code does:** the module docstrings of `round_write_call.py`, `secret_shapes.py`, and
   `landlord_replies.py`, and the three orchestrator docstrings, say what the code does at this commit.
8. **A standard that matters is checked by a machine:** the repository's secrets check now also scans for the landlord shape.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** no reason, refusal, or assertion message holds a credential's value. Tests check
  `reason`, `str`, and `repr`.
- **Code Brain 4 (never silently swallow an exception):** the wrong shape is a named couldn't check. No new `except` was added.
- **Code Brain 3 (structured logs):** no log line added.
- **Security standards:** no token is written whole in a tracked file. Test values of the shape are joined at run time. The
  repository's secrets check passes (see below).
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff is clean, `make check` is the gate, and tests were written before
  code in separate commits.

## Final `make check`

**CI, on the PR (#214), run 49095307549 at `36aeaa2`** (the commit that added this report): `make check` passed in 9m1s. From the
log:

- `tests: passed (16628 tests collected, 16628 passed` (#213's head had 16,345)
- `recorded failures: 0 failed`
- `areas: passed (1250 files of code)`
- `words: passed (1259 files)`
- `secrets: passed (1493 files, and 3115 versions of files and 247 commits)`
- `secret files: passed (3 patterns of secret files)`
- `all checks: passed`

**Locally on `36aeaa2`**, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_572` (dropped afterwards):

- lint, format, types, areas, words, secrets, secret files, pins, exception text, and recorded failures (`0 failed`) all passed.
- `tests: failed (16628 tests collected, 15454 passed)`. The 1,174 that didn't pass are this host's PostgreSQL logins: the per-test
  roles have no password, and TCP is trusted only for `devon`. The log holds 14,052 `fe_sendauth` lines. CI, with a working
  database, passed all 16,628.

The later commit that added this section changes only this report.
