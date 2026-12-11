Outcome: done

# Report: the GitHub module deletes a round's branch only while its head is SDS's commit (step 4, D-141 D)

Worker W-511. Branch `hq/p2-s4-branch-delete`, on `origin/main` at `761d431` (already up to date at
the final merge).

## What I built

- `src/sds/modules/github/branch_deleter.py`: `GitHubBranchDeleter.delete_branch(branch, commit)`.
  It takes only a name of `round_branch`'s shape (`sds/<20 hex>/round-<n>`, checked by
  `ROUND_BRANCH` and then `repository.a_branch`) and a commit (`a_commit`, and never forty zeros).
  It sends exactly two GraphQL requests to `api.github.com/graphql`:
  1. `repository(owner, name) { id defaultBranchRef { name } }` for the station's one repository;
  2. one `updateRefs` with a single `RefUpdate`: `name: refs/heads/<branch>`,
     `beforeOid: <commit>`, `afterOid: 0000…0000`, `force: false`.
  When `updateRefs` is refused or its outcome isn't known, it reads the branch once by REST
  (`GET …/git/ref/heads/<branch>`, as `branch_writer` does) and settles it. The mutation is never
  sent again in the run.
- `src/sds/modules/github/branch_delete_answers.py`: `BranchDelete` (`DELETED`, `LEFT`,
  `ALREADY_GONE`, `COULDNT_CHECK`, compared with `is`; `__bool__` raises) and `DeleteAnswer`.
  `LEFT` always holds the `head` it read. `COULDNT_CHECK` always holds a reason. The other two hold
  neither.
- `src/sds/modules/github/branch_delete_call.py`: `ask(branch, commit)`, `asked(text)`,
  `reply(branch, commit, answer)`, `read_reply(text, branch, commit)`, shaped like `head_call.py`.
  It writes JSON through `checks/json_text.compact_text` and reads it through `_call_json`. The
  reply holds `branch`, `commit`, `answer`, and `head` only for left. It never holds a reason or
  any of GitHub's words. Couldn't check reads back with the fixed `COULDNT_DELETE`.
- `src/sds/modules/github/__init__.py`: one docstring line naming the deleter and its call.

How the outcome settles:

| `updateRefs` | Branch read after | Answer |
|---|---|---|
| 200, `data.updateRefs` an object, no `errors` | not read | `DELETED` |
| any refusal or unknown outcome | head ≠ SDS's commit | `LEFT` (with that head) |
| any refusal or unknown outcome | head = SDS's commit | `COULDNT_CHECK` |
| unknown outcome, or every GraphQL error of type `NOT_FOUND` | 404 | `ALREADY_GONE` |
| GitHub's own refusal (a 4xx, or a 200 whose errors aren't all `NOT_FOUND`) | 404 | `COULDNT_CHECK` |
| anything | read fails or has the wrong shape | `COULDNT_CHECK` ("wasn't sent again") |

The outcome is unknown on: no answer, a status that is neither 4xx nor 200, a 200 that isn't
valid JSON or has the wrong shape, an empty or malformed `errors`, or a reply holding both a done
`updateRefs` and `errors`.

**GitHub's own refusal: I used a fixed reason, not the `GITHUBS_REASON` path.** The reason is
"GitHub refused the delete for its own reason", and no GitHub text reaches any reason.

### Small choices I made (the model leaves them open)

1. **The default branch comes from the same id read.** The read asks for `defaultBranchRef { name }`
   as well as `id`, so "never the default branch" costs no third request. If the round's branch is
   the default branch, the permit doesn't name the `updateRefs`. The answer is then `COULDNT_CHECK`
   with the fixed `DEFAULT_BRANCH` reason, and no mutation is sent. A repository with no default
   branch (`defaultBranchRef: null`) still deletes.
2. **The permit names whole requests: method, path, and body.** `DeletePermit` holds the exact
   `(method, path, body)` triples. It is a `Permit` to the outbound guard (method and path). Its
   `allows` also matches the exact body, and `_send` asks it before every request. So a REST
   DELETE, `force: true`, another ref or tag, another `beforeOid` or `afterOid`, another
   repository's id, the default branch, and `updateRefs` before the id read are all refused
   before anything is sent.
3. **"GitHub said the ref doesn't exist" is read from the GraphQL error's typed `type` field.**
   Every error in the reply must have type `NOT_FOUND`. A missing, mixed, or other type counts as
   GitHub's own refusal. This branches on a typed reply field, never on text.
4. **A node id must match `[A-Za-z0-9_=+/-]{1,200}` and must not contain the token.** If it did,
   the guard would refuse the mutation body.
5. **The commit is never forty zeros.** As `beforeOid`, zeros would mean "the ref must not exist".

## Tests and checks run

