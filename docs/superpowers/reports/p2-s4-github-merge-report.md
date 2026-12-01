Outcome: done

# Report: the GitHub module, the merge into a member's default branch (W-381)

- Branch: `hq/p2-s4-github-merge`, from `origin/main` `b628409`.
- PR: AlobarQuest/sds#25, against `main`. It isn't merged.
- Commits: `06bb725` (the rule tests, before the code), `a2802e8` (the writer), `e0b9dd8`
  (review fixes), `a80fbcd` (the advisor's test gaps and checked sources), and this report's
  updates.

## What I built

### The call, and why it holds the contract

The write is GitHub's **Update a reference**, `PATCH /repos/{owner}/{repo}/git/refs/{ref}`, with
`ref` `heads/<default branch>`, body `{"sha": <candidate>, "force": false}`.

I checked the following points against GitHub's OpenAPI description, for the API version this
module sends (`descriptions/api.github.com/api.github.com.2022-11-28.json` in
`github/rest-api-description`, read on 2026-12-01). The REST pages are
`docs.github.com/en/rest/git/refs#update-a-reference` and `#get-a-reference`.

- **`sha`**: "The SHA1 value to set this reference to". The branch is set to the candidate commit
  itself, so what lands is the commit Verify checked, matched by its SHA (rule 27). No merge
  or squash commit is made.
- **`force`**: "Indicates whether to force the update or to make sure the update is a fast-forward
  update. Leaving this out or setting it to `false` will make sure you're not overwriting work."
  Default `false`. The writer sends `false` explicitly, because the docs' example sends `true`.
- **Responses**: 200, 409 (Conflict), and 422 ("Validation failed, or the endpoint has been
  spammed"). The 200 body is a Git Reference: `ref`, `node_id`, `url`, and `object` with `type`,
  `sha` (40 characters), and `url`.
- **Get a reference** (`GET /repos/{owner}/{repo}/git/ref/{ref}`): "If the `:ref` doesn't match an
  existing ref, a `404` is returned." It gives one object, never a list of prefix matches. The
  `ref` parameter is `x-multi-segment`, so a branch's slashes go into the path as they are.
- **Get a repository**: `default_branch` is a required string.

**Merge a pull request isn't the call.** HQ's belief holds. Its `sha` parameter is "SHA that pull
request head must match to allow merge", and its 409 is "Conflict if sha was provided and pull
request head did not match". No parameter names the base branch's commit. Its `merge_method` is
`merge`, `squash`, or `rebase`, and each lands a commit GitHub makes: a merge commit, a squash
commit, or rebased copies. None is the commit Verify checked, so none holds rule 27.

**What the fast-forward guards, and what the read before it guards.**

- `force: false` makes GitHub take the write only if the branch's commit is an ancestor of the
  candidate. It doesn't compare the branch with the commit Verify saw.
- That comparison is the writer's own read, just before the write. If the branch isn't at the
  commit Verify saw, it refuses and sends nothing.
- The read and the write aren't one atomic step. A branch that moves between them off the
  candidate's line can't be fast-forwarded, so GitHub refuses it. A branch that moves along the
  candidate's line (to a commit between the verified commit and the candidate) still ends at the
  candidate. In both cases nothing anyone pushed is lost, and what lands is the candidate itself.
- I judged that this holds point 1's contract, and that no call holds it more tightly:
  - REST has no compare-and-swap on a ref. Update a reference's body has only `sha` and `force`.
  - GraphQL's `updateRefs` has one. Its `RefUpdate.beforeOid` is "The value this ref needs to
    point to before the update" (GitHub's GraphQL schema, `docs.github.com/public/fpt/schema.docs.graphql`,
    read on 2026-12-01). But the repository is named in the request's body, so a permit can only
    name `POST /graphql` and can't confine the write to one repository (rule 25).
  - The REST docs don't say whether the fast-forward check is atomic, or which of 409 and 422 a
    non-fast-forward gets, so the writer relies on neither.

### The writer (`src/sds/modules/github/writer.py`)

`GitHubWriter(repository, token, outbound, *, timeout)` has one public method:
`put_on_default_branch(candidate, verified)`. The two arguments are the commit Verify checked, and
the default branch's commit Verify saw. Each must be 40 lowercase hex characters, or `ValueError`
is raised before anything is sent.

The steps are as follows:

1. Read the repository (`GET /repos/{o}/{r}`) for `default_branch`. The name must have a branch's
   shape and must not hold the token.
2. Read the branch's ref (`GET .../git/ref/heads/{branch}`). `ref` must be that branch's, `type`
   must be `commit`, and `sha` must be a commit.
3. If the branch holds the candidate (it's the candidate, or the candidate is its ancestor), the
   answer is **already there**, and nothing is written.
4. If the branch isn't at the verified commit, the answer is **refused, the default branch moved**.
5. If the verified commit isn't an ancestor of the candidate, the answer is **refused, the
   candidate isn't built on the commit Verify saw**.
6. Send the write once. A 200 whose ref is that branch's, `type` `commit`, and `sha` the candidate
   is **done**, with the candidate.
7. A 4xx is a refusal. The writer reads the branch again to tell the case, never GitHub's text:
   - the branch holds the candidate: already there;
   - the branch moved: refused, the default branch moved;
   - otherwise: refused, GitHub refused.

   GitHub's `message` is added to the reason only when it's 1 to 200 printable ASCII characters
   on one line.
8. Anything else is an unknown outcome: no answer, a timeout, a 5xx, a redirect, or a 200 of the
   wrong shape or naming another commit. The writer reads the branch once to settle it. If the
   branch holds the candidate, the answer is done. Otherwise it's **couldn't check**, saying the
   write may still land. It's never sent again.

Ancestry is the read half's `GitHubReader.is_ancestor`, reused through a reader the writer builds
over the same guard and token.

### The permit (rule 25)

`permit_for_write(repository, branch)` allows exactly three (method, path) pairs on
`api.github.com`:

- `GET /repos/{o}/{r}`;
- `GET .../git/ref/heads/{branch}`;
- `PATCH .../git/refs/heads/{branch}`.

The first read, made before the branch is known, goes through a permit that allows only
`GET /repos/{o}/{r}`. The comparison reads go through the read half's own GET-only permit,
unchanged. Every request goes through `Outbound.send` unchanged, which sends a non-GET once.

### The answers (`src/sds/modules/github/write_answers.py`)

`PutAnswer(asked, answer, commit, why, reason)` has the following fields and invariants:

- `answer` is a `Put`: done, refused, already there, or couldn't check.
- Done and already there hold the commit the branch holds, and no reason.
- Refused holds a `Why` (`BRANCH_MOVED`, `CANDIDATE`, or `GITHUB`) and a reason.
- Couldn't check holds a reason only.
- Neither `Put` nor `PutAnswer` can be read as true or false.

The read half's `GitHubAnswer` has three answers and no case, so a write has its own type, built
the same way.

### The statements

`src/sds/modules/__init__.py` gains what the writer takes in and gives out, and nothing else
changed. The module's docstring in `src/sds/modules/github/__init__.py` now names the writer, since
it said "its read half". I changed no other line of the read half.

## Small choices I made

- **"The candidate moved" has no trigger for a write addressed by SHA.** A commit can't move. I
  read the handoff's case as "the candidate isn't that commit", that is, it isn't built on the
  commit Verify saw. It's `Why.CANDIDATE`. A candidate that GitHub doesn't hold makes the
  comparison 404, which is couldn't check, and nothing is written.
- **Already there covers a branch that has moved past the candidate.** A call after the write
  took, made once someone has pushed on top, answers already there with the branch's commit.
  It doesn't answer "moved".
- **A settled unknown outcome is done,** with the commit the branch holds. This applies when the
  read finds the candidate, or a descendant of it. The writer can't tell its own write from
  someone else's. Either way the branch holds the candidate.
- **A refusal whose case can't be read is refused with `Why.GITHUB`,** and the reason says what
  couldn't be checked. GitHub's refusal is certain, so it isn't couldn't check.
- **The default branch is read from GitHub for each write,** not given by the caller. GitHub is the
  one place it lives (build quality 1), and a renamed default branch is followed.
- **4xx means GitHub didn't take the write,** for any 4xx. That includes the 401, 403, and 429
  the page doesn't list, because a 4xx is a refused request by HTTP's meaning. 5xx and the rest are
  unknown, because the request may have been applied.
- **Requests name the writer** (`User-Agent: sds-github-writer/1`). Only the write sends
  `Content-Type: application/json`.

## Version 1: what I kept, and from where

I read these at orchestrator `6d63d245`:

- `src/orchestrator/services/landing/lane_act.py`: "A row whose outcome is unknown is settled in a
  step of its own" by a read, before anything else. I kept this as: an unknown outcome is settled
  by one read, and the write isn't sent again.
- `src/orchestrator/services/landing/pr_merge.py`: "if it succeeds and the response is lost,
  asking again answers 405, which is shaped exactly like a refusal." Also "Reconcile before
  recording a refusal". I kept this as: a 4xx is followed by a read, and a branch that holds the
  candidate is already there, never refused. A ref update has no such 405, but the lesson holds.
  Its "the call NAMES the adjudicated head, and the remote refuses anything else" is kept as the
  SHA itself: the branch is set to the named commit.
- `src/orchestrator/services/landing/estate_pr_merge.py`: the required `expected_head_sha` "with no
  default". I kept it: both commits are required arguments with no default. Its squash with
  trailers isn't kept, because a squash commit isn't the candidate (rule 27).
- `src/orchestrator/services/landing/interfaces.py`: `NEVER_SENT`, an outcome known not to have
  been sent, is never recorded as unknown. I kept it as: anything refused before the send
  (`ValueError`, the permit's `Refused`) raises, and every read before the write that fails is
  couldn't check with nothing written.

- `submit_merge` in `pr_merge.py` and `estate_pr_merge.py` (ORC-279's merge call): its `sha`
  "closes the window between deciding and doing atomically". That holds for a pull request's head
  only, which is why the base is checked here by a read and by the fast-forward. Its reading of
  the reply wasn't kept: `bool(body.get("merged"))` reads a missing field as a value (rule 30).
  Here every field of the reply is checked, and anything else settles by reading.

These weren't kept, because the handoff leaves them to Release: the lock against two merges at
once, the record's row, the admission cascade, the off switch, and the pace and window.

**ARCH-008 stays open; this piece doesn't change it.** A private repository on GitHub's Free plan
has no branch protection. This writer doesn't rely on protection: its own read and GitHub's
fast-forward check guard the branch. Where protection exists, GitHub's refusal of the write comes
back as refused with `Why.GITHUB` and GitHub's reason. What Verify reads as required checks on
such a repository is still the open decision.

## Detail rules

- **44** (ADR-0019: production deploys go through change-manager, with acceptance criteria, a
  window, and a rollback plan; a rollback point-back is followed by a revert): **later pieces**.
  These belong to the Release stage, and to Watch and report. The writer makes no deploy and
  checks no acceptance.
- **68** (ADR-0032: starting work and `pr-merge` each take a change-window override with a
  reason):
  **dropped here**. The writer has no window, and so nothing to override. The sort tags it
  "assumes one estate", and a client's window is the Release stage's to design.
- **76** (ADR-0038: the orchestrator merges update-bot pull requests through an App; the inert lane
  needs a head current with its base and freshens it):
  - Kept as a stated contract and tested: SDS's own call puts the change on the default branch,
    not a workflow in the client's repository.
  - Freshening a branch (ORC-167) is left out, as the handoff says: Verify runs again instead.
  - The population and the App belong to later pieces and the landlord.
- **108** (landing machinery):
  - The App's `contents: write` and the grant check at each token mint belong to the landlord's
    token issue (README question 3).
  - `update-branch` with an expected head is left out (ORC-167).
  - The hold matcher and the ledger's single writers are the Release stage's and the record's.
  - Kept here as a stated contract and tested: a write names the commit it expects (the verified
    commit and the candidate), acts only on its one repository's default branch, and can be run
    again without harm.
- **272** (lanes reach GitHub through a write-only push App and a read-only App): **the landlord's**.
  The writer takes a token it's given. It reads through the read half's GET-only permit and writes
  only the one ref. Which App's token that is, and its permissions, the landlord decides. The
  write needs `contents: write`.

## Rule tests: what each holds, and what's left

The rule tests are in `tests/modules/github/writes/`, committed in `06bb725` before the code. They
sit one directory below the read half's tests, so the read half's files stay as they were.
`--import-mode=importlib` lets the two `test_rule_<n>.py` names live side by side.

| Rule | What this piece's tests hold | What's left, and where |
|---|---|---|
| 21 | No answer, or a 5xx, is settled by one read and never sent again. It's done if the branch holds the candidate, and couldn't check otherwise, including when the read can't settle it. A second call after the write took is already there and sends no write. A branch past the candidate is already there | Every stage's time limit and alert are the orchestrator's. Release's lock against two merges at once is Release's |
| 23 | The token goes only into Authorization: not the URL, the body, another header, `repr`, or a reason, even when GitHub echoes it in a refusal, a `default_branch`, or a sender's error. A token given as text, or as a commit, raises `ValueError` whose text doesn't repeat it | The record and logs never holding it are the record's piece. The token's issue is the landlord's |
| 25 | One public method. The permit allows each of the three exact requests, and refuses 15 others: another repository, owner, branch, or ref kind, and POST, PUT, DELETE, or GET on the write's path. A refused request sends nothing. The write goes to the repository's own default branch. A bad commit, or a writer built without a `Repository`, sends nothing | A delete saying what it deletes doesn't apply: nothing deletes. Which repositories a stage may name is the stages' |
| 27 | The write sets the branch to the candidate with `force` false, and done names the candidate. A moved default branch, or a candidate not built on the verified commit, is refused with no write, even when GitHub would take it. A reply naming another commit is never done. A branch that moves while the write is sent is refused, moved. No pull request is merged | Running Verify again when the branch moved, and checking acceptance first, are Release's (rules 10 and 27) |
| 30 | A `default_branch`, ref, or written ref of the wrong shape is couldn't check: missing, of another type, another ref, a tag, a bad SHA, a list, NaN, or not JSON. A failed read before the write is couldn't check with no write. GitHub's reason is repeated only as short plain text | A client's request, and what a model returns, are Intake's and Make's |

No rule test is on `recorded_failures.toml`. None needs a later area.
`tests/modules/github/writes/test_writes.py` holds ordinary tests:

- the answer's invariants;
- each 4xx's case;
- a refusal whose case can't be read;
- a refusal with a deeply nested body;
- a redirect on the write;
- the headers.

## Tests and checks run

- **`make check`**, on `a80fbcd` (the last commit before this report's PR details), with `SDS_TEST_DATABASE` naming my test
  database `sds_test_hq_w_381` (made for this run, and left in place):

  ```text
  lint: passed (210 Python files)
  format: passed (210 Python files)
  types: passed (210 Python files)
  tests: passed (2916 tests collected, 2915 passed …)
  recorded failures: 1 failed
    tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
  areas: passed (211 files of code)
  words: passed (219 files)
  secrets: passed (247 files, and 345 versions of files and 28 commits)
  all checks: passed
  ```

  The one recorded failure is already listed on `main`. It isn't mine. The one test not passed
  is that listed test, which the recorded failures line judges.
- **CI** (run `46686237456`, on `a80fbcd` merged with `main`): `all checks: passed`, with
  `tests: passed (2946 tests collected, 2945 passed …)`. CI collects 30 more tests than my run
  because `main` had moved on since `b628409`, and CI checks the PR merged into it.
- **An earlier run without `SDS_TEST_DATABASE`** gave tests couldn't check, from the record's
  tests. That's this machine's setup, not this change. CI sets the variable.
- **Collected tests:** 2,798 on `origin/main` (`b628409`), and 2,916 after: 118 added.
- **Mutations.** The mutations ran on a copy of the committed tree (`git archive` into `/tmp`),
  each applied in turn, with the writer's tests run after each. The copy's file was restored after
  each. All six were caught, on `a2802e8` and again on `e0b9dd8`:

| Mutation | Caught by |
|---|---|
| The base check is dropped | `test_rule_27_a_moved_default_branch_is_refused_and_nothing_is_written` |
| The write is sent again after no answer | `test_rule_21_no_answer_is_settled_by_reading_and_never_sent_again` (both cases), `…no_answer_and_a_branch_still_at_the_verified_commit…`, and a rule 23 test (5 in all) |
| A 5xx is read as done | `test_rule_21_a_server_error_after_sending_is_unknown_until_a_read_settles_it` (500, 502, 503, 504), and one more (5 in all) |
| The token goes into the URL | `test_rule_23_the_token_goes_only_in_the_authorization_header`, and 53 more whose reads the guard then refuses or the fake doesn't route (54 in all) |
| The permit allows any method | `test_rule_25_a_request_the_permit_doesnt_name_is_refused_and_sends_nothing` (6 cases) |
| `force` is sent as true | `test_rule_27_the_write_sets_the_branch_to_the_candidate_itself_fast_forward_only` |

- **`code-standards risk`:** `normal`, so no vendor review is required.
- **`/code-review`** (medium, `main...HEAD`): four nits, all applied in `e0b9dd8`:
  - After a 4xx, a branch past the candidate gave "moved", where the paths before the write and
    after an unknown outcome give already there. All three paths now agree. Tested.
  - A failed comparison while settling said "the branch couldn't be read". It now says "what the
    branch holds couldn't be checked".
  - `Content-Type` went on body-less GETs. It now goes only on the write. Tested.
  - A deeply nested refusal body raised `RecursionError` out of the reason's parse. It's caught
    now, and the status is given alone. Tested.

## Files changed

- `src/sds/modules/__init__.py` (the statement)
- `src/sds/modules/github/__init__.py` (the docstring names the writer)
- `src/sds/modules/github/writer.py` (new)
- `src/sds/modules/github/write_answers.py` (new)
- `tests/modules/github/writes/conftest.py`, `test_rule_21.py`, `test_rule_23.py`,
  `test_rule_25.py`, `test_rule_27.py`, `test_rule_30.py`, `test_writes.py` (new)
- `docs/superpowers/reports/p2-s4-github-merge-report.md` (this report)

## Self-review

- I used the standard library only, and added no dependency, setting, or logging. The code
  imports from `sds.identity_and_secrets` and the read half only. `sds.checks.result` doesn't
  fit, for the same reason the read half gives.
- I changed nothing in `src/sds/identity_and_secrets/`, nor the reader's behavior, its permit, or
  its tests.
- Tests never touch the network. Every request goes through the real guard into the read half's
  fake GitHub. The test token is the read half's made-up value, with neither a BWS nor a GitHub
  token's shape.
- The words check passes, with no exception added. GitHub's field names (`force`, `refs`,
  `default_branch`) aren't on the list.

## Concerns

- **A moved default branch can't be fast-forwarded.** Once the branch moves off the candidate's
  line, this candidate can never land; the answer is refused, moved. Something has to build a new
  candidate on the new commit, and Verify has to run on it. The model says Verify runs again, but
  rebuilding the candidate is left out (ORC-167), and so is putting it on a branch (D-99). Until
  Release designs that, a busy default branch could refuse every candidate.
- **The read before the write isn't atomic with it** (see the earlier section on the call). GitHub
  can take a write whose branch moved along the candidate's line in that window. What lands is
  still the candidate, and nothing is lost. If HQ reads the contract as needing an atomic
  compare-and-swap, the contract needs restating: REST has none.
- **A branch that requires a pull request refuses this write.** GitHub's "About protected
  branches" page says: "If you enable required reviews, collaborators can only push changes to a
  protected branch via a pull request". The rulesets page says: "You can require that all changes
  to the target branch be associated with a pull request." By default, admins and roles with the
  "bypass branch protections" permission aren't held to the rule, and a ruleset can let a GitHub
  App bypass it. So on a member whose default branch requires a pull request, the writer answers
  refused with `Why.GITHUB` unless the landlord's token is allowed to bypass. A pull request
  merge doesn't land the candidate itself (rule 27), so it isn't a way round this. Whether SDS
  needs the bypass, or onboarding requires members to drop that rule, is for HQ. I didn't treat it
  as a stop point: the call holds the contract, and a refusal is reported truthfully.
- **A ref update skips a pull request's merge-time checks.** It runs no merge queue and closes no
  pull request; GitHub marks a pull request merged when its head reaches the base. Branch
  protection and rulesets still apply to a ref update, and their refusal comes back as refused
  with `Why.GITHUB`. On a Free plan's private repository there's no protection (ARCH-008), so the
  writer's own read is the only guard there.
- **The token needs `contents: write`,** plus the read half's needs, for the comparison and the
  repository read. That's the landlord's token issue (README question 3).
- **The read half's `replies.object_from` doesn't catch `RecursionError`.** A 200 reply with a
  deeply nested body, to a read or to the write, would raise out of the module instead of giving
  couldn't check. It's the read half's code, which the handoff says not to change, so I left it.
  It's a small fix in `replies.object_from`.
- **The rule tests sit one directory deeper than CLAUDE.md names** (`tests/modules/github/writes/`,
  not `tests/<area>/test_rule_<n>.py`). The read half reported the same. They run and pass, but
  `recorded_failures.toml` couldn't name one of them; none is recorded.
- **The timeout is the guard's, per socket operation.** A write and its reads can take several
  timeouts in all: up to three repository and ref reads, comparisons with the guard's GET retry,
  and one write. Release's time limit has to allow for that.
- **No standard covers an outbound write's settle step.** The settle-by-reading pattern follows
  the handoff and version 1's landing code, not a Code Brain rule.

## Rules followed

- **5 (the flow runs one way):** the writer only puts a candidate forward onto the default branch.
  It returns nothing to Decide and never rolls back.
- **6 (every stage is accounted for):** doesn't apply. The writer writes nothing to the record;
  Release records its use.
- **9 (a change that breaks the app never rolled out):** doesn't apply here. The writer makes no
  rollback, and it never lands anything but the candidate Verify checked.
- **10 (two acceptances):** doesn't apply. Checking acceptance before the write is Release's. The
  writer only refuses.
- **11 (the record names who acted):** doesn't apply. The writer acts as a module, and Release
  records that.
- **12 (an instance holds only its own client's secrets):** the writer takes one token for one
  repository. The landlord issues it only for the client's own repositories.
- **18 (no instance holds the full hosting credential):** the writer takes a short-lived token it's
  given, and holds no hosting credential.
- **21 (a retry is always safe):** the write is sent at most once. An unknown outcome is settled
  by reading, and a repeated call after the write took is already there. Tested.
- **23 (a secret goes from the store to the thing that uses it):** the token goes only into the
  Authorization header, and it's scrubbed from every reason. Tested.
- **25 (a module acts only on what its piece of work names):** one repository, its default branch,
  and three exact requests. Nothing deletes. Tested.
- **27 (Release puts live the exact candidate Verify checked):** the branch is set to the
  candidate's own commit, fast-forward only. The write is refused unless the branch is at the
  commit Verify saw and the candidate is built on it. Tested.
- **28 (SDS only adds to the record):** doesn't apply. Nothing writes the record.
- **30 (everything from outside is checked before it's used):** every field read from GitHub is
  checked, an unknown value is couldn't check, and GitHub's text is repeated only when it's short
  plain text. Tested.
- **35 (the Warden's stop outranks everything):** doesn't apply here. The stop is Release's to ask
  before calling the writer, as the handoff says.
- **36 (a rolled-back change is held):** doesn't apply. The writer doesn't roll back.

Build qualities:

- **1:** the read half's commit and branch shapes, its reply checks, `is_ancestor`, and its
  headers are reused, not copied. The default branch is read from GitHub.
- **2:** the write has four answers, and couldn't check is never done or refused.
- **3:** `writer.py` and `write_answers.py` each do one job.
- **4:** `PutAnswer`'s invariants and the permit are checked contracts.
- **5:** the tests prove behavior, and six mutations are caught.
- **6:** nothing is dead.
- **7:** the statements and docstrings say what the code does.
- **8:** the areas and words checks pass.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** every `except` turns the error into a
  stated answer, with an inline note. These are no answer or a wrong-shaped reply settled by
  reading, couldn't check with its reason, and a refusal whose GitHub text can't be parsed given
  by status alone. None passes silently.
- **Code Brain 5 (never log secrets):** nothing logs. Reasons are scrubbed, and errors name types
  only (the guard's).
- **Code Brain 3 (structured JSON logs):** I added no logging, as the handoff asks.
- **Code Brain 6 and 68:** no `print()`. Each predicate answers one question, and the unmatched
  case is refused explicitly. For example, a status that isn't 200 and isn't a 4xx is unknown,
  never done.
- **Infra Brain 591, 592, and 593:** no BWS token anywhere. The test token is
  `made-up-github-token-for-tests`.
- **Security standards:** secrets are never printed, logged, committed, or put on a command line.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff and Pyright pass in
  `make check`. Tests run under `make check` with no skips or marks, and CI runs the same command.
- I added no suppression comment (`# noqa` or `# type: ignore`).
