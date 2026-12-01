Outcome: done

# Report: the GitHub module, read half (W-366)

- Branch: `hq/p2-s4-github-read`, from `origin/main` `5039bf2`.
- PR: see the PR opened from this branch against `main`. It isn't merged.

## What I built

### The outbound guard (`src/sds/identity_and_secrets/outbound.py`, ORC-320)

`Outbound` is the one transport for a request that may hold a credential. `Outbound.send` takes
the method, the host, the path, the query, the headers, the caller's permit, the credential, and a
timeout. The timeout has no default. The guard always uses https.

- **Path judgement before the permit.** The guard refuses a path that holds anything outside
  RFC 3986's path characters, including control characters, spaces, `?`, `#`, a backslash, a bad
  `%` escape, and non-ASCII text. It resolves `.` and `..` segments first (RFC 3986 section 5.2.4,
  `without_dot_segments`). It then refuses a path that still holds a dot segment once decoded
  (`%2e%2e`, or `x%2F..%2F`), because a server that decodes could resolve that path to another
  one. Only then does it ask `permit(method, host, path)`, about the resolved path, which is the
  path it sends. This fixes the lead that ORCH-033 names for this row.
- **The credential's one route.** The credential is a `SecretValue`, revealed only when the
  Authorization header is built. The guard refuses:
  - an `Authorization` header given as text;
  - a `Host` header (found by the vendor review);
  - a header without a `User-Agent`;
  - a header, or a credential, holding characters that could add another header. A refused
    credential is never repeated.
- **No redirect.** A 3xx reply is `NoAnswer`, giving couldn't check, and isn't tried again. The
  real sender also never follows a redirect, and adds every header as unredirected, so urllib
  can't copy one to another request.
- **Errors carry no secret.** A sender's exception becomes `NoAnswer` naming only its type, raised
  `from None`. A refusal's text is scrubbed with `scrub`.
- **Bounded retry, GET only.** A GET answered 502, 503, or 504, or one that raises `OSError`
  (timeouts included), is tried again. It gets 3 attempts in all, with a 2-second wait through an
  injected `sleep`. The guard gives the last gateway reply, or raises the last `NoAnswer`. Any
  other method, status, or error gets one attempt.

`src/sds/identity_and_secrets/https_sender.py` is the real sender. It uses urllib's opener built
with `ProxyHandler({})`, so no proxy comes from the environment, and with a redirect handler that
makes no new request. Every HTTP status is a reply. A body over 16 MiB is refused.

The identity and secrets statement gains one paragraph, a single sentence, about the guard.

### The GitHub reader (`src/sds/modules/github/`, ORC-278, ORC-280, ORC-281, and ORC-279's read)

The reader is built from three things:

- `Repository(owner, name)`, each checked against GitHub's name shape. A name is never `.` or `..`.
- The token, as a `SecretValue`.
- The injected `Outbound`, and a timeout with no default.

Its permit allows only `GET`, on `api.github.com` (fixed), for paths under
`/repos/<owner>/<name>/`. The reads take no repository, so a caller can't name another one. A
commit, branch, check name, number, or page limit of the wrong shape raises `ValueError` before
anything is sent. The reader has exactly five public methods, all reads:

| Read | Endpoint | Not there when |
|---|---|---|
| `check_run(commit, name, page_limit=)` | `GET commits/{sha}/check-runs?check_name=&filter=latest` | GitHub lists none, and `GET commits/{sha}` shows the commit exists |
| `is_ancestor(ancestor, descendant)` | `GET compare/{a}...{d}` | Never |
| `pull_request(number)` | `GET pulls/{n}` | Never |
| `workflow_runs(commit, page_limit=)` | `GET actions/runs?head_sha=` | GitHub lists none, and the commit exists |
| `required_checks(branch)` | `GET branches/{branch}/protection/required_status_checks` | Never |

Each read gives a `GitHubAnswer`: the answer with its value, not there, or couldn't check with a
reason. The token is scrubbed from every reason. The reason names GitHub's status or the field
that failed, and never repeats GitHub's own text.

### Where a reply proves absence

The following list records each choice the handoff asked me to make:

- **404 is never not there.** GitHub gives 404 both for what's absent and for what the token
  can't see, so every 404 is couldn't check. So are 401, 403, 422, 429, 5xx, a redirect, no
  answer, a body that isn't a JSON object, and a body of the wrong shape.
