Outcome: done

# Report: the GitHub module writes a revert commit on a member's default branch (D-154, the revert's writer)

Worker W-527. Branch `hq/p2-s4-revert-writer`, based on `origin/main` at `5b4e8f3` (sds #169). `origin/main`
was merged before the final push and was already up to date.

## What I built

- **`src/sds/modules/github/revert_writer.py`**: `GitHubRevertWriter(repository, token: SecretValue, outbound,
  *, timeout)`. Its one public act is `roll_back(work, merged, before)`. `Rollback` checks the work's id
  (`check_text`) and both commits (`repository.a_commit`, full 40-character ids, never the same commit twice).
  It refuses with `ValueError` before any call, and it refuses a work's id that holds the token.
  The run goes:
  1. It reads the repository's node id and default branch in one GraphQL query (the deleter's read, now shared).
     A default branch that holds the token gives couldn't check. So does a repository with no default branch.
  2. It reads the default branch's head (`GET git/ref/heads/<branch>`), then `M` and `B`
     (`GET git/commits/{sha}`, and each reply must name the commit asked).
  3. If `M`'s first parent isn't `B`, the answer is **refused, not the merge**, with no write.
  4. If the head is `M`, it sends one `POST git/commits` with `{message, tree: B's tree, parents: [M]}`. It
     checks that the reply's tree and parents match what was sent, and that the new id is never
     forty zeros, `M`, or `B`. Then it sends one GraphQL `updateRefs` with `name: refs/heads/<default>`,
     `beforeOid: M`, `afterOid: the new commit`, and `force: false`. The answer is **done**, naming the commit
     and its tree.
  5. If the head is something else, the writer reads that commit. A commit whose only parent is `M` and whose
     tree is `B`'s tree is **already there**, with no write. Anything else is **refused, the branch moved**,
     with no write.
  6. A move that isn't known to be done is settled by one read of the head and is never sent again. The revert
     commit there gives done. `M` there gives **refused, GitHub's**, when GitHub refused, with GitHub's checked
     message as `githubs_reason`. When the outcome is unknown, `M` there gives **couldn't check**. Any other
     head is judged as in step 5.
  7. A commit create that GitHub refuses with a 4xx gives **refused, GitHub's**, and nothing is moved. Every
     unreadable reply, `NoAnswer`, or other status gives **couldn't check**. The module never asks again
     itself.
- **`revert_answers.py`**: `Revert` has four answers: done, already there, refused, couldn't check. `Why` has
  three cases: branch moved, not the merge, GitHub's. `RevertAnswer` is frozen, validated in
  `__post_init__`, and `__bool__` raises. Only done holds `tree`. Done and already there hold `commit`. Only a
  refusal for GitHub's reason holds `githubs_reason`.
- **`revert_call.py`**: `ask`, `asked`, `reply`, and `read_reply`, mirroring `branch_delete_call` and
  `put_call`. The reply never holds the reason. `read_reply` is strict.
