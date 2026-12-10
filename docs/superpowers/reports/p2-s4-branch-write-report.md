Outcome: done

# Report: the GitHub module writes a round's candidate as one commit on a new branch

Worker W-496. Branch `hq/p2-s4-branch-write`, from `origin/main` at `0b435fe`. Before the final
push I merged `origin/main` at `b635299` (#133, the landlord caller) in `9adda7e`. The merge was
clean.

## What I built

- `src/sds/modules/github/branch_writer.py`:
  - `round_branch(work, round)` gives `sds/<the first 20 hex characters of the work's SHA-256>/round-<n>`,
    checked with `repository.a_branch`. It uses `identity_and_secrets.values.fingerprint_of`, the
    shared SHA-256 helper, so there's no second hash call.
  - `Written(path, content, mode)` and `Removed(path)` are the changes. Each refuses its own path
    with `ValueError` before anything is sent. The checks are `check_text` and `check_path` from
    `propose.what_it_may_touch` (reused), then a NUL and a `.git` segment. `Written` also refuses
    content that isn't `bytes`, and any mode other than `100644` or `100755`. A symlink, a
    submodule, and a folder are refused by name.
  - `permit_for_branch(repository, base, branch, *, head=None)` names the exact `(method, path)`
    pairs. It adds `GET .../git/commits/<head>` only when given the head that the branch read
    returned. The writer builds that second permit after the read.
  - `GitHubBranchWriter.write_round(work, round, base, message, changes)` is its one public method.
    It sends, in order: the base commit read, one blob per written file (base64), the tree on the
    base's tree (removed files as `sha: null`), the commit with the base as its one parent, and the
    reference. On a 4xx or an unknown outcome of the reference request, it reads the branch and
    sends nothing again.
- `src/sds/modules/github/branch_answers.py`: `BranchWrite` (done, already there, refused,
  couldn't check), `Why` (`TAKEN`, `GITHUB`), and `BranchAnswer`. It mirrors `write_answers.py`,
  and both `__bool__`s raise. It reuses `GITHUBS_REASON`.
- `src/sds/modules/github/__init__.py`: docstring only. It names both writes. `writer.py` is
  unchanged: its docstring says that writer has one write, not that the module does.

### Small choices the model leaves open

1. **A 4xx before the reference** (blob, tree, or commit) is refused, `Why.GITHUB`, with GitHub's
   bounded message. Any other status but 201, or no answer, is couldn't check. Nothing after it is
   sent.
2. **A 4xx on the reference whose branch read fails** is refused, `Why.GITHUB`, and the reason
   says the case couldn't be checked. This follows `writer.py`'s `_refusal`. A branch read that
   returns 404 leaves the refusal GitHub's own.
3. **After an unknown outcome**, a branch holding the round's tree on the base is **already
   there**, as choice 6 says, even when the commit is the one this run made. A branch that isn't
   there yet is couldn't check, since the request may still land.
4. **The commit read back:** a malformed `parents` (not a list, or an entry without a commit SHA)
   is couldn't check. A well-formed list that isn't exactly `[base]` (none, two, or another
   parent) means the branch is taken. I read choice 9's "must name one parent" as a shape check on
   each parent, and the count as part of the match.
5. **The created commit** must name the tree just built and `[base]`. Otherwise it's couldn't
   check, and the reference request is never sent.
6. **Each blob's SHA** is compared with git's own SHA-1 of the content sent
   (`blob <len>\0<content>`, `usedforsecurity=False`). A mismatch is couldn't check (rule 30).
7. **A 201 reference reply** is checked with `GitHubWriter._ref_commit` against the new commit. A
   reply of the wrong shape, or one that names another commit, is settled by the branch read.
8. **A `.git` segment** is refused in any case (`.GIT` too), because git refuses it that way on
   case-insensitive file systems.
9. **Input holding the token** (the message, a path, or a file's content) is refused with
   `ValueError` before anything is sent. Without this check, the outbound guard would refuse
   partway through, after blobs were sent.
10. **The removed file's entry** is sent as `path`, mode `100644`, type `blob`, and `sha` null,
    which is HQ's choice. The module docstring says so, and also says a commit made in a run whose
    reference wasn't created is left for GitHub to drop.
11. `changes` is a `list` or a `tuple` with at least one change. Nothing else is accepted.

## Tests and checks run

- Written first, in `tests/modules/github/branch/`: `test_branch_writes.py`, `test_inputs.py`,
  `test_round_branch.py`, `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, and
  `test_rule_30.py`, with `conftest.py`. That's 234 tests. The double is the read half's
  `FakeGitHub`, inherited from `tests/modules/github/conftest.py`, plus `FailsOnRef`, which raises
  only on the reference request.
- **Collected tests:** 9,652 before, at `0b435fe`; 9,886 after, on this branch before the merge;
  10,009 after merging `b635299`, which brought #133's tests.
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_496 make check`, on `f0980ea`: `all
  checks: passed`. lint, format, types, tests (9,885 collected, 9,885 passed), `recorded
  failures: 0 failed`, areas, words, secrets, secret files, and pins.
- After the review fixes (`a5016bb`) and the report's commit (`890b50d`):
  `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_496 make check`, on a clean tree:
  `all checks: passed`. Every check passed, `tests: passed (9886 tests collected, 9886 passed)`,
  and `recorded failures: 0 failed`.
- Two earlier `make check` runs failed in tests, each because of my own process, not the change:
  - The first ran at the same time as a `make check` that the code-review subagent started
    against the same test database.
  - The second failed one test, `tests/checks/test_make_check.py::test_a_copy_leaves_out_only_the_proofs`.
    That test compares a copy of the tree, made when the run starts, with the files on disk at
    the end. I wrote this report while the run was going.
  - A run of the whole suite alone gave `9886 passed in 762.12s`.
- **CI** (PR #134, run 48566324145, on `890b50d` merged with `b635299`): `all checks: passed`,
  `tests: passed (10009 tests collected, 10009 passed)`. The `make check` step took 9 minutes 17
  seconds, and the job took 9 minutes 44 seconds. Locally the suite takes about 12.7 minutes
  on a loaded machine, 162 seconds of it in `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`.
- **Mutations**, each run against `tests/modules/github/branch`, and each caught:

  | Mutation | Tests failed |
  |---|---|
  | `"force": True` added to the reference body | 4 |
  | Tree check dropped: already there on the parent alone | 7 |
  | Parent check dropped: already there on the tree alone | 3 |
  | Both dropped: already there on any existing branch | 17 |

- `code-standards risk --repo .`: `normal`. `vendor-review` wasn't needed.
- `/code-review` (high) gave three findings:
  - A docstring line over 100 characters, written after my first `make check`. Fixed.
  - An unhashable mode raised `TypeError` instead of `ValueError`. Fixed, and a test case added.
  - Private names used across modules. Not changed; see the concerns.

## Files changed

- New: `src/sds/modules/github/branch_writer.py` and `src/sds/modules/github/branch_answers.py`.
- Docstring only: `src/sds/modules/github/__init__.py`.
- New: `tests/modules/github/branch/` (`conftest.py` and seven test files).
- This report.

## Self-review

- Every request goes through the real outbound guard and a permit of exact pairs. The tests show
  only `GET` and `POST` are sent, every path is under the repository's `/git/`, and no body holds
  `force`.
- The reference request is sent once in every path. The rule 21 tests count it.
- A reason never holds file content, a path, or the token. GitHub's echoed message is scrubbed,
  and it's dropped as GitHub's reason when it holds the token.
- Every `except` carries a `# Not swallowed:` reason, or re-raises as `CouldntCheck`.

## Concerns

1. **Private names imported across modules.** The writer reuses `writer._githubs_reason` and the
   static method `GitHubWriter._ref_commit` by import, as choice 8 asks. Making them public, or
   moving them to `replies.py`, is a stop point under this handoff, so I didn't. The code review
   flagged it as a coupling risk: a later piece could move both into `replies.py`.
2. **201 replies through `replies.object_from`.** `object_from` reads only a 200, and `replies.py`
   isn't mine to change. `_created` checks the 201 itself, then hands the body to `object_from` as
   a 200 reply. A later piece could give `object_from` the status to expect.
3. **API version header.** HQ checked the docs at `X-GitHub-Api-Version: 2026-03-10`. The module's
   `HEADERS` sends `2022-11-28`, and I reused `WRITER_HEADERS` (one home), so this write sends
   `2022-11-28` too. These four endpoints have the same shape in both versions, as far as the
   handoff's facts and the existing code show. I didn't treat this as a disagreement about what
   GitHub does, but HQ may want to choose one version for the module.
4. **`replies.commit` for a blob's or a tree's SHA.** Its reason reads "GitHub's sha isn't a
   commit" for a tree or a blob too. The shape check is right; only the wording is off.
5. **`BranchAnswer` repeats `PutAnswer`'s checks** with its own enums, as choice 2 asks. A later
   piece could share the checks, if a third write appears.
6. **A `make check` is easy to spoil.** It fails if another run shares the test database, or if
   a file is written in the tree while it runs. A reviewer subagent's `make check` does the first,
   so a later worker could tell the reviewer not to run it.

## Rules followed

- **5, the flow runs one way:** the write makes a branch and never touches the default branch
  (only Release does), and it sends nothing back to an earlier stage.
- **6, every stage is accounted for:** doesn't apply here. This is a module's write; Make's join,
  which records it, is left out by name.
- **21, work never waits silently; a retry is safe:** blobs, trees, and commits are
  content-addressed. The reference request is sent once. A second run finds the round already
  there, by tree and parent, never by commit SHA. Tested in `test_rule_21.py`. The time limit is
  the guard's timeout on each request.
- **25, a module acts only on what its piece of work names:** exact `(method, path)` permits for
  one repository, a head commit's read only for the head the branch read returned, and the
  reference body built only from `round_branch`. Tested in `test_rule_25.py`. Nothing is deleted.
- **30, everything from outside SDS is checked:** each reply's status, JSON shape, and SHAs are
  checked. The blob SHA is matched with git's hash of the content, the created commit's tree and
  parent are matched, and so are the read-back commit's SHA, tree, and parents. Tested in
  `test_rule_30.py`.
- **34, Make can't change what Verify checks:** the write takes the files it's given and runs no
  command. Nothing here touches Verify's checks.
- **11, the record names who acted:** doesn't apply. This piece writes no record; the record
  naming the branch is left out by name.
- **28, SDS only ever adds to the record:** doesn't apply, for the same reason. It writes to
  GitHub, never to the record.
- **37, a model's work has a budget:** doesn't apply. No model is called.
- **12, an instance holds only its own client's secrets:** the writer takes one repository and its
  one token as a `SecretValue`, and holds nothing else.
- **23, a secret goes from the store to the thing that uses it:** the token goes only into the
  Authorization header. It's scrubbed from every reason, and dropped from GitHub's reason. Input
  holding it is refused before anything is sent. Tested in `test_rule_23.py`.
- **35, the Warden's stop outranks everything:** doesn't apply here. The stop is checked by the
  conveyor that calls Make's join, which is out of scope.

## Build qualities

1. **One home:** the module reuses `check_path`, `check_text`, `fingerprint_of`, `a_branch`,
   `a_commit`, `a_count`, `replies.*`, `WRITER_HEADERS`, `REFUSALS`, `GITHUBS_REASON`,
   `_githubs_reason`, and `_ref_commit`. The branch's name lives only in `round_branch`.
2. **Couldn't check is never fine:** there are four answers, and every unknown is couldn't check
   with a reason. Both `__bool__`s raise.
3. **One part, one job:** answers, writer, and naming are separate. Each function is under
   complexity 10 (Ruff C90 passes).
4. **A stated contract, checked:** `BranchAnswer.__post_init__` refuses an answer that contradicts
   itself, and the tests prove it.
5. **Tests prove behavior and run:** 234 tests, 7 rule-test files, and four mutations, all caught.
6. **Nothing dead:** every helper has a caller.
7. **Docs say what the code does:** the module docstring states the order of requests, the
   removed entry's fields, how a second run is settled, the commit left for GitHub to drop, and
   the permit.
8. **A standard checked by a machine:** doesn't apply. This piece adds no check.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** each `except` either re-raises as
  `CouldntCheck`, or carries a `# Not swallowed:` comment and gives an answer with the reason.
- **Code Brain 5 (never log secrets):** nothing is logged. Reasons hold no token, file content,
  path, or full reply text, only GitHub's bounded, scrubbed message.
- **Code Brain 3 (structured JSON logs):** doesn't apply. This piece adds no logging.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and pyright
  pass. `make check` is the gate. The tests are behavior tests through the real outbound guard,
  with mutations run.

## Final check

`make check` on `9adda7e`, the merge with `origin/main` at `b635299`, on a clean tree: `all
checks: passed`, with lint, format, types, areas, words, secrets, secret files, and pins passed,
`tests: passed (10009 tests collected, 10009 passed)`, and `recorded failures: 0 failed`. Only
this report changed after that run. CI's run on the final push is on PR #134.
