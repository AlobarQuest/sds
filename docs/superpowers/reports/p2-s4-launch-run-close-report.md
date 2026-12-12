Outcome: done

# Report: the landlord's launch asks, run one command and close the network (D-163 A, D-164 D; piece L2)

Branch `hq/p2-s4-launch-run-close`, from `8a3797a` (sds #194). `origin/main` hadn't moved when I
merged it, so the merge was a no-op.

## What I built

- **The contract**, stated once in the new `src/sds/identity_and_secrets/landlord_launch_run.py`:
  - `RUN_PATH` (`/v1/launch/run`) and `CLOSE_PATH` (`/v1/launch/close-network`), with the statuses:
    `FINISHED_STATUS` 200, `RUNNING_STATUS` 202, `CLOSED_STATUS` 200. Gone (410) is L1's
    `ENDED_STATUS`.
  - The keys and bounds: `MOST_ARGUMENTS` (256), `LONGEST_ARGUMENT` (4,096), `MOST_OUTPUT_BYTES`
    (65,536), and `MOST_EXIT_CODE` (255). `LONGEST_TIME_LIMIT_S`, `LAUNCH_KEY`, `TIME_LIMIT_KEY`,
    `ENDED_STATUS`, `is_the_refusal`, and `Refusal` are imported, not copied.
  - `RunAsk(launch, step, command, time_limit_s)`, checked when it's made:
    - The step and time limit go through L1's `check_whole`, which is now public in its one home.
    - The command goes through `checked_command`: a list or tuple of 1 to 256 strings. The first
      is not empty, none holds a NUL, each is at most 4,096 characters and is UTF-8 encodable. It's
      kept as a tuple and sent as a JSON list.
    - The launch's name isn't checked here: a name of another shape is refused `not_a_name`, as
      for every ask.
  - `Run` (`FINISHED`, `RUNNING`, `GONE`, `REFUSED`, `COULDNT_CHECK`) with `RunAnswer`, `Close`
    (`CLOSED`, `GONE`, `REFUSED`, `COULDNT_CHECK`) with `CloseAnswer`, and `Network` (`OPEN`,
    `CLOSED`). Each `__bool__` raises.
    - Finished gives `exit_code` (an int from 0 to 255, or `None`), `timed_out` (its own bool
      field, true exactly when `exit_code` is `None`), `output`, `output_cut`, and `network`.
    - Every answer checks in `__post_init__` that it gives nothing else, through L1's
      `check_rest`, now public. It takes an `Answered` protocol, so all four answer types share it.
  - `run_permit_for` and `close_permit_for`: each allows only `POST` to its own path on that host.
  - `run_answer_from` and `close_answer_from` read the replies:
    - Finished is exactly the seven keys. Launch and step must match with the same type, so `true`
      or `1.0` isn't step 1. A command that differs gives "the landlord ran another command under
      the step asked".
    - `finished_from` is the one check of exit code, output, cut, and network. The call reader
      uses it too.
    - Running is exactly `{launch, step}`, and gone is exactly `{launch}`. A 403 is the one
      refusal, and any other status couldn't check.
  - The docstring says what the landlord's side holds:
    - It runs a command only in a launch it created for the asking client, with no shell.
    - A step runs once, and asking again answers that run.
    - Once closed, a launch's network reaches nothing for the rest of its life. Close is one way:
      no ask opens it again.
    - Reading changed files out is a later piece.
- **The caller.** `LandlordCaller` gains two asks and the two permits (`_run_permit` and
  `_close_permit`).
  - `run_in_launch(*, launch, step, command, time_limit_s) -> RunAnswer`:
    - It reads the credential at the ask and sends through `_send` with its own permit. It
      scrubs the credential from every reason.
    - Before sending, it gives couldn't check when the launch's name or any argument holds the
      credential. The check runs before JSON escapes the text, tested with `"` and `\` in the
      credential.
    - After the reply, it gives couldn't check when the output holds the credential. The reason
      doesn't repeat it.
    - Its docstring says that such a step is couldn't check each time it's asked, so the caller
      goes on with a new step or removes the launch.
  - `close_network(launch) -> CloseAnswer`: built as `remove_launch`, with the same name screen.
  - **The one change to L1's behaviour (#193 follow-up 3):** `remove_launch` now screens its launch
    name against the credential. If the name holds it, the remove gives couldn't check ("the
    launch's name holds the landlord credential…") and sends nothing.
  - `_holds(credential, *texts)` is the one private screen the three new checks share.
- **The module calls**, in the new `src/sds/identity_and_secrets/launch_run_call.py`:
  - The run functions are `run_ask`, `run_asked`, `run_reply`, and `read_run_reply`. The close
    functions are `close_ask`, `close_asked`, `close_reply`, and `read_close_reply`.
  - The reasons are fixed, in `REASONS`, with `COULDNT_RUN` and `COULDNT_CLOSE`.
  - A run's reply holds:
    - the launch and step, which name the run, and the answer;
    - for finished, the exit code (`null` when timed out), the output, the cut, and the network;
    - for refused, the refusal.
  - The reply **never echoes the command**. That was the vendor review's finding (below). The
    caller still checks the landlord's echo of the command against the ask.
  - `read_*_reply` never raises on the reply.
- **#193 follow-up 4, the `_named` helper:** it has one home, the new
  `src/sds/identity_and_secrets/named.py` (`named(kinds, value)`). It's imported by `launch_call`,
  `deploy_call`, `set_call`, and `launch_run_call`.
  - `deploy_call` and `set_call` had the same lookup inline. Only the reading side changed, so the
    text each `*_reply` writes is unchanged byte for byte.
  - All their existing tests pass unchanged.
- **Docs**:
  - `identity_and_secrets/__init__.py`'s launch sentence now names run and close.
  - `landlord_launch.py`'s docstring points to `landlord_launch_run` and no longer calls those
    asks later pieces.
  - `landlord.py`'s and `landlord_replies.py`'s docstrings name the new file.

Nothing calls the new asks yet.

## Tests and checks

The tests came first. I wrote them in a new `tests/identity_and_secrets/landlord/launch_run/` before
the code, where they failed at import. It holds `conftest.py`, `test_run.py`, `test_close.py`,
`test_run_call.py`, and `test_rule_21/23/25/26/30.py`: 666 tests. They cover every case the
handoff lists:

- finished: one POST, the credential only in Authorization, exactly the four keys, the command as
  a list
- exit codes 0, 1, and 255, and timed out
- output cut and not cut, at exactly 65,536 bytes, and past it
- network open and closed, including a run after the close
- running (202), and asking twice for the same step (the stand-in runs a step once, even after a
  close)
- gone (410), and refused (`not_on_the_list`, and `not_a_name` with nothing read or sent)
- every malformed value the handoff names, plus a non-encodable argument, each raising with nothing
  read or sent
- couldn't check for each failure: the credential not there or unreadable, no answer, the guard
  refused, each unnamed status, a malformed body, an extra or missing key, another launch, step,
  or command, the bad exit codes (256, -1, `true`, `1.0`), 65,537 bytes of output, a non-bool cut,
  a non-UTF-8 output, and another network
- close: closed, closed twice, gone, refused, and each couldn't check

`pytest tests/identity_and_secrets`: 2,943 passed. Ruff check and format pass, and pyright on the
changed files has 0 errors.

`make check` locally, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_554` (a database
I created), on `6675376`:

- These lines passed: `recorded failures: 0 failed`, `areas: passed (1112 files of code)`,
  `words: passed (1121 files)`, `secrets: passed (1333 files, and 2748 versions of files and 224
  commits)`, `secret files: passed`, `pins: passed`, and `exception text: passed`. Lint, format,
  and types also passed.
- `tests: failed (14699 tests collected, 13564 passed)`. Every failure is in a test that connects
  to PostgreSQL as one of the roles the record's conftest makes (`CREATE ROLE … LOGIN`, no
  password). The local server answers those roles on localhost with `fe_sendauth: no password
  supplied`. I could connect as my own user, but a role made with no password can't connect.
