Outcome: done

# Report: p2-s4-default-branch-head-read

PR: https://github.com/AlobarQuest/sds/pull/142 (open, not merged). Branch
`hq/p2-s4-default-branch-head-read`, on `origin/main` `1f58c0d`, which was still `main`'s head
when I merged before the final push.

## What I built

All six of HQ's choices, as written:

1. **One home for the pure parse.** The new leaf `src/sds/modules/github/default_branch.py`
   holds `default_branch_text(body)`, `a_default_branch(name)`, and `ref_commit(body, branch)`,
   with the fixed reasons as constants (`HOLDS_THE_TOKEN`, `NOT_A_BRANCH`, `OTHER_REF`). It
   sends nothing, holds no permit, and never sees a token. The writer calls it and keeps its
   order of checks (text, then its token check, then the branch's shape), its sending, headers,
   permits, and token check.
2. **The repository read's permit** moved from `writer._permit_for_the_repository` to
   `repository.permit_for_the_repository`, unchanged: exactly `GET <repository.path>` on GitHub's
   host. `permit_for` doesn't change.
3. **`GitHubReader.default_branch_head()`** gives a `GitHubAnswer[str]`. It sends two GETs: the
   repository itself, on choice 2's permit, and then `git/ref/heads/<branch>`, on the reader's own
   permit. A name holding the token is couldn't check, with the writer's reason, before it's put
   in a path. It never gives not there. Each failure goes through `_answer`. `_get` now calls a
   sibling, `_send_get(path, query, permit)`, which takes the whole path and the permit. `_get`
   sends exactly what it sent before.
4. **`src/sds/modules/github/head_call.py`**, patterned on `put_call.py`: `ask(commit)`,
   `asked(text)`, `reply(commit, read)`, `read_reply(text, commit)`, with `WHAT`, `ASKED`, and
   `COULDNT_READ` in HQ's words. The module name is `files_changed_call.MODULE`. `put_call.py`
   names it in its docstring and doesn't import it, so `head_call.py` does the same.
5. **No comparison.** `read_reply` gives the head and doesn't compare it with the commit. The ask
   is only `{"commit": ...}`, so a fresh read later in a round is a new call name chosen by the
   stage. Nothing in the ask prevents that.
6. **The area says it.** The `__init__.py` docstring has a line for `head_call` and one for
   `default_branch`.

### Small choices I made

- **The leaf is split into two functions where HQ's example had one.** The writer's token check
  sits between reading the `default_branch` text and checking its shape. One
  `default_branch_in(body)` would move the token check after the shape check, and change which
  reason a name that both holds the token and isn't a branch's name gets. So the caller runs
  `default_branch_text`, then its own token check, then `a_default_branch`. The leaf never sees a
  token. The token reason is the leaf's `HOLDS_THE_TOKEN`, so the reader and writer share it.
- **`head_call.read_reply` raises `CouldntCheck` for a malformed reply, as `put_call.read_reply`
  does.** Release's stage already catches that from `put_call`, at `src/sds/release/stage.py:293`.
  A reply that itself says couldn't check comes back as a couldn't check answer, with
  `COULDNT_READ`.
- **`reply` refuses with `ValueError`** anything but a `GitHubAnswer`, an answer of not there, and
  a head that isn't a commit.
- **The asked text has one home.** `HEAD_ASKED = "the default branch's head"` sits in
  `default_branch.py`. The reader's answer uses it, and `head_call.ASKED` is set to it, so it reads
  exactly as HQ fixed it. I first had it in `reader.py`. The review noted that this made the call
  module import the reader and the outbound guard, so I moved it to the leaf.
- **`GitHubWriter._ref_commit` stays as a one-line alias**, `staticmethod(ref_commit)`. The reason
  is under concerns.

## Tests and checks run

The tests were written first and failed on collection, with no `default_branch`, `head_call`, or
`permit_for_the_repository` yet. Then I wrote the code.

- New `tests/modules/github/test_default_branch.py` (23): each fixed reason of the shared parse.
- New `tests/modules/github/test_permit_for_the_repository.py` (12): the permit allows only `GET`
  of the repository's path on GitHub's host. It refuses other methods, another host, a path
  under the repository, and other repositories.
- New `tests/modules/github/test_default_branch_head.py` (28):
  - The head for a well-formed pair of replies.
  - Exactly two GETs with no body: first `<repository.path>`, then the ref under it.
  - Each wrong shape of the repository reply is couldn't check and reads no ref.
  - A branch holding the token gives `HOLDS_THE_TOKEN` and reads no ref.
  - Each wrong shape of the ref is couldn't check, as is a failed ref read.
  - A body that isn't a JSON object is couldn't check, as is no answer.
  - A token echoed in the ref never reaches the answer.
- New `tests/modules/github/head/` (`conftest.py`, `test_head_call.py` 31, `test_rule_23.py` 6,
  `test_rule_30.py` 30): round trips, and each strictness case. The cases are not there, another
  commit, a key added or missing, a head that isn't a commit, a constant, a key given twice, and
  deep nesting.
- Pre-authorized edits:
  - `test_rule_25.py`: added `"default_branch_head"` to `READS`. Added a separate test that the
    head read's first GET is exactly `made.REPO` and its second is under it. The existing
    `startswith(f".../{made.REPO}/")` assertion is untouched.
  - `test_rule_23.py`: added the new read to `every_read`, plus an echoed-token route for the
    repository path.
  - `test_rule_30.py`: added the new read to the failed-reply list, plus its failing route.
  - `conftest.py`: added `Made.repository` and `Made.ref` fixtures.
- No assertion under `tests/modules/github/writes/` or `tests/modules/github/put/` changed. Every
  writer, branch writer, and put test passes unchanged.

### `make check`

`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_502 make check` on `0910e39`, after
merging `origin/main` (already up to date):

- lint, format, types, areas, words, secrets, secret files, pins, and exception text: passed.
- `tests: passed (10449 tests collected, 10449 passed)`.
- `recorded failures: 0 failed`.
- `all checks: passed`.

After the review I dropped one test and moved a constant (`3009c57`). The GitHub tests (1,173)
and pyright on the module and its tests passed, and CI ran the whole check, as `## Proof` shows.
The final local `make check`, run on `7f6863b` with this report committed and `origin/main`
merged, gave `tests: passed (10448 tests collected, 10448 passed)`, `recorded failures: 0 failed`,
and `all checks: passed`.

### Reviews

- `code-standards risk --repo .`, which compares the branch with `origin/main` by default: `normal`,
  so no vendor review was needed.
- `/code-review` (medium) on `origin/main...HEAD` gave four nits:
  1. **Fixed.** A test compared `HOLDS_THE_TOKEN` with its own literal. I deleted it, and the
     reader test for a token-holding name now also asserts the token isn't in the answer's
     `repr`.
  2. **Fixed.** `head_call` imported `HEAD_ASKED` from `reader`. It now lives in the leaf.
  3. **Not changed, under concerns.** The `_ref_commit` alias stays for `branch_writer`.
  4. **Not changed, under concerns.** The review suggested doing the token check inside the
     shared helper. HQ's choice 1 says the leaf never sees a token and the writer keeps its own
     check.

## Proof

- CI run `48635449111`, on `3009c57`, conclusion `success`. Its collected line: `tests: passed
  (10448 tests collected, 10448 passed`. That's 131 more than the 10,317 at `1f58c0d`. It also
  printed `recorded failures: 0 failed` and `all checks: passed`, with the words and exception
  text checks passing.
- The local run on `0910e39` collected 10,449. That count included the test the review removed.
- The commits after `3009c57` change only this report.

## Files changed

- New: `src/sds/modules/github/default_branch.py`, `src/sds/modules/github/head_call.py`.
- Changed:
  - `src/sds/modules/github/writer.py`: choices 1 and 2.
  - `src/sds/modules/github/repository.py`: choice 2, with one docstring sentence for the second
    permit.
  - `src/sds/modules/github/reader.py`: choice 3, with docstring lines for the new read and its
    one exact-path GET (build quality 7).
  - `src/sds/modules/github/__init__.py`: choice 6.
- Tests:
  - New: `tests/modules/github/test_default_branch.py`,
    `tests/modules/github/test_default_branch_head.py`,
    `tests/modules/github/test_permit_for_the_repository.py`, and
    `tests/modules/github/head/{conftest,test_head_call,test_rule_23,test_rule_30}.py`.
  - Edited, as pre-authorized: `tests/modules/github/test_rule_{23,25,30}.py` and
    `tests/modules/github/conftest.py` (fixtures only).
- This report.

## Self-review

- The writer's behavior is unchanged. It runs the same three requests on the same permits, in the
  same order, and gives the same reasons in the same order. Its test files pass untouched.
- Every other read sends exactly what it sent before. `_get` builds the same path and passes the
  same permit through `_send_get`. The reader's rule 25 test asserts that every other read's URL
  stays under `<repository.path>/`.
- The reader gets one more allowed request, the repository's own path. `permit_for` isn't widened;
  the read uses the separate exact permit (rule 26).
- The branch name in the ref path is validated by `a_branch` and screened for the token before
  it's used, as the writer does. It isn't URL-quoted, also as the writer does. `a_branch` allows
  no character that needs quoting in a path.
- No reason in the leaf or the call module repeats a reply, a name, or a commit from outside.
- No import cycle. The leaf imports only `replies`, `answers`, and `repository`.

## Concerns

- **`branch_writer.py` reaches a private writer name.** It calls `GitHubWriter._ref_commit` (lines
  248 and 297), and `branch_writer.py` isn't a file I own here. So the writer keeps
  `_ref_commit = staticmethod(ref_commit)` as a one-line alias, with a comment saying where the
  parse lives. That's a second name for one function, not a copy of its logic. A later piece can
  have `branch_writer` import `default_branch.ref_commit` and drop the alias.
- **Two callers each do the token check.** The reader and the writer each screen the default
  branch's name for the token in three lines, between `default_branch_text` and
  `a_default_branch`. HQ's choice 1 keeps the token out of the leaf, so the check can't live
  there unless the leaf takes the token or a scrubber. If HQ wants one home for the check, a later
  piece could pass the caller's scrub function in.
- **The test database name.** The handoff names a database pattern only for orchestrator work.
  I used `sds_test_hq_w_502`, following earlier sds reports, and dropped it when I finished.
- Two scratch files went directly into `/tmp` (the PR body and a check log), not into a new
  directory there. I removed both.
- The standards section covers everything this change touches.

## Rules followed

- **5** (the flow runs one way): no stage or flow code changes. The read only reads.
- **6** (every stage is accounted for): no stage changes. The call module lets Release record its
  head check in piece (b).
- **21** (work never waits silently; a retry is safe): the read only sends GETs. It's safe to run
  again, and a fresh read is a new call name (choice 5). The reader's timeout and the outbound
  guard are unchanged.
- **25** (a module acts only on what its piece of work names): the reader reads only its one
  repository. The new read takes no argument, and its only extra request is the exact repository
  path, on an exact permit. The rule 25 tests cover both GETs. Nothing is deleted.
- **30** (everything from outside is checked before it's used): both GitHub replies are parsed
  strictly into couldn't check. `head_call.read_reply` refuses any other shape, an answer of not
  there, and another commit, in fixed words. The rule 30 tests are in
  `tests/modules/github/head/test_rule_30.py` and `tests/modules/github/test_rule_30.py`.
- **9, 10, 16, 27, 34, 36** (Verify and Release acceptance, rollback, and holds): don't apply
  here. This piece adds only the read Release will use in piece (b) for D-140's check that the
  head is the merged commit. Nothing here accepts, deploys, rolls back, or holds.
- **11** (the record names who acted): no record entry is written here.
- **28** (the record only ever adds): no record code changes.
- **18** (no instance holds the full hosting credential): no hosting credential is involved. The
  read uses the reader's GitHub token, as every other read does.
- **19** (a member's app can't reach its instance): the instance reads GitHub. Nothing goes back.
- **23** (a secret never appears on a command line, in a log, or in the record): the token goes
  only into the Authorization header. A branch name holding it is refused before it's put in a
  path. Every reason is scrubbed. The call's reply never holds a reason or a branch name. The
  tests are in `tests/modules/github/test_rule_23.py`, `tests/modules/github/head/test_rule_23.py`,
  and `test_default_branch_head.py`.
- **26** (each part has only the access its job needs): the reader gets exactly one more allowed
  request, the repository's own path, on its own exact permit. `permit_for` isn't widened.
- **14** (instances differ only in settings and secrets): no instance-specific code. The
  repository comes from the station.
- **15, 33** (one repeatable process to create an instance; everything pinned): no dependency or
  instance setup changes.
- **35** (the Warden's stop outranks everything): no lane or acting code changes.

## Build qualities

1. **Every fact has one home.** The default branch's parse, the ref parse, their reasons, the
   repository permit, and the asked text each have one home, shared by the writer, the reader,
   and the call. The `_ref_commit` alias is a name, not a copy (see concerns).
2. **Couldn't check is never fine.** Every failure of the read is couldn't check. Not there is
   refused in both directions of the call, and a couldn't check reply reads as couldn't check.
3. **One part does one job.** The leaf parses, the reader reads, and the call encodes. Each is
   small. `reader.py` grew by about 25 lines, to about 600.
4. **Parts talk through a stated contract.** The ask and reply shapes are in `head_call`'s
   docstring and checked by `asked` and `read_reply`, with tests.
5. **Tests prove behavior, and they run.** CI collected all 131 new tests, and they passed.
6. **Nothing dead stays.** The writer's moved code is gone. The alias is used by `branch_writer`.
7. **A document says what the code does.** The docstrings for `reader.py`, `repository.py`, and
   `__init__.py` cover the new read and permit.
8. **A standard that matters is checked by a machine.** The words, exception text, and areas
   checks passed. This change adds no standard.

## Standards followed

- **Code Brain 5** (never log or echo secrets): no reply text reaches a reason or the call's
  reply. The branch name is checked for the token before it's used, and every reason is scrubbed.
- **Code Brain 4** (never silently swallow an exception): the one new `except` in
  `a_default_branch` turns a `ValueError` into `CouldntCheck`. It's moved from the writer, with
  its "Not swallowed" comment. `asked` turns `CouldntCheck` into `ValueError`, as `put_call` does.
- **Code Brain 3** (structured JSON logs): no log line is added.
- **Code Brain 8** (no internals in an answer): reasons are fixed words. No-answer reasons name
  the error's type through the outbound guard, as before.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`**: ruff and pyright are clean. The
  repository's own `make check` passes, and its collected count is quoted from CI. Tests were
  written first, and they exercise behavior through the real outbound guard and permits.
- **sds's exception text check**: no code reads an exception's text. Matching is on types only.