Tests came first: `tests/modules/github/branch_delete/` (184 tests). They use the fake `Outbound`
sender from `tests/modules/github/conftest.py`, so every request goes through the real guard.
- `test_branch_deletes.py`: each of the four answers; the exact two GraphQL requests and their
  variables; a refused precondition gives `LEFT` with the head read; GitHub's own refusal with no
  branch, or with SDS's commit still there, is couldn't check and never holds GitHub's text; the
  default branch is never deleted; an id read that fails sends no update; inputs of the wrong shape
  are refused and send nothing.
- `test_answers.py`: `DeleteAnswer`'s shape rules, and comparison with `is`.
- `test_branch_delete_call.py`: the call's round trip for each answer, its ask, and its refusals.
- `test_rule_21.py`: a second run is already gone. For each unknown outcome (7 kinds), a branch
  then gone gives already gone, SDS's commit gives couldn't check, and another head gives left. A
  failed read gives couldn't check. `updateRefs` is sent once every time.
- `test_rule_23.py`: the token appears only in Authorization, and never in a `repr`, a reason, or
  an answer, including when it is echoed in a GraphQL error, a 401, a 5xx, the id read, or a
  sender error.
- `test_rule_25.py`: one public method; the asked text names the branch and commit even when
  nothing was deleted; the permit's exact requests; and its refusals (REST DELETE, `force`,
  another ref or tag, another commit, a move, another repository's id, the default branch, a
  non-`sds/` branch, any other path or host, and `updateRefs` before the read).
- `test_rule_30.py`: malformed id reads (16 kinds) give couldn't check and send no update.
  Malformed update replies are unknown outcomes. Malformed branch reads give couldn't check.
  Malformed call replies (26 kinds) raise `CouldntCheck` without repeating the reply.

Results:
- `pytest tests/modules/github`: 1362 passed.
- `make check` (final, on the committed tree, with
  `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_511`):
  - lint, format, types, areas, words, secrets, secret files, pins, and exception text: **passed**.
  - recorded failures: `0 failed`.
  - collected line: `tests: failed (10965 tests collected, 9940 passed: …)`.
  - The count is 10,781 at `761d431`, plus the 184 tests I added. The figures are in the CI
    section below.
- **Why tests failed locally.** Every failing test needs PostgreSQL: 15 failed and 1010 errored,
  all with `fe_sendauth: no password supplied`. The fixtures in `tests/record/conftest.py` create
  their own login roles with no password. This machine's server, by `pg_hba_file_rules`, trusts
  only the user `devon` over TCP and asks every other role for scram-sha-256. My change doesn't
  touch this. I didn't change the server's configuration, and I put no password anywhere.
  `test_make_check.py::test_the_clean_tree_is_passed` fails for the same reason, through its
  nested `make check`. None of the failures is in the new tests or in `src/sds/modules/github/`.
- `code-standards risk --repo .`: `normal`, so no vendor-review.
- `/code-review` (medium) found two nits:
  - A reply holding both a done `updateRefs` and `errors` was read as a refusal. **Fixed:** it is
    now an unknown outcome, with a test added to the unknown cases.
  - GitHub's own refusal followed by a 404 is couldn't check, even if someone else deleted the
    branch at the same moment. **Left as is:** the handoff's choice 3 makes that case couldn't
    check.

## CI

**CI didn't run.** The PR is https://github.com/AlobarQuest/sds/pull/151. Its workflow run (started 2026-12-11T02:21:08Z) ended `failure`, with its one job `make check` given no runner and zero steps. This is the no-runner state of HQ gate G-136. Local collected line instead: `tests: failed (10965 tests collected, 9940 passed: …)`, failing only on the PostgreSQL tests described above. `recorded failures: 0 failed`. HQ reruns CI before merging.

## Files changed

- `src/sds/modules/github/branch_deleter.py` (new)
- `src/sds/modules/github/branch_delete_answers.py` (new)
- `src/sds/modules/github/branch_delete_call.py` (new)
- `src/sds/modules/github/__init__.py` (one docstring line)
- `tests/modules/github/branch_delete/`: `conftest.py`, `test_answers.py`,
  `test_branch_deletes.py`, `test_branch_delete_call.py`, `test_rule_21.py`, `test_rule_23.py`,
  `test_rule_25.py`, `test_rule_30.py` (all new)
- `docs/superpowers/reports/p2-s4-branch-delete-report.md` (this report)

## Self-review

- **Mirrors `branch_writer`.** It has the same constructor checks, `repr`, headers
  (`WRITER_HEADERS` and `WRITE_HEADERS`), `REFUSALS`, `ref_commit` read, scrub on every reason,
  and "Not swallowed" comments on each caught error. It imports `WORK_DIGITS` from
  `branch_writer` instead of copying it.
- **No REST DELETE anywhere.** No PATCH, no `force: true`. The only bodies sent are built by
  `id_read` and `update_refs`.
- **Nothing in `branch_writer.py`, `writer.py`, `repository.py`, or `answers.py` changed.** I
  changed no existing test, added no dependency, and added nothing to
  `recorded_failures.toml` or `word_exceptions.toml`.
