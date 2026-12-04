Outcome: done

# Report: the GitHub module reads the files a candidate changed from its base

Worker W-418. Branch `hq/p2-s4-github-files-changed`, PR #57 (open, not merged). Built on
`origin/main` at `35a2668`, which includes sds #56.

## What I built

`GitHubReader.files_changed(base, candidate)` in `src/sds/modules/github/reader.py`. It returns a
`GitHubAnswer[frozenset[str]]` and is never not there. The read works as follows:

1. It checks both commits with `a_commit`. A commit of the wrong shape raises `ValueError` and sends
   nothing.
2. It sends one GET, through the permit, to `compare/{base}...{candidate}`, with no query and no
   paging parameters.
3. It checks the comparison's status and merge base with `_ancestry`, which `is_ancestor` now
   shares (choice 2). Only `ahead` or `identical`, with a merge base of `base`, goes on. `behind`
   and `diverged` are couldn't check, with the reason "the candidate isn't built on its base". A
   comparison that disagrees with itself keeps `is_ancestor`'s reasons.
4. It reads `files` as a list. A list of `FILE_LIMIT` (300) files or more is couldn't check, with
   the reason "GitHub's comparison lists N files, and may leave files out" (choice 5).
5. Each file gives its paths through `_paths`. `filename` must be text. `status` must be one of
   `FILE_STATUSES`, GitHub's documented seven. A rename also gives `previous_filename`, which must
   be text. Every other status gives `filename` alone (choice 4).
6. `identical` with no files gives the answer with an empty set (choice 3).

Each reason comes from `replies` or the read itself, and names only commits, counts, and field
names, never a path. `_answer` passes it through `scrub` (choice 6). The Modules area's statement in
`src/sds/modules/__init__.py` names the new read in one sentence. It says "GitHub's limit of files"
without the number, so 300 has one home, `FILE_LIMIT`.

## Scope amendment from HQ

HQ answered my question
(`docs/superpowers/reports/p2-s4-github-files-changed-question-answered.md`). It chose option 1,
with the optional part, and added two existing test files to my scope for these changes only:

- `tests/modules/github/test_rule_25.py`: `READS` lists `files_changed`. The test
  `test_rule_25_the_reader_has_the_five_reads_and_no_other_method` is renamed
  `test_rule_25_the_reader_has_its_reads_and_no_other_method`, and still checks the exact set. The
  GET-only test also calls `files_changed`. Its `assert len(github.sent) >= 5` is unchanged.
- `tests/modules/github/test_rule_23.py`: `every_read` also calls `files_changed`, so the
  token-placement and token-in-reason checks cover it.

No other existing assertion changed. In `conftest.py`, `Made.comparison` takes an optional list of
files, and `Made.file` builds one listed file. Existing callers get the same body as before.

## Tests and checks run