- **Check run.** An empty list proves nothing alone: the endpoint filters by name, and GitHub's
  docs list only a 200. Not there needs a second read that shows the commit exists (a 200 whose
  `sha` is that commit). Same-named runs that disagree on status or conclusion are couldn't
  check (version 1's unanimity rule, from `github_checks.py`). Agreeing runs give one
  `CheckRun(name, status, conclusion)`. The conclusion is `None` until the status is `completed`.
- **Workflow runs.** An empty list is not there only at a commit that exists, as for check runs.
- **Ancestor.** The comparison's `status` (`ahead`, `identical`, `behind`, or `diverged`) gives
  the answer. The merge base has to agree with it: the ancestor for `ahead` or `identical`, the
  descendant for `behind`, and neither for `diverged`. Otherwise it's couldn't check. It has no
  not there.
- **Pull request.** It has no not there. `merged` has to be present and a boolean (a version 1
  lesson from `deploy_watcher`: a missing `merged` was read as not merged). `state` is `open` or
  `closed`, and a merged pull request that's open is couldn't check. `merge_commit_sha` is given
  only once merged, since before a merge it's GitHub's test merge (version 1 and GitHub's docs).
- **Required checks.** It has no not there. A branch with no protection, or no required status
  checks, is a 404, so couldn't check, never "no required checks". A 200 has to list `contexts`
  and `checks` naming the same checks. A 200 with both empty gives the answer `()`: GitHub's own
  reply says none are required.

### Checks on what GitHub returns (rule 30, `replies.py`)

- A commit is 40 lowercase hex characters.
- Status is one of `queued`, `in_progress`, `completed`, `waiting`, `requested`, or `pending`.
- Conclusion is one of `success`, `failure`, `neutral`, `cancelled`, `skipped`, `timed_out`,
  `action_required`, or `stale`. These come from GitHub's REST reference; GitHub alone sets
  `stale`. Workflow runs use the same set, so an undocumented `startup_failure` is couldn't check.
- Numbers are `int` and not `bool`. Text is non-empty.
- A conclusion on a run that isn't completed is couldn't check. So is a run listed at another
  commit or under another name.
- JSON's `NaN` and `Infinity` are refused.

### Pages (rule 30)

`_pages` asks for each page by number, through the permit, with `per_page=100`. It never follows
GitHub's `Link` header, which is outside data and would take the token along. The list has to
come to `total_count`, and that count has to be the same on every page. Past the caller's page
limit the answer is couldn't check, never part of a list given as whole. Duplicate workflow run
ids are couldn't check.

## Version 1: what moved, and from where

- From `src/estate_clients/confined.py`, these moved:
  - the permit-first transport;
  - type-only errors;
  - the required `User-Agent`;
  - the control-character refusal (now a full path-character check);
  - the gateway retry.

  `error_detail`, `error_code`, `base_url_problem`, and the tailnet range didn't move: the host is
  fixed, and the map row drops the tailnet range. The `httpx` client is replaced by urllib,
  because the handoff allows the standard library only.
- **The retry report** (`docs/superpowers/reports/github-5xx-retry-report.md` at `6d63d245`).
  Version 1 added `get_through_gateway_errors`: a GET answered 502, 503, or 504 is repeated, 3
  attempts in all, with a 2-second wait and an injected `sleep`, and the last reply comes back.
  Nothing else is retried: not 500, 429, or 403, and not a transport failure. Separately,
  `request_through_transport_failures` repeats any method on no answer, opted into by a program.

  I kept the first exactly. Of the second, I kept only the GET case, merged into the same loop
  and limited to `OSError`. A write never retries here, as the handoff asks.
- From `services/verifier/github_checks.py`: unanimity among same-named checks, the refusal to
  take the caller's word, and the page check against `total_count`. Its use of the Actions jobs
  API isn't kept (see Concerns).
- From `unit_verifier/required_checks.py`: the endpoint and the `contexts` read. Its 404 as
  `NoRequiredChecks` is replaced by couldn't check, and it no longer assumes `main`.
- From `deploy_watcher/github.py`: the `merged` and `state` readings and the GET-only rule. Its
  404 as `None` is replaced by couldn't check.
- The `landing_ledger`, `pin_watcher`, and `revision_watcher` copies add nothing the preceding
  sources don't cover. Their `branch_tip`, `default_branch`, and listing reads are left for the
  stages that need them.

## Findings and detail rules

- **ORCH-033 stays open.** Its defect is a Coolify destination's `uuid` going unchecked in
  rotation's destination code, which this piece leaves out. This piece fixes the lead the map
  row names for ORC-320: the permit is asked about the path after dot segments are resolved,
  and an escaped dot segment is refused. When rotation's destination code moves onto this
  guard, the finding's own fix still has to check the `uuid`'s shape.
- **ARCH-008 stays open.** A private repository on GitHub's Free plan has no branch protection,
  so `required_checks` can only answer couldn't check there (a 403 or 404). Where Verify gets its
  required checks for such a repository is the open decision, and this read reports the case
  truthfully.
- **Detail rule 108** (`architecture-decisions.md` line 134, landing machinery):
  - The App's reach, bounded at each token mint, belongs to the landlord's token issue (ORC-309,
    README answer 3).
  - Merging, `update-branch` with an expected head, and Dependabot's verified update block are
    writes or Intake's parser, which later pieces hold.
  - What this piece keeps, as a stated contract and tested: a read never writes, and acts only on
    its one repository.
- **Detail rule 272** (`architecture-decisions.md` line 370): lanes reach GitHub through a
  write-only push App and a read-only App. The read-only half is the contract here, and tested:
  the reader sends GET only. The Apps, their installations, and the push App belong to the
  landlord (question 3) and to the write piece.

## Rule tests: what each holds, and what's left

Rule tests are in `tests/modules/github/`. I committed them in `536ea0c`, before the code in the
next commit.

| Rule | What this piece's tests hold | What's left, and where |
|---|---|---|
| 21 | Reading twice gives the same answer and sends only GETs. A gateway error is tried again and gives the answer. The retry is bounded at 3 | Every stage's time limit and alert is the orchestrator's (its own rule 21 tests) |
| 23 | The token goes only into Authorization: never the URL, another header, the `repr`, or a reason, even when GitHub or the sender echoes it. Through the real urllib opener, a redirect is refused and nothing is sent again | That the record and logs never hold it is the record's piece. The token's issue is the landlord's |
| 25 | The reader has the five reads and no other method. Every request is a GET under the one repository. Another repository's path, with or without dot segments or escapes, is refused and sends nothing. Another method or host is refused. A branch, commit, or repository of a shape that could escape sends nothing | Which repositories a stage may name, and a delete saying what it deletes, are the stages' and the write piece's |
| 30 | Every failed status is couldn't check for every read, and an unprotected branch is never "no required checks". Absence needs a commit that exists. A bad commit, status, conclusion, number, `total_count`, pull request, comparison, or required checks is couldn't check. So is a list past its page limit, short of its total, or shifting between pages | What a model returns, and a client's request, are Intake's and Make's |

No rule test is on `recorded_failures.toml`; none needed a later area.

The guard's own tests (`tests/identity_and_secrets/test_outbound.py` and
`test_https_sender.py`) are ordinary tests. `tests/identity_and_secrets/test_rule_23.py` and
`test_rule_25.py` are files sds PR 8 added, which the handoff says not to change. So the guard's
rule-shaped tests run through the reader in `tests/modules/github/`, and direct guard tests use
ordinary names.

## Tests and checks run

- `make check` (local, before the review fixes): `all checks: passed`. That's lint, format, and
  types (130 Python files), tests (2,010 collected, 2,010 passed), recorded failures (0 failed),
  areas (131 files of code), and words (139 files).
- `make check` after the review fixes: see the following "Final run" line.
- **Collected tests:** 1,743 before (`origin/main`, `pytest --collect-only`), and 2,010 after
  my first commit. The review fixes add more; the final count is in the "Final run" line.
- **Mutations.** I applied each mutation in turn to the committed tree, ran the named test files,
  and restored the file. All seven were killed, and the diff was empty afterward. I ran them again
  after the review fixes with the same result.

| Mutation | Killed by |
|---|---|
| A 404 gives not there | `test_rule_30_a_failed_reply_is_couldnt_check_for_every_read[404]`, `…an_unprotected_branch…`, `…empty_list_of_check_runs…` |
| An unprotected branch gives no required checks | `test_rule_30_a_failed_reply_is_couldnt_check_for_every_read[401…504]` (10 tests) |
| The token goes into the URL | `test_rule_23_the_token_goes_only_in_the_authorization_header` |
| A read of another repository is sent (the permit allows any `/repos/`) | `test_rule_25_a_request_outside_the_repository_is_refused_and_sends_nothing` (5 cases) |
| A list past the page limit is given as whole | `test_rule_30_a_list_past_the_page_limit_is_couldnt_check_never_part_given_as_whole` |
| The opener follows redirects | `test_rule_23_a_redirect_is_refused_and_nothing_is_sent_again[301…308]` |
| The permit sees the path before dot segments are resolved | `test_rule_25_…[…/../other-app…]` (2 cases), `test_the_permit_sees_the_path_after_dot_segments_are_resolved` |

- **`code-standards risk`:** `high-risk`, from the secrets rule (identity and secrets files).
- **`vendor-review`** (`/tmp/vendor-review-fif1v3z4`): Claude and Codex ran; agy is off by
  configuration. The review is complete for the seats that ran. Claude found nothing material.
  Codex kept 2 findings, and both reproduced (`repro/test_repro.py`, run against the tree):
  - **High: a caller's `Host` header was sent.** The permit judged the URL's host, but a `Host`
    header could route the credential to another virtual host. Fixed: the guard refuses a `Host`
    header in any case. Tested in `test_a_host_header_is_refused_since_the_permit_judged_the_urls_host`.
  - **Medium: `one_of` raised `TypeError`.** A list or object where GitHub's status or state
    goes raised `TypeError`, not couldn't check. Fixed: the value has to be text first. Tested
    with list and object cases in `test_rule_30.py`.

  Nothing was dropped.
- **`/code-review`** (medium): no correctness bugs, and five nits.
  - Applied: only an `OSError` is tried again, so a sender's other error (such as a body too
    large) gets one attempt. A `total_count` that changes between pages is couldn't check at
    once.
  - Not applied: `Refused` escaping a read (deliberate, see Concerns), urllib's per-operation
    timeout (see Concerns), and required checks of one name from two apps collapsing to one name
    (see Concerns).