- The failing files are all under `tests/record`, `tests/instance/web`, `tests/orchestrator/*`,
  `tests/intake`, and `tests/decide/*postgres*/record*`, plus `tests/checks/test_make_check.py`. That
  last one failed while my untracked output file was in the tree, and that file is gone now.
- No failure is in `tests/identity_and_secrets`. L1's report saw the same local server behaviour.
- CI has the database, so **CI's run on the PR is the proof**. PR #195's `make check` on `e738a5a`
  (run 49016667387) passed. Its log says:
  - `tests: passed (14700 tests collected, 14700 passed`
  - `recorded failures: 0 failed`
  - `areas: passed (1112 files of code)`
  - `words: passed (1121 files)`
  - `secrets: passed (1334 files, and 2753 versions of files and 227 commits)`
  - `all checks: passed`

  The final commit adds only these lines to this report.

## Files changed

- New: `src/sds/identity_and_secrets/landlord_launch_run.py`, `launch_run_call.py`, and `named.py`.
- Changed:
  - `landlord.py`: the two asks and the two permits, the `remove_launch` screen, and the docstring.
  - `landlord_launch.py`: the docstring, and `check_whole` and `check_rest` made public, with the
    `Answered` protocol.
  - `landlord_replies.py`: the docstring only.
  - `launch_call.py`, `deploy_call.py`, and `set_call.py`: the `named` helper only, with no call
    text changed.
  - `__init__.py`: one sentence.
