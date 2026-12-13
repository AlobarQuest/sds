Outcome: done

# Report: the landlord caller's checks that the credential's shape made dead (follow-up to L7b)

Branch `hq/p2-s4-landlord-caller-cleanup`, based on `origin/main` at `54b5c7d` (sds #214). `origin/main`
hadn't moved when I merged it before the final push.

## What I built

Before I removed anything, I checked at the base that the guard sees each body's credential bytes. `set_body`,
`StartAsk.body()` and `RunAsk.body()` each return a dict, and `_send` encodes it with
`json.dumps(body).encode()`. The credential's shape is `sdsl_` and 43 characters of `[A-Za-z0-9_-]`, and none
of those characters is one `json.dumps` escapes, so they reach the body as they are. The guard's `_judge_body`
(`outbound.py`) refuses a body that holds a held secret's bytes before it sends anything. `_send` turns that
refusal (`Refused`) into couldn't check.

1. **New rule 23 tests first (commit `24d9ce2`).** These tests are separate from the code change:
   - a set whose value holds a credential of the shape;
   - a start whose work id holds one;
   - a run whose command argument holds one.

   Each places `"sds" + "l_" + "A" * 43` as the credential, built at run time, and checks three things: the
   answer is couldn't check, nothing is sent, and the answer's repr and reason show neither the value nor the
   credential. They passed before the removal, and they pass after it.
2. **Removed from `src/sds/identity_and_secrets/landlord.py` (commit `ab4a622`):**
   - **Launch-name checks that can't be reached.** A name is `RESOURCE_NAME`, which holds no `_`. Every
     credential holds `_`.
     - `remove_launch`'s `_holds(credential, launch)` and its return.
     - `close_network`'s, and its return.
     - `read_out`'s, and its return.
     - `start_launch`'s check of `answer.launch`, with its comment. `StartAnswer` gives a launch only when it's
       a name.
     - the constant `_NAME_HOLDS_IT`.
   - **Free-text pre-checks that repeat the guard**, with their "JSON escapes" comments:
     - `set_variable`'s value check;
     - `start_launch`'s work-id check;
     - `run_in_launch`'s `_holds(credential, launch, *asked.command)`. This also removes its `launch` part, so
       `run_in_launch` keeps no pre-check.
   - `_holds` stays: the output check and `_read_holds` still use it. `scrub` stays: every reason uses it.
     Nothing else imported is left unused. Ruff reports none.
   - The module docstring stays as it is. It says the credential "goes only into the Authorization header,
     through the outbound guard, and is scrubbed from every reason", which is still true.
3. **Tests, in the same commit as the code they follow:**
   - **Removed:** `tests/identity_and_secrets/landlord/launch/read/test_rule_23.py::test_rule_23_a_launch_name_that_holds_the_credential_is_never_sent`.
     It's the vacuous test the handoff names, and Ruff then removed the `SecretValue` import it had been the
     only user of.
   - **Docstrings corrected, words only:** `launch/read/test_rule_23.py` ("A read whose launch name holds it
     is never sent." is removed) and `launch_run/test_rule_23.py` (now "A run whose command argument holds it
     is never sent.", with no mention of launch names).
   - **Assertion changes (the pre-authorized kind).** Five assertions on the pre-check's reason text
     (`"holds the landlord credential" in reason`) are removed. Each test keeps its outcome assertions:
     couldn't check, `landlord.sent == []`, and the credential not shown.
     - `set/test_rule_23.py::test_rule_23_a_value_holding_a_credential_json_would_escape_is_never_sent`
     - `launch/test_rule_23.py::test_rule_23_a_work_holding_the_credential_is_never_sent`
     - `launch_run/test_rule_23.py::test_rule_23_a_command_argument_holding_the_credential_is_never_sent`
     - `set/test_set.py::test_a_value_that_holds_the_credential_couldnt_check_and_sends_nothing`: the reason
       text assertion became `assert CREDENTIAL not in repr(result)`, so it checks that the value isn't shown.
     - `launch/test_start.py::test_a_work_that_holds_the_credential_couldnt_check_and_sends_nothing`: the same
       change.

   When I first ran the suite after the removal, the reason-text assertion was the only thing that failed
   (16 test cases). The guard's reason, "the guard refused the ask: the body holds a secret's value, which
   goes only in its own header", holds no value.

### Every check and test removed

- **Checks:** `_NAME_HOLDS_IT`; the launch-name `_holds` in `remove_launch`, `close_network` and `read_out`;
  the `answer.launch` check in `start_launch`; the pre-checks in `set_variable` (value), `start_launch` (work
  id) and `run_in_launch` (launch and command).
- **Test:** `test_rule_23_a_launch_name_that_holds_the_credential_is_never_sent`.

## Tests and checks run

- `uv run pytest tests/identity_and_secrets/landlord`: 2,375 passed after the change. The three new tests
  also passed before the removal.
- `uv run pytest --collect-only`: **16,630 tests collected**. That's 16,628 on #214's head, plus 3 new tests,
  minus 1 removed.
- `make check`, full suite, with `SDS_TEST_DATABASE` set to my own database `sds_test_hq_w_573`: see the
  final section, which gives the commit it ran on.
- `code-standards risk`: **high-risk**. The secrets rule matched all 7 changed files.
- `/code-review` (medium): no bugs, two nits, below.
- `vendor-review`: Claude and Codex ran, and agy was off by configuration. Both seats finished, so the review
  is complete for the seats that ran.
  - Claude: approve.
  - Codex: needs-attention, with one high finding: "Start can return the landlord credential as part of a
    launch name" (`landlord.py:329-330`).
  - I tried to reproduce the finding and couldn't, so it's labelled **cited**:
    - A test outside the repo sent the stand-in landlord start replies whose `launch` was the credential, the
      credential with `a-` before it, with `-z` after it, lowercased, and with `x` on both ends. All 5 gave
      couldn't check with no launch. A sixth test confirmed that no such text `is_a_name`.
    - Why: `StartAnswer.__post_init__` refuses STARTED unless `is_a_name(launch)`, and `RESOURCE_NAME` has no
      `_`, while every credential holds `sdsl_`.
    - I copied the file into the repo for one run so it could use the repo's fixtures, then deleted it at once.
      It was never committed.
  - **Approval:** I read the finding as refuted. I made no change for it, and so vendor-review didn't approve
    on its own terms. Codex's verdict stands as needs-attention on a finding I couldn't reproduce.

## Files changed

- `src/sds/identity_and_secrets/landlord.py`
- `tests/identity_and_secrets/landlord/set/test_rule_23.py`, `set/test_set.py`
- `tests/identity_and_secrets/landlord/launch/test_rule_23.py`, `launch/test_start.py`
- `tests/identity_and_secrets/landlord/launch/read/test_rule_23.py`
- `tests/identity_and_secrets/landlord/launch_run/test_rule_23.py`
- this report

## Self-review

- **The guard path is now the only refusal.** It refuses with `Refused`, and `_send` turns that into a named
  couldn't check. It's tested by the three new tests and by the existing mark-parametrized ones, which use the
  conftest `CREDENTIAL`, also of the shape, and still pass.
- **Nit 1 (code review), not done.** The existing tests parametrized over `'"'` and `'\\'`, including
  `..._json_would_escape_...`, no longer test escaping. The mark now sits after a whole credential, and the
  guard finds the credential's bytes anyway. The handoff allows rewording only where a test says a launch's
  name could hold the credential, so I left these names and parameters alone. A later piece could rename them
  or drop the mark.
- **Nit 2 (code review), not done.** The edited tests no longer show which couldn't check ran. Asserting the
  guard's reason text would be another match on reason text, and the handoff asks for the outcome. With a good
  placed credential and the stand-in landlord, the guard is the only path that sends nothing and couldn't
  check.

## Concerns

- **The vendor-review directory.** The handoff asked for it under the worktree, but `review-prepare` refuses
  that (`--out must be outside the repository`). I used a fresh directory under
  `~/.cache/code-standards/review/` (`vendor-review-i71eqajz`). It's still there: the permission rules denied
  my `rm -rf` of it, and I didn't try another way. HQ or Devon can remove it.
- **The reproduction file.** It ran once from inside the worktree's tests folder (see above) and was removed
  straight away.
- **Tests and code in one commit.** The test changes that follow the removal (assertions, the removed test,
  docstrings) are in the code commit, because they can't pass, or are only true, without it. The new tests
  that guard the code were committed first, on their own.

## Rules followed

- **5, the flow runs one way:** doesn't apply. No stage flow is touched.
- **6, every stage is accounted for:** doesn't apply. No stage records are touched.
- **21, work never waits silently:** each ask is still safe to repeat, and each one still sends at most one
  POST.
- **25, a module acts only on what its piece of work names:** every ask's permit and body are unchanged.
- **30, everything from outside is checked:** the reply checks are unchanged, including `StartAnswer` taking
  only a name, the run output check, and the read-out check. The check on the placed credential's shape is
  the one that made the removed checks dead.
- **9, 10, 27, 34, 36:** don't apply. Verify, Release, and Make's commands are untouched.
- **11, the record names who acted, and 28, the record is only added to:** don't apply. The record isn't
  touched.
- **37, a model's work has a budget:** doesn't apply.
- **12, an instance holds only its own client's secrets, and 18, no instance holds the full hosting
  credential:** unchanged. The caller still reads the instance's own landlord credential at each ask.
- **23, a secret goes from the store to the thing that uses it:** the credential still goes only into the
  Authorization header. A body that holds it is refused by the guard before it's sent. The three new
  `test_rule_23_*_of_its_shape_is_never_sent` tests prove this through the real guard, including that no
  reason or repr shows it.
- **35, the Warden's stop outranks everything:** doesn't apply.

## Build qualities

1. **Every fact has one home:** the refusal of a body that holds the credential now lives only in the guard.
   The three pre-checks that copied it are gone.
2. **Couldn't check is never fine:** a guard refusal is still couldn't check, through `_send`.
3. **One part, one job:** each ask is shorter, and the caller no longer judges bodies.
4. **Parts talk through a stated contract:** the guard's contract, that it refuses a body holding a held
   secret, is what the new tests check.
5. **Tests prove behavior, and they run:** the vacuous read test is removed. The new tests passed before the
   removal and after it.
6. **Nothing dead stays:** the unreachable checks and `_NAME_HOLDS_IT` are removed.
7. **A document says what the code does:** the "JSON escapes" comments and two test docstrings that described
   dead behavior are removed or corrected.
8. **A standard that matters is checked by a machine:** the secrets standard is still checked by the guard
   and by the rule 23 tests.

## Standards followed

- **Code Brain 5 (BLOCK), never echo secrets:** each new test asserts that neither the credential nor the value
  that holds it is in the answer's repr or reason. The guard's reason names no value.
- **Code Brain 4 (BLOCK), never swallow an exception:** the guard's `Refused` is still caught only in `_send`,
  where it becomes a named couldn't check reason.
- **Code Brain 3 (BLOCK), structured logs:** not touched. No logging is added.
- **BWS secret-handling standards:** no real credential is used. The test credential is assembled at run time,
  so no file holds a whole one. No network call is made.

## Final make check

### CI: passed

`make check` in CI on PR #215 at commit `b213468` passed: GitHub Actions run 49104358431, 9m19s. These are
the lines from the CI log:

```
lint: passed (1249 Python files)
format: passed (1249 Python files)
types: passed (1249 Python files)
tests: passed (16630 tests collected, 16630 passed: ...)
recorded failures: 0 failed
areas: passed (1250 files of code)
words: passed (1259 files)
secrets: passed (1494 files, and 3126 versions of files and 246 commits)
secret files: passed (3 patterns of secret files)
pins: passed (53 locked dependencies and direct requirements)
exception text: passed (1249 files of Python)
all checks: passed
```

### Locally: the database tests couldn't run

Locally, at the same commit `b213468`, the non-database checks passed:

- lint, format, types, `recorded failures: 0 failed`, areas, words, secrets, secret files, pins, and
  exception text;
- 15,456 tests.

The database-backed tests couldn't run, so `tests` failed. They make passwordless roles and log in as them
over TCP to `localhost`. This machine's PostgreSQL asks for a password over TCP, and the harness refuses a
host-less socket address (`SDS_TEST_DATABASE has to name a host`).

Every local failure was the database login: 2,342 `OperationalError`s, plus
`tests/checks/test_make_check.py::test_the_clean_tree_is_passed`. That one runs `make check` on a copy, so the
same login fails inside it. None comes from this change. I didn't change the server's `pg_hba`.

To try it, I made a throwaway local login role (`sds_test_hq_w_573_runner`) with a random password that was
held only in the command's environment. I dropped it straight after.

**For HQ:** the local `make check` needs trust auth on localhost TCP, which this machine's PostgreSQL doesn't
have. Earlier workers' reports used `postgresql://localhost/...` without a password, so the setup may have
changed.

### Cleanup

- The test database `sds_test_hq_w_573` is dropped.
- The vendor-review directory is not deleted. The permission rules denied it; see Concerns.
- No throwaway files are left in the worktree.