## Files changed

- `src/sds/identity_and_secrets/__init__.py` (one added sentence)
- `src/sds/identity_and_secrets/outbound.py`
- `src/sds/identity_and_secrets/https_sender.py`
- `src/sds/modules/__init__.py` (the statement)
- `src/sds/modules/github/__init__.py`, `answers.py`, `repository.py`, `replies.py`, `reader.py`
- `tests/identity_and_secrets/test_outbound.py`, `test_https_sender.py`
- `tests/modules/github/conftest.py`, `test_reads.py`, `test_rule_21.py`, `test_rule_23.py`,
  `test_rule_25.py`, `test_rule_30.py`
- `docs/superpowers/reports/p2-s4-github-read-report.md` (this report)

## Self-review

- I added no dependency, setting, or logging. Outside its own area, the new code imports only
  from `sds.identity_and_secrets`; `sds.checks.result` doesn't fit, as the next point says. I
  changed none of PR 8's files except the statement.
- **`sds.checks.result` doesn't fit.** Its `Answer` is passed, failed, or couldn't check, and a
  read isn't a pass or a fail: a pull request's state, or not there, isn't "failed". The secret
  store's `Read` is "the value" of a secret, its own contract. So `answers.py` holds
  `GitHubAnswer[T]`, with `StoreAnswer`'s invariants: only the answer holds a value, couldn't
  check needs a reason, and neither can be read as true or false. If more modules want the same
  three read answers, one shared type belongs in a foundation, and that's HQ's call.