- **`asked`** (rule 25) names the repository, the branch (once it's read), `M`, `B`, and what will be written:
  "in example-owner/example-app, roll the default branch main back from M: one commit on M whose files are
  those of B, and the branch moved to it only while its head is M".
- **The permit**: `permit_for_revert` builds an `ExactPermit`, judged by method, path, and exact body. It
  grows only as each read gives what the next request needs:
  - the id read, then `GET` of `M` and `B`;
  - the branch's `GET` once the default branch is found;
  - a head commit's `GET` once that head is read;
  - one `POST git/commits` with the exact body, once `B`'s tree is read;
  - one `updateRefs` with the exact body (default branch, `beforeOid` = `M`, `force` false), once the revert
    commit exists.

  It never allows a PATCH, a blob or a tree create, `force: true`, another branch, another `beforeOid`,
  another repository's id, or a pull request.
- **`modules/github/__init__.py`**: the map of files names the revert writer, its answers and call,
  `update_refs`, and `replies` (build quality 7).

### Moves to one home (item 5, build quality 1), behavior unchanged

| What moved | From | To |
|---|---|---|
| `GRAPHQL`, `NO_COMMIT`, `NODE_ID`, `NOT_FOUND`, `REPOSITORY_QUERY`, the mutation (was `DELETE_MUTATION`, now `UPDATE_MUTATION`, same text), `FoundRepository`, `id_read` | `branch_deleter.py` | `update_refs.py` |
| The parse of the id read (`_found`'s body) | `GitHubBranchDeleter._found` | `update_refs.found_repository` |
| `_update`, `_read_update`, `_error_type` (the `updateRefs` outcome: updated, refused, said gone, unknown) | `branch_deleter.py` | `update_refs.update_outcome`, `_read_update`, `_error_type`. `Outcome` replaces the deleter's private `_Outcome`, and the deleter maps refused and said-gone to its own fixed words through `SAID` |
| The `updateRefs` body's envelope | `branch_deleter.update_refs` | `update_refs.update_refs_body`. The deleter's `update_refs(node_id, branch, commit)` keeps its signature |
| `DeletePermit`, `Request` | `branch_deleter.py` | `repository.ExactPermit`, `repository.Request` (renamed, because the revert uses it too) |
| `_githubs_reason(reply)` | `writer.py`, also imported privately by `branch_writer.py` | `replies.githubs_reason` |
| `_created`, `_tree_and_parents`, and `_commit`'s "the reply names this commit" check | `branch_writer.py` | `replies.created`, `replies.tree_and_parents`, `replies.the_commit` |
| The `githubs_reason` validation in `PutAnswer` and `BranchAnswer` | each answer's own `_check_githubs_reason` | `write_answers.check_githubs_reason` |
| A reply's case and `githubs_reason` reads | `put_call._why`, `put_call._githubs_reason` | `_call_json.case_in`, `_call_json.githubs_reason_in`. One reason's wording now names what was asked: "the reply's case isn't one the write gives when it's refused" |

`tests/modules/github/branch_delete/test_rule_25.py` now imports `FoundRepository` and `id_read` from
`update_refs`. It's the same test count.

## Tests and checks run

- New folder `tests/modules/github/revert/`, with 228 tests: `conftest.py`, `test_rule_21.py`,
  `test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py`, `test_revert_writes.py`, `test_revert_call.py`,
  and `test_answers.py`. They cover each case the handoff lists:
  - Head `M` gives done, and the sent commit has `B`'s tree and the single parent `M`.
  - A second run after done gives already there with no write.
  - A moved head gives refused with no `POST git/commits` and no `updateRefs`.
  - When `M`'s first parent isn't `B`, the answer is refused with no write. This also covers `B` as the second
    parent and no parent.
  - An `updateRefs` refused while the settling read shows `M` gives refused, GitHub's.
  - An unknown outcome (eight kinds) settled by a head that's the revert gives done. Settled by `M`, it gives
    couldn't check, with `updateRefs` sent once.
  - Rule 23: the token is never in a URL, a body, another header, the `repr`, `asked`, a reason, or
    `githubs_reason`, even when echoed.
  - Rule 25: `dir()` gives only `roll_back`, and the permit refuses each other path, branch, method,
    `beforeOid`, `afterOid`, `force: true`, tree, parent, or message.
  - Rule 30: each malformed id read, head read, commit read, and created commit (wrong shape, short id,
    another tree or parents, forty zeros) gives couldn't check, never done.
- Collected count: 11,784 at the base, and 12,012 here, which is 228 more, all new. No test is skipped or
  marked.
- `ruff check`, `ruff format --check`, and `pyright` all pass on `src/` and `tests/modules/github`.
  `uv run pytest tests/modules/github tests/watch_and_report tests/release` gives 2,074 passed. The whole
  GitHub module plus `watch_and_report` gives 1,646 passed after the review fixes.
- `make check` with `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_527`: lint, format,
  types, recorded failures, areas, words, secrets, secret files, pins, and exception text all passed. Tests
  failed only on the host's PostgreSQL role logins. `pg_hba` trusts only `devon`, so 1,025 errors and 14
  failures are `fe_sendauth: no password supplied`. They are in `tests/record/*` (engine, migrations,
  rule 29, and every test that uses the `database` or `new_database` fixtures, including
  `tests/record/test_the_conveyor_on_the_record.py`), in the orchestrator's and others' record-backed tests,
  and in 4 tests in `tests/instance/web/test_health.py`. CI is the proof for those. None of them touches a
  file I changed. The final run, after this report was committed with a clean tree, reported 12,012
  collected and 10,972 passed. Its only listed failure is `tests/checks/test_make_check.py::
  test_the_clean_tree_is_passed`, which runs a nested `make check` on a copy of the tree. That copy's tests
  fail on the same `fe_sendauth` record and health tests, so this failure is the host too. Every other check
  passed: lint, format, types, recorded failures, areas, words, secrets, secret files, pins, and exception
  text.
- `code-standards risk --repo .`: **normal**, so no vendor review was needed.
- `/code-review` (high) on `origin/main...HEAD` found no correctness bugs and five nits. I fixed three:
  - A move GitHub answers with only `NOT_FOUND` now says "GitHub said the default branch isn't there".
  - `read_reply`'s reason for a bad work or a repeated commit is now "the reply's work and commits aren't a
    rollback's".
  - `githubs_reason` is now GitHub's first plain-text error message, not only the first error's.

  The other two are under concerns.

## Files changed

- New: `src/sds/modules/github/revert_writer.py`, `revert_answers.py`, `revert_call.py`, and `update_refs.py`.
- Changed: `src/sds/modules/github/__init__.py`, `_call_json.py`, `branch_answers.py`, `branch_deleter.py`,
  `branch_writer.py`, `put_call.py`, `replies.py`, `repository.py`, `write_answers.py`, and `writer.py`.
- Tests: the new `tests/modules/github/revert/` (8 files), and `tests/modules/github/branch_delete/test_rule_25.py`
  (imports only).
- This report.

No other file changed. I didn't need to change `test_json_object_home.py`'s `SITES` or
`word_exceptions.toml`.

## Self-review

- The writer never builds a tree or a blob. The tree is `B`'s, as read. The move is a fast-forward (the revert's
  parent is `M`), sent with `force: false` and guarded by `beforeOid` = `M`. GraphQL `updateRefs` accepts that
  for any branch, the default one included, so item 2 could be built as written.
- Every `except` catches only `CouldntCheck`, the guard's `NoAnswer`, the private `_GitHubRefused`, or the
  `ValueError` from a call's own shape check, and each has a "Not swallowed" note. Nothing branches on an
  exception's text.
- The deleter's behavior is unchanged. All 1,362 GitHub-module tests that existed before pass untouched, apart
  from one import line.

## Concerns

- **Already there trusts the shape, not the author.** The review raised this as a nit. A head whose only parent
  is `M` and whose tree is `B`'s tree counts as already there, even if a person, not SDS, wrote it. That's the
  handoff's definition (item 2). The files on the branch are what the rollback wants either way. If HQ wants
  only SDS's own commit to count, the check could also compare the commit's message with `Rollback.message`.
- **A dropped commit for each failed move.** Also a review nit. A run whose commit is made but whose move
  doesn't land leaves an unreferenced commit for GitHub to drop, and the module docstring says so. A retry
  makes another. This is harmless, as with the branch writer's unreferenced commits.
- The revert commit's message is SDS's own text: "Roll back M … SDS rolled back the merge M for the work
  <work> …". It holds the work's id, which is free text the caller supplies, and it's refused if it holds the
  token. The record's secret screen doesn't see the commit message, because the message goes to GitHub, not
  to the record. Rule 23's input check is the guard here, as with `GitHubBranchWriter`'s commit message.
- The Standards section names no rule about the size of a module's files. `revert_writer.py` is about 330
  lines, which is in line with `branch_writer.py` and `branch_deleter.py`.

## Rules followed

- **5 (the flow runs one way):** The writer only moves the default branch forward, to a new commit on top of
  `M`. Nothing returns to Decide, and nothing is force-moved.
- **6 (every stage is accounted for):** This piece doesn't apply yet, because no stage calls the writer. Every
  call gives one of the four answers, which the stage will record.
- **21 (never waits silently; a retry is safe):**
  - A second run after done gives already there with no write.
  - The move is sent once, and an unknown or refused outcome is settled by one read.
  - Couldn't check never claims done.
  - `test_rule_21.py` holds the tests.
- **25 (acts only on what its work names; says what before):**
  - The act takes exactly the work, `M`, and `B`, and refuses anything else before a call.
  - `asked` names the repository, the branch, `M`, `B`, and the write, and it's on every answer.
  - The exact permit allows only the named requests, for this repository and its default branch, with
    `beforeOid` = `M`.
  - `test_rule_25.py` holds the tests.
- **30 (everything from outside is checked):** Every GitHub reply goes through `replies`' checks: the id read,
  the ref, each commit's id, tree, and parents, the created commit's tree, parents, and id, the `updateRefs`
  outcome, and GitHub's message, which must match `GITHUBS_REASON` and must not hold the token. A reply of the
  wrong shape gives couldn't check. `read_reply` is strict. `test_rule_30.py` holds the tests.
- **9 (a breaking change can be rolled back):** This is the writer that makes the rollback possible. The
  Warden's choice and the stage's call are later pieces, and rule 9's own test belongs to them, as the
  handoff says.
- **36 (a rolled-back change is held):** This doesn't apply here, because the hold (D-156) is a later piece.
  Nothing in the writer retries a change.
- **11 (the record names who acted):** This doesn't apply here, because the writer writes nothing to the
  record. The revert commit's message says SDS wrote it. The stage's record entry will name the GitHub module.
- **28 (only adds to the record):** The writer doesn't touch the record. On GitHub it adds a commit and never
  rewrites history.
- **23 (a secret goes from the store to its user):** The token arrives as a `SecretValue` and goes only into
  the Authorization header through `outbound.send(credential=...)`. It's scrubbed from every reason, it's
  never in `repr` or `asked`, and input that holds it is refused. `test_rule_23.py` holds the tests.
- **35 (the Warden's stop outranks everything):** This doesn't apply here. The writer is called by nothing
  yet, and the stage that calls it runs under the orchestrator's stop.

## Build qualities

1. **One home for every fact:** The shared GraphQL, permit, reply-check, and GitHub's-reason helpers each have
   one home now, as the moves table above lists. The revert writer reuses them and adds no copy.
2. **Couldn't check is never fine:** Each unreadable reply, `NoAnswer`, unknown status, or unsettled outcome is
   couldn't check, and `__bool__` raises on both the enum and the answer.
3. **One part, one job:** `update_refs` holds the GraphQL ref update, `replies` holds reply checks,
   `revert_writer` holds the rollback, `revert_answers` holds its answers, and `revert_call` holds its call.
4. **A stated, checked contract:** `RevertAnswer.__post_init__` checks the answer's shape, and `revert_call`'s
   ask and reply are checked both ways.
5. **Tests prove behavior and run:** 228 new tests run, none skipped, each case driven through the real
   outbound guard and permit over the fake GitHub.
6. **Nothing dead stays:** The moved helpers' old copies are deleted, along with `DeletePermit` and `_Outcome`.
7. **Docs say what the code does:** The `__init__` map of files covers the new files, and each new module's
   docstring states its contract.
8. **A standard that matters is checked by a machine:** The rule tests and `make check`'s words, exception
   text, areas, and secrets checks all ran.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** The token goes only into the Authorization header. No reply
  body is kept, and a reason holds fixed words, an error's type, or a status. GitHub's message is kept only as
  `githubs_reason`, once it's checked and scrubbed. No log line was added.
- **Code Brain 4 (never silently swallow an exception):** Only `CouldntCheck`, the guard's `NoAnswer`, the
  private `_GitHubRefused`, and a shape check's `ValueError` are caught. Each catch becomes an answer with a
  reason, and each carries a "Not swallowed" comment.
- **Code Brain 3 (structured JSON logs):** This doesn't apply, because no log line was added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and pyright pass, and
  `make check` is the gate. Tests are behavior tests over the fake GitHub through the real guard. No
  suppression comment was added.