- New: `tests/identity_and_secrets/landlord/launch_run/`, with nine files.
- Pre-authorized assertion changes, and only these:
  - `tests/identity_and_secrets/landlord/test_rule_26.py`: both public-name lists gain
    `close_network` and `run_in_launch`.
  - `tests/identity_and_secrets/landlord/test_rule_21.py`: `vars(caller)` gains `_run_permit` and
    `_close_permit`.
  - `tests/identity_and_secrets/landlord/conftest.py`: the stand-in landlord gains `RUN_PATH` and
    `CLOSE_PATH`, answering from the imported contract.
    - It refuses a launch it didn't start, and says gone for a removed launch.
    - It runs each step once, with `output` able to stand in, and keeps the network the launch
      had at that time.
    - It closes for good.
  - The same root `conftest.py` also gained the `guard_refuses` fixture, moved there from
    `launch/conftest.py` so `launch/` and `launch_run/` share one copy. The fixture is unchanged,
    and no assertion changed.
  - `launch/test_rule_26.py` doesn't list the caller's names, so it's unchanged. No
    `test_rule_25.py` changed: the new `launch_run/test_rule_25.py` holds the rows for the new
    paths.

## Self-review and reviews

- `code-standards risk`: **high-risk** (the `secrets` rule matched every changed file), so I ran
  `/code-review` and `vendor-review`.
- **`vendor-review`**: 2 of 2 seats succeeded (Claude and Codex). **agy: off by configuration.**
  - Claude approved with no findings.
  - Codex returned needs-attention with one high finding, **reproduced**.
    `launch_run_call.run_reply` echoed the command. A command that `run_in_launch` refused because
    an argument held the landlord credential put the credential back into the reply's text.
  - The reproduction was a pytest in the review directory: `run_reply(RunAsk(command=["make",
    "--token=<credential>"]), couldn't-check answer)` contained the credential. It failed on
    `6675376` and passes on the fix (`c5f69a4`).
  - The fix: a run's call reply names the run by launch and step only, never the command.
    `test_run_call.py::test_a_run_reply_never_echoes_the_command` and
    `test_rule_23.py::test_rule_23_the_reply_to_a_run_refused_for_holding_the_credential_doesnt_hold_it`
    now hold it.
  - No finding was dropped.
  - The review's verdict was needs-attention, and that finding is now fixed. I didn't rerun the
    review on the fixed diff, so it **didn't approve** the final diff.
  - The review directory couldn't go under the worktree: `review-prepare` refuses with `--out must
    be outside the repository`. It used its default directory under `~/.cache/code-standards/review/`,
    which I deleted when I finished.
- **`/code-review`** (medium) returned five nits:
  1. A step whose output holds the credential is lost for good. Asking again answers the same
     run. I documented this in `run_in_launch`'s docstring: the caller goes on with a new step or
     removes the launch.
  2. A malformed value raises before a bad launch name is refused. I kept this order, the same as
     L1's `start_launch`.
  3. `remove_launch`'s new screen. This was intended (follow-up 3) and is tested.
  4. The call's reply format was stricter than the landlord's. The finding no longer applies: the
     reply carries no command now.
  5. `make check` needs a database. See Tests and checks above.

## Concerns

- **The same echo exists in L1, outside this piece.** `launch_call.start_reply` writes the work's
  id, and `start_launch` refuses a work id that holds the credential. So a start refused for
  that reason would put it back in the start's reply text, the same way. I didn't change L1's call
  text, because the handoff forbids it. It's a follow-up for a piece that may change
  `launch_call`'s text.
- **The ask's own text holds the command.** `run_ask` writes all four values, as the contract
  says. The record's secret screen is what applies to a credential in an ask's text, when a later
  piece records the call.
- **`landlord_replies.refusal_named`** is the same lookup as `named(Refusal, value)`. I left it,
  because `landlord_replies.py` is mine for its docstring only. A follow-up can make it call
  `named`.
- **`named.py` is a new file the handoff didn't list.** The handoff asked for "one home in
  `identity_and_secrets/`" but restricted `landlord_replies.py` to its docstring, so I made a
  small new file. No call text changed by a byte.
- **The local database**: see Tests and checks. CI is the proof for the tests line.
- **Small choices the model left open:**
  - `RunAnswer` and `CloseAnswer` give nothing about the run or launch beyond the answer. The
    caller asked, as L1's ended answer.
  - A finished reply's `output_cut: true` isn't checked against the output's length. The landlord
    keeps "the end", and its exact byte count depends on UTF-8 boundaries.
  - An output, or an argument, that UTF-8 can't encode (a lone surrogate) is couldn't check, or
    raises.
  - `Network.__bool__` raises, as every answer enum does.
  - The close's gone is the same `ENDED_STATUS` (410) and body as the run's.

## Rules followed

- **5** (the flow runs one way): doesn't apply. No stage is touched.
- **6** (every stage accounted for): doesn't apply. No stage or record is touched.
- **11** (the record names who acted): doesn't apply. Nothing is recorded.
- **12** (an instance holds only its own client's secrets): waits for step 6, so no test is
  written. The landlord acts only for the asking client (refused otherwise), which
  `test_run.py`/`test_close.py`'s `…didnt_create_for_this_client_is_refused` show.
- **18** (no instance holds the full hosting credential): waits for step 6, so no test is
  written. The caller holds only the landlord credential, at the ask.
- **21** (a retry is always safe): `launch_run/test_rule_21.py`. Asking twice for a step answers the
  one run, never run again (even after a close). A running step asked again answers its run.
  Closing twice is closed both times. The credential is read once each ask and never kept. An ask
  after one with no answer is sent again.
- **23** (a secret never appears in a log, command line, or record): `launch_run/test_rule_23.py`.
  - The credential goes only in Authorization.
  - No answer, reason, reply text, or `repr` shows it, including an output that echoes it.
  - An argument (with `"` and `\` in the credential) or a launch name holding it is never sent,
    for run, close, and `remove_launch`.
  - The call reply to a refused run doesn't hold it.
  - Secret-shaped values are built at run time.
