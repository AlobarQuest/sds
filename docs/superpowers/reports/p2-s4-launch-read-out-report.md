Outcome: done

# Report: the landlord's launch ask, read the changed files out (D-163 A, D-164 D; piece L3a)

Branch `hq/p2-s4-launch-read-out`, from `a791041` (sds #195). Before the final push I merged
`origin/main` at `6d915bd` (#196 and #198). The merge had no conflicts, and it touched no file of
this piece.

## What I built

- **The contract**, stated once in the new `src/sds/identity_and_secrets/landlord_launch_read.py`.
  - **Path, statuses, keys and bounds.**
    - `READ_PATH` is `/v1/launch/read`, and `READ_STATUS` is 200.
    - Running (202) and gone (410) are L2's `RUNNING_STATUS` and L1's `ENDED_STATUS`, imported.
    - The keys are `FILES_KEY`, `PATH_KEY`, `MODE_KEY`, `CONTENT_KEY` and `REMOVED_KEY`.
    - The bounds are `MOST_FILES` (1,000), `MOST_FILE_BYTES` (1,048,576) and `MOST_READ_BYTES`
      (8,388,608).
  - **Imported, not copied:** `LAUNCH_KEY`, `check_rest`, `launch_body`, `Refusal`,
    `is_the_refusal`, and the round writer's `FILE_MODES`, `OTHER_MODES`, `Written`, `Removed`
    and `Change`.
  - **Modes.**
    - `NEVER_IN_A_LAUNCH` names the submodule mode (`160000`) and the folder mode (`040000`). A
      reply with either is couldn't check.
    - `UNWRITABLE_MODES` is `OTHER_MODES` without those two, which leaves the symlink.
  - **The docstring** states:
    - the ask, and the body `{"launch"}`;
    - what "changed" means, compared as git compares a working tree with the start's commit, so
      ignored files don't count;
    - rule 21: asking again while nothing runs answers the same files;
    - each status's exact shape;
    - the landlord's side: it reads out only from a launch it created for the asking client, and
      reading changes nothing;
    - that content goes to the GitHub module and never into the record. There's deliberately no
      module-call file for the read: the round's write (L3b) is the one call.
    - that `files` alone is the whole change only when nothing is unwritable.
  - **The answer.**
    - `ReadOut` (`READ`, `RUNNING`, `GONE`, `REFUSED`, `COULDNT_CHECK`). It isn't named `Read`,
      because `store.Read` already has that name in this area. Its `__bool__` raises.
    - `ReadAnswer(answer, files, unwritable, refusal, reason)`. Its `__bool__` raises.
      - `__post_init__` checks that only read gives `files` and `unwritable`, as tuples.
      - `files` holds only `Written` or `Removed`, and `unwritable` holds only `Unwritable`.
      - Both are sorted by path, and no path is named twice.
      - `check_rest` checks the refusal and the reason.
    - `ReadAnswer.__repr__` shows `files` as a count and its paths only, never content.
    - `Unwritable(path, kind)`: a path the writer takes, and a kind that is one of
      `UNWRITABLE_MODES`' names (`"a symlink"`). A symlink's target is never kept.
  - **The reply checks.**
    - `read_permit_for(host)` allows only `POST` to `READ_PATH` on that host.
    - `read_answer_from` reads a 200:
      - exactly `{launch, files}`, with the launch asked;
      - a list of at most 1,000 entries, each exactly `{path, mode, content}` or
        `{path, removed: true}`;
      - modes in `FILE_MODES` or `UNWRITABLE_MODES`;
      - content that is standard, padded base64, checked with `b64decode(validate=True)`. Its
        length is bounded before it's decoded. It's at most 1 MiB decoded.
      - unique paths, and a decoded total of at most 8 MiB.
    - A 202 or 410 is exactly `{launch}`. A 403 is the one refusal. Any other status is couldn't
      check, and a reason never repeats the landlord's text.
    - `is_a_writers_path` is the round writer's own path check: it builds a `Removed(path)`. That
      covers `check_text`, `check_path`, NUL, and a `.git` segment in any case, without copying
      the writer's private `_a_path`.
- **The caller:** `LandlordCaller.read_out(launch) -> ReadAnswer`, built as `close_network` is:
  - It refuses a name of another shape `not_a_name`, with nothing sent.
  - It reads the credential at the ask.
  - It refuses a launch name that holds the credential before sending.
  - It sends through `_send` with its own `_read_permit`.
  - A read whose paths (written, removed or unwritable), or any written file's content, hold the
    credential's UTF-8 bytes is couldn't check. The new private `_read_holds` checks this.
  - It scrubs the credential from every reason.
  - The reply-size limit is `https_sender.LARGEST_BODY`, 16 MiB. That is above the ~11.2 MB of
    base64 that `MOST_READ_BYTES` needs, so I didn't need to change `outbound.py`.
- **Docs:** `__init__.py`'s launch sentence names the read. `landlord_launch.py`'s and
  `landlord_launch_run.py`'s docstrings point to `landlord_launch_read` instead of "a later
  piece". `landlord.py`'s and `landlord_replies.py`'s lists of the asks' files name it.
- **#195 follow-up 4, `launch_call.start_reply`.** HQ's answer was option 1, so `launch_call` is
  unchanged.
  - **It can echo the credential.** `start_launch` answers couldn't check for a work id that holds
    the credential, and sends nothing. `start_reply(asked, answer)` writes `asked.names()`,
    including `asked.work`, into every reply, so that reply's text would hold the credential.
  - **`start_reply` can't screen it.** It's a pure text function and never holds the credential.
    The caller reads the credential at each ask and keeps no copy (rules 21, 23). The way L2
    screened the run, dropping the echoed value from the reply, would change every start reply's
    bytes and break `read_start_reply`'s check of the work.
  - **The ask already holds the same bytes.** `start_ask` writes the same work id into the ask's
    own text, the `Called` entry, which is recorded before the reply. HQ carries the screen to
    L3b, where the call is recorded.

## Tests and checks

- New tests, 162, in `tests/identity_and_secrets/landlord/launch/read/`:
  - `test_read.py`. The kinds of change:
    - read with a written file, an executable, a removed path and a symlink;
    - the symlink goes in `unwritable`, and its target isn't kept;
    - none (an empty list), and an empty file.
  - `test_read.py`. The ask and its answers:
    - one POST, with the credential only in Authorization and the body exactly `{"launch"}`;
    - sorted by path whatever order the landlord gives;
    - running, gone (by reply, and after a real remove), and refused `not_on_the_list`;
    - `not_a_name`, with nothing sent;
    - couldn't check for: the credential not there, couldn't check, or not an answer; a source
      that raises; no answer; the guard's refusal; each status not named; and a 403 that isn't
      the refusal.
    - The answer's own invariants.
  - `test_rule_21.py`: asking twice gives the same files from two POSTs, and the credential is read
    once each ask. An ask after running reads, an ask after no answer is sent again, and the
    caller keeps no secret's value.
  - `test_rule_23.py`:
    - the credential is only in the header;
    - a read whose path (written, removed, symlink) or file content holds it is couldn't check and
      shows none of it;
    - the other echoes (launch, extra key, mode, non-base64 content, whole body, 202, 410, 403,
      401, 500) show none of it;
    - a launch name holding it is never sent;
    - the `repr` shows paths and counts, never content, both read and built;
    - the made-up credential and content are built at run time.
  - `test_rule_25.py`: the read permit allows only its own path. The token, deploy, set, start,
    remove, run and close permits each refuse it, and it refuses theirs and near paths. The read
    names its launch before it's sent.
  - `test_rule_26.py`: a read answer's public names are its fields, and none gives the credential.
  - `test_rule_30.py`: one test for each reply check, 48 malformed reads in all, plus a test that a read stops at the first entry past
    `MOST_READ_BYTES`. They cover:
    - a key added, missing or twice; another launch; files that aren't a list;
    - an entry that isn't an object, with a key added or missing, or with both content and
      `removed`; `removed` given as false, 1 or `"true"`;
    - a path or mode that isn't text; modes `160000`, `040000`, `100777`;
    - content that isn't base64, has no padding, is URL-safe, has a line break, or isn't ASCII;
    - paths `.git/config`, `.git/hooks/…`, absolute, NUL, `..`, a folder, blank, empty;
    - two entries for one path, including a symlink and a file;
    - 1,001 entries; 1,048,577 bytes decoded (file and symlink); a total past `MOST_READ_BYTES`.
    - A reply at each bound is read. Wrong running, gone and refused shapes are couldn't check,
      and the landlord's text never reaches a reason.
- Changes to existing assertions, all of them pre-authorized:
  - `tests/identity_and_secrets/landlord/test_rule_26.py`: both public-name lists gain
    `"read_out"`.
  - `tests/identity_and_secrets/landlord/test_rule_21.py`: the `vars(caller)` set gains
    `"_read_permit"`.
  - `tests/identity_and_secrets/landlord/conftest.py`: the stand-in landlord answers `READ_PATH`
    from the imported contract (`READ_STATUS`, `FILES_KEY`) with its `files`, the same for each
    ask, and gone after a remove.
  - `launch/test_rule_26.py` doesn't list caller names, so it's unchanged. No `start_reply` test
    changed.
- Targeted runs: `tests/identity_and_secrets/landlord` 2,180 passed. Ruff check, ruff format and
  pyright (with the venv's interpreter) are clean on the changed files.
- `make check` locally, final run with `SDS_TEST_DATABASE=postgresql://127.0.0.1/sds_test_hq_w_555`
  (a database I created for this, as HQ directed): see the results under Final make check below.
- An earlier `make check` ran without the database and before my lint fixes. It failed lint and
  types (since fixed) and the record's tests (no database). Recorded failures, areas, words,
  secrets, secret files, pins and exception text passed.

## Files changed

- New: `src/sds/identity_and_secrets/landlord_launch_read.py`.
- New tests, all in `tests/identity_and_secrets/landlord/launch/read/`: `conftest.py`,
  `test_read.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_26.py`,
  `test_rule_30.py`.
- Changed source: `src/sds/identity_and_secrets/landlord.py` (`read_out`, `_read_holds`, the
  permit, the docstring).
- Changed docstrings only: `landlord_launch.py`, `landlord_launch_run.py`, `landlord_replies.py`,
  `__init__.py`.
- Changed tests (the pre-authorized assertions above): `tests/identity_and_secrets/landlord/`
  `conftest.py`, `test_rule_21.py`, `test_rule_26.py`.
- This report.

## Self-review and reviews

- `code-standards risk`: **high-risk** (secrets rule, the `identity_and_secrets` files). So I ran
  both `/code-review` and `vendor-review`.
- **`/code-review` (high): no correctness bug; four nits.**
  1. A symlink in `unwritable` isn't in `files`, so a caller that hands on only `files` would drop
     it. I added a docstring sentence: `files` alone is the whole change only when nothing is
     unwritable, and the round's write fails a round with any unwritable path. L3b holds that
     check.
  2. One path the writer refuses makes the whole read couldn't check. That's the handoff's
     contract ("Each `path` passes `check_path` … Anything else is couldn't check"), so I left it.
     See Concerns.
  3. `identity_and_secrets` now imports `modules.github.branch_writer`, which itself imports
     `identity_and_secrets.outbound` and `values`. The handoff told me to import the modes and
     writer types from there. There's no runtime cycle: `branch_writer` never imports `landlord`,
     and the import works. See Concerns.
  4. `_read_holds` doesn't look at a symlink's target. That's safe because the target is never
     kept. I added a sentence to its docstring saying so.
- **`vendor-review`:** see Vendor review below.

## Concerns

- **#195 follow-up 4 stays open, by HQ's answer.** `launch_call.start_reply` can echo a work id
  that holds the landlord credential (see What I built). `launch_call` is unchanged, and HQ carries
  the screen to L3b, where the call is recorded.
- **One refused path fails the whole read.** A launch that makes a file the writer refuses (a
  blank name, or a `.git` segment in any case) can never be read out: every ask gives couldn't
  check with the same reason. That follows the contract as written. L3b, or the install's checks,
  may want to name such a path. The reason today doesn't name it, because a path can hold
  anything.
- **The area import direction.** `identity_and_secrets` imports `modules.github.branch_writer`, as
  the handoff directs (the modes have one home there). The area check allows it, and there's no
  import cycle at the module level. The two areas now depend on each other's submodules, though.
  A later piece that makes `branch_writer` import `landlord` would make a cycle.
- **The vendor review's directory.** The handoff asked for it under the worktree. `review-prepare`
  refuses an output directory inside the repository ("--out must be outside the repository"), so
  it ran in the tool's default directory under `~/.cache/code-standards/review/`. I deleted that
  directory afterwards.
- **Small choices the model left open:**
  - The enum is `ReadOut`, not `Read`, because `store.Read` already has that name in this area.
  - `Unwritable` is a small dataclass of path and kind, not a tuple pair.
  - The rule tests sit in `tests/identity_and_secrets/landlord/launch/read/`, a sub-directory of
    `launch/`, because `launch/` already has a `test_rule_21.py`, `test_rule_23.py`, and so on.
  - The paths are checked by building `Removed(path)`, so the writer's private `_a_path` isn't
    copied.
  - A symlink's content is decoded and counted against the bounds, then dropped.

## Rules followed

- **5** (the flow runs one way): doesn't apply. No stage is touched.
- **6** (every stage accounted for): doesn't apply. No stage or record is touched.
- **11** (the record names who acted): doesn't apply. Nothing is recorded; the read has no module
  call of its own.
- **12** (an instance holds only its own client's secrets): waits for step 6, so no test is
  written. The landlord reads out only for the asking client, and refuses otherwise:
  `test_read.py::test_a_launch_the_landlord_didnt_create_for_this_client_is_refused`.
- **18** (no instance holds the full hosting credential): waits for step 6, so no test is written.
  The caller holds only the landlord credential, and only at the ask.
- **21** (a retry is always safe): `launch/read/test_rule_21.py`.
  - Asking twice answers the same files from two POSTs.
  - The credential is read once each ask.
  - An ask after running, or after no answer, is sent again.
  - The caller keeps no secret's value.
- **23** (a secret never appears in a log, command line or record): `launch/read/test_rule_23.py`.
  - The credential goes only in Authorization.
  - No answer, reason or `repr` shows it, including when it's in a path or a file's content.
  - A launch name holding it is never sent.
  - No `repr` shows a file's content.
- **25** (a module acts only on what its work names): `launch/read/test_rule_25.py`. The read
  permit allows only its own path, and each other permit refuses it. The read names its launch
  before it's sent.
- **28** (only adds to the record): doesn't apply. The record isn't touched.
- **30** (everything from outside is checked): `launch/read/test_rule_30.py` has one test for each
  reply check (48 malformed reads, the bounds, and the running, gone and refused shapes).
- **34** (Make can't change what Verify checks): doesn't apply. No model is called, and the
  allowed-commands check is L6.
- **35** (the Warden's stop): doesn't apply. No stage or lane is touched.
- **37** (a model's budget): doesn't apply. No model is called.
- Also tested, though the handoff's rule table doesn't list it: **26**, in
  `launch/read/test_rule_26.py`. The caller's public names are in `landlord/test_rule_26.py`.

## Build qualities

1. **Every fact has one home.**
   - The contract lives only in `landlord_launch_read`.
   - The modes and the writer's types come from `branch_writer`, and the path check is the
     writer's own.
   - The launch key, statuses, body, refusal and `check_rest` are imported.
   - The stand-in landlord answers from the imported keys.
2. **"Couldn't check" is never "fine."** Every unexpected reply, status, entry or credential match
   gives couldn't check, never read.
3. **One part, one job.** The read's contract is its own file. The caller gains one method and
   one private screen.
4. **Parts talk through a stated contract.** The docstring states it. `read_answer_from` and
   `ReadAnswer.__post_init__` check it, and so do the tests.
5. **Tests prove behavior, and they run.** The 162 new tests pass.
6. **Nothing dead stays.** No unused names were added. The read is called by nothing yet, by
   design: L3b calls it.
7. **A document says what the code does.** The five docstrings are updated.
8. **A standard that matters is checked by a machine.** The new files pass the words, areas,
   exception text and secrets checks.

## Standards followed

- **Code Brain 5 (BLOCK, never log or echo secrets).**
  - No reason, answer or `repr` repeats the credential or the landlord's text.
  - A read holding the credential is couldn't check, and reasons are fixed text, then scrubbed.
  - `ReadAnswer`'s `repr` shows no content.
  - No log line was added.
- **Code Brain 4 (BLOCK, never swallow an exception).** Each of these catches has a comment saying
  why it isn't swallowed and that the error's text isn't kept:
  - `is_a_writers_path` catches `ValueError` and gives couldn't check.
  - `_decoded` catches `binascii.Error`/`ValueError` and gives couldn't check.
- **Code Brain 3 (BLOCK, structured logs):** doesn't apply. No log line was added.
- **Code Brain 8 (WARN, no internals in an answer).** No error's text reaches a reason. An error
  is named only by its type, through the existing `read_credential`.
- **Lesson 6 (the credential only in a header).** The credential goes only in the Authorization
  header, as `test_rule_23_the_credential_goes_only_in_the_authorization_header` shows.
- **Roads `linting-formatting`, `ci-gate` and `testing-strategy`.**
  - Ruff and pyright are clean, and no suppression comment was added. Tests that pass wrong-typed
    fields use an `Any`-typed helper, not an ignore comment.
  - `make check` is the gate, and its tests line is proved in CI.
- **A concern the standards don't cover:** this is the first reply that carries file content
  (up to 8 MiB) through the guard. No standard addresses holding member content in memory. It
  lives only in the answer, and the answer's `repr` hides it.

## Vendor review

- **Seats:** Claude and Codex ran and both finished, so the review is complete for the seats that
  ran. agy: off by configuration.
- **Verdicts:** Claude approved. Codex said needs-attention. So the change wasn't approved as
  first reviewed. It has one kept finding, which is fixed and tested below.
- **Kept finding: [high] the total byte limit was checked only after every entry was decoded.**
  Found by Codex, at `landlord_launch_read.py` lines 174 to 190. Label: **reproduced.**
  - The reproduction, in the review directory's `repro/`: a reply of 9 files of 1 MiB, then a
    malformed entry. Before the fix, its reason named the malformed entry, so every entry had been
    decoded past the limit.
  - The real sender's 16 MiB cap (`https_sender.LARGEST_BODY`) already bounds what reaches the
    parser in practice. Still, `read_answer_from` takes any body.
  - **Fixed:** the running total is now checked as each entry is decoded, and the read stops at
    the first entry that passes the limit.
  - New test: `test_rule_30_a_read_past_the_most_bytes_stops_before_the_entries_after_it`. The
    reproduction passes now.
  - Codex also suggested a wire-size limit while the reply is received. That's
    `https_sender.LARGEST_BODY`, and `outbound.py` and `https_sender.py` are outside this piece.
- **Dropped findings:** none.
- **Blast radius** (from `blast-radius.md`):
  - `landlord.py` is imported only by the landlord tests.
  - `LandlordCaller` is built by nothing in `src` yet. The `__init__` lines the tool listed are
    other classes' constructors.
  - `landlord_launch_read.py` is new, and only `landlord.py` and its tests import it.
- **The review directory** was `~/.cache/code-standards/review/vendor-review-e5tx8er9`, because
  `review-prepare` refuses one inside the repository. I deleted it afterwards.

## Final make check

- **Local result: tests failed, for an environment reason.**
  - The run was on the report commit, with
    `SDS_TEST_DATABASE=postgresql://127.0.0.1/sds_test_hq_w_555`. The tests line: 14,862 tests
    collected, 13,727 passed.
  - Every failing test needs the database: `tests/record/`, `tests/instance/web/`, the
    conformance and "on the record" tests in `decide`, `intake` and `orchestrator`, and
    `tests/checks/test_make_check.py`. That last one fails because its inner run sees those
    failures, and HQ's untracked `p2-s4-launch-read-out-question-answered.md`.
  - The cause: the record tests make their own roles and connect as them over TCP with no
    password (`tests/record/conftest.py`). This server's `pg_hba` trusts only `devon` on
    127.0.0.1 and asks every other role for a SCRAM password ("fe_sendauth: no password
    supplied").
  - HQ said to use no other database, so I didn't start a throwaway server. No test outside those
    database suites failed, and none in `identity_and_secrets`.
- **Passed locally:**
  - `recorded failures: 0 failed`
  - `areas: passed (1120 files of code)`
  - `words: passed (1129 files)`
  - `secrets: passed (1344 files, and 2770 versions of files and 227 commits)`
  - secret files, pins and exception text: passed
  - lint, format and types: passed
- **CI on PR #197 passed** (run 49025802077, job `make check`, on the PR's merge with `main`):
  - `tests: passed (14950 tests collected, 14950 passed)`
  - `recorded failures: 0 failed`
  - `areas: passed (1144 files of code)`
  - `words: passed (1153 files)`
  - `secrets: passed (1369 files, and 2821 versions of files and 230 commits)`
  - `all checks: passed`

  The counts are higher than the local run's because CI checks the PR merged with the current
  `main`. CI ran again on the push after the merge; see PR #197's checks for that run.