- Tests never touch the network. The GitHub fake stands under the real guard. The redirect and
  proxy tests put a handler inside urllib's real opener, so urllib's own redirect handling runs.
  The made-up token has neither a BWS nor a GitHub token's shape.
- The words and areas checks pass. I avoided `workflow_dispatch` by not reading a run's `event`.

## Concerns

- **Check runs need the token to read checks.** Version 1 measured a 403 from `check-runs` for
  its App token, which had no `checks` permission, and so read Actions jobs instead (ORC-278's
  "Moved"). The handoff asks for check runs, which also see checks from apps other than Actions.
  So this reader reads check runs, and a token without checks access gives couldn't check (403),
  never a wrong answer. The landlord's token issue (README question 3) has to grant checks read,
  and Actions read for `workflow_runs`.
- **Not there is a statement at one moment.** A commit with no check run of that name, or no
  workflow run yet (CI not started), is not there until one appears. A caller that waits for CI
  has to read again within its stage's time limit (rule 21), not take not there as final.
- **GitHub caps check runs at a ref's 1,000 most recent check suites.** The reply doesn't say
  when it's capped, so a ref past that can't be detected here.
- **The timeout is urllib's, per socket operation.** A server that sends slowly can keep a read
  past the timeout. With 3 attempts, one GET can take about three timeouts plus 4 seconds. Each
  caller's time limit has to allow for that.
- **`Refused` and `ValueError` raise; they aren't couldn't check.** A caller's value of the
  wrong shape, or a request the permit refuses, is the caller's error, as in PR 8's `read`. It
  never reaches GitHub. After input checks, the permit can't refuse a read's own path.