- **Every caught exception is typed.** Each is `CouldntCheck` or `NoAnswer`, and nothing reads
  meaning out of an exception's text.

## Concerns

1. **GitHub's GraphQL error type for a missing ref is unverified.** I couldn't check that
   `updateRefs` gives `NOT_FOUND` when the ref doesn't exist: the handoff forbids network calls,
   and HQ's introspection covers the schema, not error types. If GitHub uses another type, a
   second run after a real delete is still safe, but its answer is wrong. GitHub's refusal is
   followed by a 404, which gives `COULDNT_CHECK`, not `ALREADY_GONE`. Rule 21's "no harm" holds;
   only the answer is less useful. HQ may want to confirm this against GitHub before a stage calls
   the delete.
2. **The same is true of a stale `beforeOid`.** I assumed `updateRefs` answers it with `errors`,
   as its atomic, precondition-checked description implies. Any refusal there is settled by the
   branch read, so a wrong guess can't turn into `DELETED`.
3. **Local PostgreSQL tests can't run on this machine.** See above. CI, or a server that trusts
   the test-created roles, is where they run.
4. **The round-branch shape is written twice.** `ROUND_BRANCH` restates the shape
   `round_branch`'s f-string builds (`WORK_DIGITS` is shared). `branch_writer.py` is off-limits,
   so the pattern couldn't move there. If HQ wants one home (build quality 1), a later change can
   move `ROUND_BRANCH` beside `round_branch`.

## Rules followed

- **5** (the flow runs one way): no stage calls the delete yet, and nothing here moves work
  between stages.
- **6** (every stage is accounted for): doesn't apply; no stage's record is written here. Which
  stage deletes is left for Watch and report's scoping.
- **21** (never waits silently; a retry is safe): the outbound guard's timeout covers every
  request. `updateRefs` is sent once per run. An unknown outcome is settled by one read. A branch
  already gone is `ALREADY_GONE`, so the whole delete can be run again (`test_rule_21.py`).
- **25** (acts only on what the work names; says what it will delete first): `asked_to_delete`
  names the branch and commit before anything is sent, and the call's ask names both too. The
  permit names each exact request, body included, and refuses a REST DELETE, `force`, a ref
  outside `refs/heads/sds/`, and the default branch (`test_rule_25.py`).
- **30** (what arrives from outside is checked): every field of each GraphQL and REST reply is
  checked before use, and so is the call's reply text (`test_rule_30.py`).
- **9, 10, 27, 36**: don't apply. Nothing is rolled out, accepted, released, or rolled back here.
- **11** (the record names who acted) and **28** (only adds to the record): don't apply. Nothing
  here writes the record; the deletion's entry is left out on purpose.
- **12** (an instance holds only its client's secrets) and **18** (no full hosting credential):
  the deleter holds only the one repository's GitHub token it is given. No hosting credential is
  involved.
- **23** (a secret goes from the store to its user only): the token goes only into the
  Authorization header, through the outbound guard. It is scrubbed from every reason, never in a
  `repr`, and never in a reply's text (`test_rule_23.py`).
- **35** (the Warden's stop): doesn't apply. Nothing here acts on its own; a stage that calls it
  will sit under the stop.

## Build qualities

1. **One home:** headers, refusals, `WORK_DIGITS`, the ref parse (`default_branch.ref_commit`),
   the JSON reads (`_call_json`) and the JSON text (`compact_text`) are all reused, not copied.
   The round-branch pattern is the one exception (concern 4).
2. **Couldn't check is never fine:** there are four answers, and every unknown or unreadable case
   is `COULDNT_CHECK` or is settled by the read.
3. **One part does one job:** the answers, the delete, and the call are separate files.
4. **A stated contract, checked:** `DeleteAnswer.__post_init__` checks the answer's shape, and
   `read_reply` checks the call's shape. Both are tested.
5. **Tests prove behavior and run:** 184 new tests, all passing.
6. **Nothing dead stays:** every constant and function is used.
7. **Documents say what the code does:** the module docstrings and the `__init__` line describe
   the delete as built.
8. **A standard checked by machine:** lint, types, words, and exception-text checks all pass.

## Standards followed

- **Code Brain 5 (BLOCK), no secrets echoed:** the token is only in the Authorization header. No
  reply text, request body, or token reaches a reason.
- **Code Brain 4 (BLOCK), no swallowed exceptions:** every caught error becomes a named answer or
  an unknown outcome, with a "Not swallowed" comment saying why.
- **Code Brain 3 (BLOCK), structured logs:** no log line was added.
- **Code Brain 8 (WARN), no internals in an answer:** `NoAnswer` names only the error's type, and
  every other reason is in fixed words.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** ruff lint and format pass,
  pyright passes, and the tests are behavior tests through the real outbound guard with a fake
  sender. Rule tests are named `test_rule_<n>.py::test_rule_<n>_…`.
- **Not covered by the handoff's standards:** none found.