- **25** (a module acts only on what its work names): `launch_run/test_rule_25.py`.
  - Each permit allows only its own path. Every token, deploy, set, start, and remove permit
    refuses both new paths, and the new permits refuse theirs and near paths.
  - A run and a close name their launch before they're sent.
- **26**: `launch_run/test_rule_26.py`. Each answer has no public attribute that gives the
  credential. The caller's public names are in `landlord/test_rule_26.py`.
- **28** (only adds to the record): doesn't apply. The record isn't touched.
- **30** (everything from outside is checked): `launch_run/test_rule_30.py` has one test for each
  reply check in the caller, and the call reader's malformed cases are in the same file and in
  `test_run_call.py`.
- **34** (Make can't change what Verify checks): doesn't apply here. No model is called, and the
  allowed-commands check is L6.
- **35** (the Warden's stop): doesn't apply. No stage or lane is touched.
- **37** (a model's budget): doesn't apply. No model is called.

## Build qualities

1. **One home:**
   - The run and close contract lives only in `landlord_launch_run`.
   - L1's `check_whole` and `check_rest` are made public, not copied, and `named` has one home.
   - `finished_from` is shared by the caller and the call reader, and `guard_refuses` moved to one
     conftest.
   - One copy remains: `refusal_named` (see Concerns).
2. **Couldn't check is never "fine":** every unexpected reply, status, or credential gives
   couldn't check, and none gives finished or closed.
3. **One part, one job:** `landlord_launch.py` stays start and remove, and the run and close
   contract and its call are separate files.
4. **A stated contract, checked:** the docstring states the contract, and the reply readers and
   the tests check it.
5. **Tests prove behaviour, and they run:** the 666 new tests pass.
6. **Nothing dead:** `launch_call._named` and the two inline copies are gone. `network_named` was
   replaced by `named` before commit.
7. **Docs say what the code does:** the four docstrings and `__init__` are updated.
8. **A standard checked by a machine:** the new code passes the words, areas, exception text, and
   secrets checks.

## Standards followed

- **Code Brain 5 (BLOCK, never log or echo secrets):**
  - No reason, answer, reply, or `repr` holds the credential or the landlord's text.
  - Reasons are fixed or scrubbed, and the call reply no longer echoes the command (the vendor
    review's fix).
  - No log line was added.
- **Code Brain 4 (BLOCK, never swallow an exception):**
  - `utf8_size` catches `UnicodeEncodeError`, with a comment saying it becomes couldn't check (or
    a `ValueError` for an argument) and that the error's text isn't kept.
  - The other errors go through L1's existing `_send` and `read_credential` paths.
- **Code Brain 3 (BLOCK, structured logs):** doesn't apply. No log line was added.
- **Code Brain 8 (WARN, no internals in an answer):** only an error's type is named (through
  `read_credential`), never its text. The landlord's text never reaches a reason.
- **Lesson 6 (the credential only in a header):** the credential goes only in the Authorization
  header, never the URL or body, as `test_rule_23_the_credential_goes_only_in_the_authorization_header`
  shows.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:**
  - Ruff check and format, and pyright, are clean.
  - I added no suppression comment. An early draft had a `type: ignore`, which I replaced with
    narrowing before commit.
  - `make check` is the gate, and its tests line is proved in CI (see above).