- New tests in `tests/modules/github/test_files_changed.py`, 34 collected. I wrote them first; they
  failed at import (`files_changed` and `FILE_LIMIT` didn't exist), then passed with the code. They
  cover the following:
  - Each status except a rename gives `filename` alone, even with `previous_filename` present
    (copied included).
  - A rename gives both paths, several files give all their paths, and `identical` with `[]` gives
    an empty set.
  - 299 files are given whole. 300 and 301 are couldn't check, and `FILE_LIMIT` is 300.
  - Behind, diverged, and `ahead` or `identical` with a merge base that isn't `base` are couldn't
    check, each with its exact reason.
  - These files are couldn't check: an unknown status, no status, no `filename`, a non-text or
    empty `filename`, a rename with no or a non-text `previous_filename`, a file that isn't an
    object, and no `files` list.
  - A 404, a 502, and a body that isn't JSON are couldn't check through the reader's existing
    handling.
  - A distinctive path is absent from every shape and limit reason, and `asked` names both commits.
  - The read sends exactly one GET, with no body and no query, to the comparison's URL on the
    repository.
  - A commit of the wrong shape, as base or candidate, sends nothing.
- Mutations, each run on the committed code and then restored with `git checkout`:
  - `>= FILE_LIMIT` changed to `> FILE_LIMIT`: 1 failed
    (`test_a_list_at_githubs_limit_may_leave_files_out_so_is_couldnt_check[0]`).
  - Drop `previous_filename` (a rename returns `(path,)`): 4 failed (the rename test, the
    every-file test, and the two rename-shape cases).
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_418 make check` on the final tree, with
  this report: `all
  checks: passed`. It also reported `recorded failures: 0 failed`, `words: passed`, `secrets:
  passed`, and `tests: passed (5117 tests collected, 5117 passed)`.
- Collected tests: 5083 before, from `35a2668` (5117 less the 34 new; matches #56's report). 5117
  after.
- CI: run 47307798663 on `4d74638` (built on `35a2668`), conclusion `success`. It reported `all
  checks: passed`, `recorded failures: 0 failed`, `words: passed`, `secrets: passed`, and `tests:
  passed (5117 tests collected, 5117 passed)`. The tests check took about 13 minutes 59 seconds,
  from `types: passed` at 09:35:12 to `tests: passed` at 09:49:11 UTC. The whole `make check` step
  took 14 minutes 17 seconds. CI on `ab03ef6`, the last code commit with
  the report in place: run 47311603298, conclusion `success`. It reported `all checks: passed`,
  `recorded failures: 0 failed`, `words: passed`, `secrets: passed`, and `tests: passed (5117 tests
  collected, 5117 passed)`. The tests check took about 12 minutes 26 seconds, from 09:59:47 to
  10:12:13 UTC. The commit that adds this line changes only the report.
- `code-standards risk --repo .`: `normal`, so no vendor review.
- `/code-review` (medium) on `origin/main...HEAD` found four nits:
  - I folded two overlapping tests into others. The behind and diverged reason test became rows
    with exact reasons in the not-built-on-base test. The path-leak test that duplicated a shape
    row is removed, and its `asked` assertion moved to the rename test.
  - Not changed: "300 files exactly is refused". That's HQ's choice 5: GitHub gives no count to
    tell a list of exactly 300 from a cut-off one.
  - Not changed: "the limit test only pins the constant". The boundary tests use `FILE_LIMIT`, so
    this test is the one that fails if the constant moves away from GitHub's documented 300.

## Files changed

- `src/sds/modules/github/reader.py`: `files_changed`, `FILE_STATUSES`, `FILE_LIMIT`, and
  `_paths`. `is_ancestor`'s check moved into `_ancestry`.
- `src/sds/modules/__init__.py`: one sentence for the read.
- `tests/modules/github/test_files_changed.py`: new.
- `tests/modules/github/conftest.py`: `Made.comparison` takes files, and `Made.file`.
- `tests/modules/github/test_rule_25.py` and `tests/modules/github/test_rule_23.py`: the scope
  amendment.
- `docs/superpowers/reports/p2-s4-github-files-changed-report.md`: this report.

## Self-review

- `is_ancestor`'s tests pass unchanged after its check moved into `_ancestry`, including all
  `test_rule_30` comparison cases.
- `replies.py` didn't need a new helper: `text`, `one_of`, and `items` cover every field.
- The read is one sitting long, and each fact has one home. The seven statuses live in
  `FILE_STATUSES`, the limit in `FILE_LIMIT`, and the ancestry check in `_ancestry`.

## Small choices I made

- The name is `files_changed`, and `asked` is "the files {candidate} changed from {base}".
- A comparison with no `files` key is couldn't check, even for `identical`. GitHub's schema marks
  `files` optional, but a missing list can't be told from a list that wasn't sent. I've only seen
  GitHub send `files: []` for an identical comparison, though I didn't check that against GitHub in
  this session.
- `ahead` or `identical` with the wrong merge base keeps `is_ancestor`'s own reason, rather than
  "the candidate isn't built on its base". Both are couldn't check, and the shared check keeps one
  reason for each case.
- A `copied` file gives only `filename`, as choice 4 says, even when GitHub sends
  `previous_filename`.

## Concerns

- The tests check took about 14 minutes in CI, within a minute of the 15-minute line for
  revisiting it. This piece adds 34 fast tests (under 0.2 seconds for the whole GitHub area), so
  the time is in other areas, but the next piece may cross the line.

- I didn't fetch GitHub's documentation in this session, because the handoff rules out network
  use. The 300-file limit, the seven statuses, and "the first page lists the files" are from
  GitHub's REST reference as I know it. HQ may want to confirm them against the live page.
- I created the test database `sds_test_hq_w_418` with `createdb`, and left it in place.
- `docs/superpowers/reports/p2-s4-github-files-changed-question-answered.md` appeared in the
  worktree as HQ's answer. I haven't committed or changed it.

## Rules followed

- 5 (the flow runs one way): the read is a read only, and nothing returns to an earlier stage.
- 6 (every stage is accounted for): doesn't apply. No stage or record changes; calling the read from
  Verify is left out on purpose.
- 21 (work never waits silently; a retry is always safe): the read uses the reader's timeout through
  the outbound guard, and a GET can be repeated without harm.
- 25 (a module acts only on what its work names): the read takes only the two commits its caller
  gives and sends one GET inside the repository's permit. `test_rule_25` lists the read exactly,
  and its GET-only test calls it.
- 30 (everything from outside is checked before it's used): status, merge base, the list, each
  file's status, `filename`, and `previous_filename` are checked. Anything unknown or of the wrong
  shape is couldn't check, and a list that may be short is never given as whole.
- 9 (a change that breaks the app never rolled out): doesn't apply directly. The read supplies
  Verify's files check, and gives no undercount for it to accept.
- 10 (two acceptances): doesn't apply. No acceptance changes.
- 16 (SDS checks a step done by hand): doesn't apply. No step done by hand.
- 27 (Release puts live the exact candidate Verify checked): the read takes exact commits, never a
  branch name, so the paths belong to one candidate commit.
- 34 (Make can't change what Verify checks): the read compares against a base its caller gives and
  reads GitHub, not anything Make produces.
- 11 (the record names who acted): doesn't apply. Nothing is added to the record.
- 28 (SDS only adds to the record): doesn't apply. Nothing touches the record.
- 12 (an instance holds only its own client's secrets): the reader holds one repository's token.
  The read takes no other token or repository.
- 23 (a secret never appears in a log or the record): the token goes only in the Authorization
  header, and every reason is scrubbed. `test_rule_23`'s `every_read` calls the read. No reason
  names a path either.
- 35 (the Warden's stop outranks everything): doesn't apply. The read starts no acting.

## Build qualities

1. One home: `_ancestry` holds the check `is_ancestor` used to hold alone. `FILE_STATUSES` and
   `FILE_LIMIT` are named once.
2. Couldn't check is never fine: every reply that can't be trusted, and a list that may be short,
   is couldn't check, never an answer.
3. One job each: `files_changed` reads, `_ancestry` checks ancestry, and `_paths` reads one file.
4. A stated contract, checked: the docstring and the Modules statement say what the read gives, and
   the tests check it, including the reason texts.
5. Tests prove behavior and run: 34 new tests, two mutations each failing a test, all in
   `make check`.
6. Nothing dead stays: no unused code; the old inline check moved, not copied.
7. Documents match the code: the module statement and docstrings describe the read as built.
8. Standards checked by a machine: `make check` runs lint, format, types, words, and secrets on the
   change.

## Standards followed

- Code Brain 4 (never silently swallow an exception): the read raises `CouldntCheck` for every
  problem, and `_answer` turns it into the third answer with its existing inline reason. No new
  `except` was added.
- Code Brain 5 (never log secrets, tokens, or bodies): nothing is logged. The token stays in the
  header, and reasons hold no token, path, or GitHub text.
- Code Brain 3 (structured JSON logs): doesn't apply. The change adds no logging.
- Roads `linting-formatting`, `ci-gate`, and `testing-strategy`: Ruff lint and format and the type
  check pass. `make check` passes locally and in CI, and the tests were written first, with
  mutations shown.