- **Required checks are given by name.** Two apps requiring the same name collapse to one name.
  If Verify needs to know which app publishes a check, the answer has to carry `app_id`.
- **Rule test paths.** The handoff puts the tests in `tests/modules/github/`, but CLAUDE.md and
  `recorded_failures.py`'s pattern expect `tests/<area>/test_rule_<n>.py` one level down. The
  tests run and pass. A recorded failure couldn't name one of them, but none is recorded.
- **No standard covers outbound HTTP.** The Code Brain `api` roads have no rules for an outbound
  client, so the guard's shape (no redirect, no environment proxy, header checks, body limit)
  follows the handoff and version 1, not a standard.

## Rules followed

- **4 (one front door):** doesn't apply. No work enters here; the reads serve stages after
  Intake.
- **5 (the flow runs one way):** doesn't apply. The reads change no stage and return nothing to
  Decide.
- **6 (every stage is accounted for):** doesn't apply. The reads write nothing to the record; a
  calling stage records its use.
- **9 (a change that breaks the app never rolled out):** doesn't apply here. The reads give Watch
  and report and Verify true facts (what a merge caused, how a check concluded), and never a
  default.
- **10 (two acceptances):** doesn't apply. `check_run` and `required_checks` give Verify what
  GitHub says, and couldn't check where it can't tell.
- **11 (the record names who acted):** doesn't apply. The reader acts as a module, and its
  caller records that.
- **12 (an instance holds only its own client's secrets):** the reader takes one token for one
  repository, and the landlord issues it only for the client's own repositories.
- **16 (SDS checks a step done by hand):** doesn't apply directly. The reads never take a
  caller's word for a conclusion; they ask GitHub.
- **21 (a retry is always safe):** the reads change nothing. The guard tries only a GET again,
  bounded at 3. Tested.
- **23 (a secret goes from the store to the thing that uses it):** the token is revealed only into
  the Authorization header. It's kept out of URLs, errors, `repr`, reasons, and redirects, and
  isn't logged. Tested.
- **24 (an exposed secret is dealt with at once):** doesn't apply. Nothing here exposes or
  rotates a secret.
- **25 (a module acts only on what its piece of work names):** one repository, GET only, a fixed
  host, the permit after dot segments, and no write method. Nothing deletes. Tested.
- **27 (Release puts live the exact candidate):** doesn't apply.
- **28 (SDS only adds to the record):** doesn't apply. Nothing writes the record.
- **30 (everything from outside is checked before it's used):** every field the reads use is
  checked, unknown values give couldn't check, and pages are read to their end or couldn't
  check. Tested.
- **34 (Make can't change what Verify checks):** doesn't apply. The reader runs no command.
- **35 (the Warden's stop outranks everything):** doesn't apply. The reads start no work; the
  orchestrator's stop governs the callers.
- **36 (a rolled-back change is held):** doesn't apply.

Build qualities:

- **1:** one reader replaces four near-copies, and each GitHub value set has one home in
  `replies.py`.
- **2:** every read has three answers, and couldn't check is never "fine".
- **3:** each file does one job.
- **4:** the guard's permit and `GitHubAnswer`'s invariants are checked contracts.
- **5:** tests prove behavior, with seven mutations killed.
- **6:** nothing is dead.
- **7:** the statements and docstrings say what the code does.
- **8:** the area and words checks pass.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** every `except` turns the error into a
  stated result, with an inline note: a sender's error becomes `NoAnswer` with its type; an HTTP
  error status becomes a reply; bad JSON becomes couldn't check; and `CouldntCheck` and
  `NoAnswer` become couldn't check with their reason. None passes silently.
- **Code Brain 5 (never log secrets):** nothing logs. Errors name types only, and reasons are
  scrubbed.
- **Code Brain 3 (structured JSON logs):** I added no logging, as the handoff asks.
- **Code Brain 6 and 68:** no `print()`. Each predicate answers one question, and the unmatched
  case is refused explicitly (`is not True` for the permit, and an `else` for every unknown
  value).
- **Infra Brain 591, 592, and 593:** no BWS token anywhere. The test token is
  `made-up-github-token-for-tests`, with neither a BWS nor a GitHub token's prefix.
- **Security standards:** secrets are never printed, logged, committed, or put on a command line.
  The token reaches only the Authorization header.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff and Pyright pass in
  `make check`. Tests run under `make check` with no skips or marks, and CI runs the same command.
- I added no suppression comment (`# noqa` or `# type: ignore`).
