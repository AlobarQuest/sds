Outcome: done

# Report: the round's write from a launch, as one GitHub module call (piece L3b)

Worker W-558. Branch `hq/p2-s4-round-write`, on `origin/main` at `011fc4b` (main hadn't moved at
the final merge check).

## What I built

1. **`blob_id` has one home.** In `modules/github/branch_writer.py`, `_blob_id` is now the public
   `blob_id(content)`, unchanged otherwise. The writer's blob check and the new call both use it.
2. **`modules/github/round_write.py`**, the module's side:
   - `RoundAsk(work, round, launch, base, message)` checks each value when it's built. It uses
     `check_text`, `a_count`, L1's `is_a_name`, `a_commit`, and `check_text`, all imported.
   - `RoundWrite` is the answer enum, with eight answers: written, already there, nothing to
     write, unwritable, running, gone, refused, couldn't check. `__bool__` raises.
   - `WrittenBlob(path, mode, blob)` stands for one written file. A removed file is the writer's
     own `Removed`.
   - `RoundWriteAnswer` is a frozen dataclass:
     - `__post_init__` checks that each answer holds only its own fields. Lists are non-empty
       tuples, sorted by path, with each path once. The commit and branch have their proper
       shapes. `why` is a landlord `Refusal` or the writer's `Why`. `githubs_reason` appears only
       with `Why.GITHUB`. A reason appears only on couldn't check.
     - Its `repr` shows counts and paths only. `__bool__` raises.
   - `write_round_from_launch(asked, read_out, writer)` does this, in order:
     1. It calls `read_out(launch)`. Running, gone, refused (with the `Refusal`), and couldn't
        check pass straight through.
     2. Any unwritable path gives unwritable. No GitHub request is sent.
     3. No files gives nothing to write. No request is sent.
     4. Otherwise it calls `write_round`. Done becomes written, and the other answers stay as
        they are. Blob ids come from `blob_id` of each `Written`'s content, and the content isn't
        kept.
     5. A `ValueError` from `write_round` becomes couldn't check with the fixed reason
        `NOT_WRITTEN`. A comment there says why it isn't swallowed.

   `read_out` is a plain callable (`ReadOutFiles = Callable[[str], ReadAnswer]`), so the station
   can pass `LandlordCaller.read_out`. The module never holds the landlord credential.
3. **`modules/github/round_write_call.py`**, the call's text, shaped as `put_call.py`:
   - It holds `MODULE = files_changed_call.MODULE`, taken through a module import rather than
     copied, plus `WHAT`, `COULDNT_WRITE`, and the key sets.
   - `ask` and `asked` handle exactly the five keys. `asked` refuses with `ValueError` in fixed
     words.
   - `reply` writes the ask's keys and `answer`, plus each answer's own keys:
     - written and already there: `commit`, `branch`, and `files`, each `{path, mode, blob}` or
       `{path, removed: true}`;
     - unwritable: `unwritable`, each `{path, kind}`;
     - refused: `why`, plus `githubs_reason` only for GitHub's own refusal.
   - `read_reply(text, ask)` is strict. It raises `CouldntCheck` in fixed words on:
     - any other shape, or an extra or missing key;
     - a work, round, launch, base, message, or branch other than the ask's;
     - a commit or blob id that isn't 40 lowercase hex characters;
     - a mode outside `FILE_MODES`, or a path the writer refuses;
     - paths that are unsorted or repeated;
     - a commit equal to the base.

     Each value is rebuilt through its own dataclass. `_built` turns that dataclass's
     `ValueError` into `CouldntCheck`, with a comment.
4. **Follow-ups:**
   - #195 follow-up 1: `finished_from` drops `not (exit_code is None or isinstance(exit_code,
     int))`, because `is_an_exit_code` already rejects every such value. Without that test,
     pyright could no longer narrow the type. So `is_an_exit_code` now returns
     `TypeGuard[int | None]`. It's still a bool at runtime, so behavior doesn't change.
   - #195 follow-up 3: `refusal_named` now returns `named(Refusal, value)`, so the lookup has one
     home in `named.py`. No call text changes. The four `*_call.py` callers are untouched.
   - The start reply's echo (#195 follow-up 4): see the answer under Concerns.
5. **Docs:**
   - The `modules/github/__init__.py` docstring names `round_write` and `round_write_call`.
   - The `landlord_launch_read.py` docstring now says the read is asked for by `round_write`
     (no longer "a later piece").
   - The `branch_writer.py` docstring says `round_write.write_round_from_launch` calls
     `write_round`.

## Tests and checks run

There are 175 new tests in `tests/modules/github/round_write/`: `conftest.py`,
`test_round_write.py`, `test_round_write_call.py`, and `test_rule_21/23/25/30.py`.

- **Fixtures:** the conftest reuses the branch writer's `branch_writer` and `a_round` fixtures
  and its `Round`. It imports them and lists them in `__all__`, as `tests/change_manager/conftest.py`
  does, so nothing is copied. A `StandInReadOut` stands in for the read-out.
- **What they cover:**
  - written (one regular file, one executable, one removed), with ids checked against git's blob
    ids worked out by `hashlib` in the test;
  - already there;
  - nothing to write, with no GitHub request;
  - a symlink beside other files, built from the landlord's real `read_answer_from`: unwritable,
    no request, and the target isn't kept;
  - running, gone, each `Refusal`, and couldn't check from the read;
  - the writer refusing as taken, and as GitHub's own refusal with and without GitHub's message;
  - the writer's couldn't check;
  - a `ValueError` from the writer, for content or a message that holds the token;
  - asking twice: two reads, and the second answers already there;
  - the ask's text round-tripping, and each of its refusals;
  - every reply shape round-tripping;
  - 57 malformed replies, one for each check `read_reply` makes;
  - secret-shaped content and symlink targets, built at run time, absent from the reply text and
    from the `repr`s;
  - the reply's work, round, launch, base, and branch equal to the ask's;
  - `Refusal` values and `Why` values never overlapping, which `why` relies on (from
    `/code-review`).
- **No existing assertion changed.** No test named `_blob_id`. No test asserts on the removed
  `finished_from` check or on how `refusal_named` is built. No test lists `modules.github`'s
  public names.
- **Targeted runs:** `tests/modules/github` and `tests/identity_and_secrets` give 4,869 passed.
  pyright reports no errors on the changed files.
- **Final `make check`:** see "Final make check" below.

## Files changed

- `src/sds/modules/github/branch_writer.py`: the rename and the docstring.
- `src/sds/modules/github/round_write.py` (new).
- `src/sds/modules/github/round_write_call.py` (new).
- `src/sds/modules/github/__init__.py`: the docstring.
- `src/sds/identity_and_secrets/landlord_launch_run.py`: item 4, plus the `TypeGuard` return
  type.
- `src/sds/identity_and_secrets/landlord_replies.py`: item 4.
- `src/sds/identity_and_secrets/landlord_launch_read.py`: the docstring.
- `tests/modules/github/round_write/` (new).
- This report.

## Self-review

- **`/code-review` (medium)** found no definite bug and gave three nits:
  1. The `ValueError` is mapped to a fixed couldn't check. That's what the handoff specifies, so
     it's kept.
  2. Nothing ensured `Refusal` and `Why` values stay disjoint. I added a test.
  3. `read_out` isn't guarded. `LandlordCaller.read_out` never raises: it turns every failure
     into a `ReadAnswer`. Catching here would hide a programming error, so it's left as is.
- **`code-standards risk`:** `high-risk`, matched as `secrets` on the three `identity_and_secrets`
  files.
- **`vendor-review`** ran with two seats: claude ok (approve), codex ok (needs-attention). agy is
  off by configuration. No seat failed, but because Codex asked for attention, **the review didn't
  approve.** It kept two findings and dropped none:
  - **[high, codex] — reproduced.** "A refused commit message is still copied into the reply."
    `reply` echoes the ask's `message`, so a message holding the GitHub token reaches the reply's
    text.
    - Reproduction: `/tmp/w558-vendor-review.*/repro/test_message_echo.py`. I ran it from inside
      the test tree because it needs the shared fixtures, then deleted it.
    - Result: it fails on `assert made.TOKEN not in reply(asked, answer)`.
    - I didn't change the contract. The handoff fixes the reply as "the ask's keys". The ask
      itself, which Make writes and a `Called` entry keeps, already holds the same message, so
      the reply exposes nothing the ask doesn't. The GitHub module can't screen for the landlord
      credential at all. This is for HQ: see Concerns.
  - **[low, claude] — cited.** The writer's couldn't-check reason passes into the answer's
    `reason` and its `repr`, unchanged. The reply drops it. Left as is, since no caller logs the
    `repr`.
- **The review directory is outside the worktree.** `review-prepare` refuses an `--out` inside the
  repository ("--out must be outside the repository"), so it went in a new
  `/tmp/w558-vendor-review.*` directory, which I deleted at the end.
- **Small choices:**
  - `RoundAsk` and `WrittenBlob` are named here.
  - `RoundWriteAnswer.why` is one field typed `Refusal | Why`.
  - Only couldn't check holds a `reason`. It's the read's or the writer's reason, already
    scrubbed of their credentials, or the fixed `NOT_WRITTEN`. A reply never holds it.
  - `read_reply` also checks the reply's `message` against the ask's, because the message is one
    of the ask's keys.

## Concerns

1. **The start reply's echo (#195 follow-up 4).** Neither `checks/secret_shapes.py` nor any
   landlord contract knows the shape of the instance's landlord credential.
   - `secret_shapes.py:9-19` lists seven shapes: a private key, an AWS key, two GitHub token
     shapes, a Slack token, an OpenAI or Anthropic key, and a BWS token.
   - The landlord contract declares no shape for the credential. `landlord_replies.py:68-70`
     (`PlacedCredential`) reads it as a `SecretValue` of any text, and `landlord.py:5-7` says only
     that it goes in the Authorization header and is scrubbed from reasons.
   - So `record/secret_screen.py` wouldn't stop a `Called` or `Replied` entry whose work id
     (`launch_call.start_reply` via `asked.names()`) or, now, whose round-write ask or reply holds
     the landlord credential. The real landlord caller refuses a start whose work id holds it
     (`landlord.py:336-338`), but the text is written by the call, not the caller.
   - A GitHub installation token (`ghs_…`) *is* a listed shape (`gh[pousr]_[A-Za-z0-9]{36,}`), so
     the screen would stop an entry that holds one.
   - As asked, I added no shape and changed no screen.
2. **The round write's reply echoes the ask's commit message** (the vendor-review high finding
   above). If Make ever puts a credential into a message, the ask already holds it and so does the
   reply. The writer refuses to send that message to GitHub, but the call's text keeps it. HQ may
   want L7 to refuse a message that holds a secret's shape before asking, or to drop `message`
   from the reply. Either is a contract change that I didn't make.
3. **`is_an_exit_code`'s type changed** to `TypeGuard[int | None]`, so pyright still narrows the
   type once the repeated test is gone. Runtime behavior is the same.
4. **No standard in the handoff covers** a test conftest re-exporting another area's fixtures. I
   followed the repo's existing pattern (`__all__`).

## Rules followed

- **5 (the flow runs one way):** doesn't apply. No stage is touched. The call returns an answer
  and moves nothing.
- **6 (every stage is accounted for):** doesn't apply. No stage or record entry is written here
  (Make's stage is L5–L7).
- **11 (the record names who acted):** doesn't apply. No record entry is written. `MODULE` names
  the GitHub module for the call's later `Called` entry.
- **12 (an instance holds only its own client's secrets):** waits for step 6. No test is written,
  as the handoff says. The module holds no landlord credential: it gets only a `read_out`
  callable.
- **18 (no instance holds the full hosting credential):** waits for step 6. No test is written.
  The landlord credential stays in the caller.
- **21 (work never waits silently; a retry is safe):** `test_rule_21.py::test_rule_21_asking_twice_reads_twice_and_the_second_write_is_already_there`.
  Running passes through so the caller can ask again.
- **23 (a secret never appears in a log or the record):** `test_rule_23.py` (three tests):
  secret-shaped content, a symlink's target, and the GitHub token never reach the reply text or a
  `repr`. The open echo of a message is under Concerns 2.
- **25 (a module acts only on what its piece of work names):** `test_rule_25.py` (three tests).
  The module reads out only the asked launch and writes on the ask's base, message, and branch.
  The reply's work, round, launch, base, and branch are the ask's. Nothing is deleted.
- **28 (SDS only ever adds to the record):** doesn't apply. The record isn't touched.
- **30 (everything from outside is checked before use):**
  `test_rule_30.py::test_rule_30_a_reply_of_any_other_shape_is_couldnt_check_in_fixed_words`
  (57 cases), plus a reply that isn't text and a key given twice. The read-out's own checks are
  L3a's. Nothing to write is the module's answer.
- **34 (Make can't change what Verify checks):** doesn't apply. No model is called and no command
  is run.
- **35 (the Warden's stop outranks everything):** doesn't apply. No lane or stage is touched.
- **37 (a model's work has a budget):** doesn't apply. No model is called.

## Build qualities

1. **Every fact has one home:** `blob_id`, `named` (now behind `refusal_named`), `MODULE`,
   `round_branch`, `FILE_MODES`, `is_a_name`, `is_a_writers_path`, and `check_githubs_reason` are
   all imported, never copied.
2. **Couldn't check is never "fine":** every failure path ends in couldn't check, including a
   `ValueError` from the writer and a reply that can't be read.
3. **One part, one job:** the module's side and the call's text are separate files of about 240
   lines each.
4. **A stated contract, checked:** both docstrings state the contract, and `read_reply` checks it
   strictly.
5. **Tests prove behavior, and they run:** 175 new tests, against the real writer, guard, and
   permit over a fake GitHub.
6. **Nothing dead stays:** the repeated exit-code test and the second enum lookup are gone.
7. **Docs match the code:** the three docstrings are updated.
8. **Standards are checked by machine:** `make check` runs lint, types, words, areas, and secrets.

## Standards followed

- **Code Brain 5 (never echo secrets):**
  - No reply, answer, or `repr` holds a file's content or a symlink's target.
  - `githubs_reason` appears only as `put_call` keeps it.
  - Reasons are fixed words, or the read's and writer's reasons, already scrubbed.
  - Exception: the commit message's echo (Concerns 2).
- **Code Brain 4 (never swallow an exception):** both `except ValueError` blocks become couldn't
  check by name, each with a "Not swallowed" comment.
- **Code Brain 3 (structured logs):** no log line was added.
- **Code Brain 8 (no internals in an answer):** no error's text reaches an answer. A `ValueError`
  becomes a fixed reason.
- **Lesson 6 (a credential goes only in a header):** this piece builds no URL. The writer and
  caller are unchanged.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** ruff, pyright, and `make check` pass,
  and the tests are written first. No suppression comment was added.

## Final make check

- **CI on PR #200, `make check` job (run 49039196009), on `7be26da`:**
  - `tests: passed (15231 tests collected, 15231 passed …)`. The final collected count is 15,231.
  - `recorded failures: 0 failed`
  - `areas: passed (1169 files of code)`
  - `words: passed (1178 files)`
  - `secrets: passed (1398 files, and 2903 versions of files and 232 commits)`
  - `all checks: passed`
- **Local `make check` on the same commit**, committed and clean, with
  `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_558` (a database I created). Every
  check passed except tests:
  - lint, format, and types passed (1168 Python files);
  - `recorded failures: 0 failed`;
  - `areas: passed (1169 files of code)`;
  - `words: passed (1178 files)`;
  - `secrets: passed (1398 files, and 2903 versions of files and 231 commits)`;
  - pins and exception text passed.

  Tests gave 15,231 collected and 14,093 passed. Every test that didn't pass needs the database:
  - The failures fall in `record`, `instance`, `intake`, `decide`, and `orchestrator`, plus
    `checks/test_make_check`, which runs a nested `make check`.
  - A rerun of the intake, decide, instance, and orchestrator folders gave 480 failures, each
    `psycopg.OperationalError`.
  - The cause: this machine's PostgreSQL `pg_hba` trusts only the `devon` role over TCP, and needs
    scram for every other role. The record fixtures connect as the `_owner` and `_running` roles
    they create, with no password (`tests/record/conftest.py:91`), so they fail with
    `fe_sendauth: no password supplied`. Earlier workers' hosts trusted every local role.
  - I didn't change the server's auth config. CI's full pass is the proof.
  - No database or role from my runs is left behind except `sds_test_hq_w_558`.
- **Cleanup:** the vendor-review directory and the other throwaway files in `/tmp` are deleted.
