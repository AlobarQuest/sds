Outcome: done

# The landlord caller asks the landlord to deploy an app at a commit: report

Worker W-497, branch `hq/p2-s4-landlord-deploy`, from `origin/main` at `0b435fe` (no later merges
on `main` when I merged it before the final push).

## What I built

- `LandlordCaller.deploy(resource, commit) -> DeployAnswer`, the landlord's second ask (D-134 A,
  D-140 A). Nothing calls it yet.
- `src/sds/identity_and_secrets/landlord_deploy.py` states the deploy contract once, in its
  docstring and constants: `DEPLOY_PATH` (`/v1/deploy`), `COMMIT_KEY`, `STARTED_STATUS` (`202`),
  the `Deploy` enum (`STARTED`, `REFUSED`, `COULDNT_CHECK`), `DeployAnswer`, `deploy_permit_for`,
  `deploy_body`, `deploy_answer_from`, `couldnt_deploy`, and `is_a_commit`.
- `src/sds/identity_and_secrets/landlord_replies.py` holds what both asks share: `RESOURCE`,
  `RESOURCE_NAME`, `REFUSED_STATUS`, `REFUSED_KEY`, `HEADERS`, `Refusal`, `CredentialAnswer`,
  `PlacedCredential`, and the helpers `is_a_name`, `read_credential` (a value or a reason text),
  `is_the_refusal`, and `object_from` (a JSON object once each key, refusing constants).
- `landlord.py` keeps the token ask's contract and the caller. The caller's one private
  `_send` step holds the guard call and its two "not swallowed" handlers for both asks; it returns
  the reply or a reason text. The token ask's reasons are the same text as before.
- The area statement in `__init__.py` gains the handoff's sentence. `__init__.py` has no exports
  today, so I added none.

The work is two commits plus the report: the move alone (`471ca03`; the existing landlord tests
passed untouched on it, which shows the token ask didn't change), then the deploy ask with its
tests.

### Small choices I made

1. **Shared contract names moved to `landlord_replies.py`.** Choice 1 names three helpers.
   `landlord.py` must import `landlord_deploy.py` for `deploy`, so `landlord_deploy.py` can't
   import `RESOURCE_NAME` or `Refusal` from `landlord.py` without a cycle. The names both asks
   share (`RESOURCE`, `RESOURCE_NAME`, `REFUSED_STATUS`, `REFUSED_KEY`, `HEADERS`, `Refusal`) and
   the credential's types (`CredentialAnswer`, `PlacedCredential`, which `read_credential` needs)
   moved there too. Each has one home.
2. **`landlord.py` gives the moved names through `__all__`.** The existing tests import them from
   `landlord`, and their import lines weren't mine to change. `__all__` has precedent in
   `change_manager/caller.py`. New tests import each name from its home.
3. **The 403 check is shared** as `is_the_refusal`, since the contract gives one refusal for every
   ask.
4. **A bad commit raises before the name is judged**, as `github_token` judges `expected` before
   the name. A test pins it (`test_a_bad_commit_raises_even_with_a_bad_name`).
5. **`DeployAnswer` checks its own shape:** started holds a name of `RESOURCE_NAME`'s shape and a
   commit of `COMMIT`'s; refused holds only a refusal; couldn't check holds only a reason.
6. **The deploy tests sit in `tests/identity_and_secrets/landlord/deploy/`**, a sub-directory, so
   each rule test is `test_rule_<n>.py` without clashing with the token ask's. Nested rule-test
   directories have precedent (`tests/instance/web/wardens_paths/`), the recorded-failures pattern
   allows them, and the area check passed. The landlord `conftest.py` serves both.
7. **The stand-in's list serves both asks.** It answers a deploy for any name on the client's list
   with `202`, echoing the asked name and commit from the imported keys.

## Tests and checks

Tests were written before the code they guard; the deploy tests failed first with
`ModuleNotFoundError: No module named 'sds.identity_and_secrets.landlord_deploy'`.

New test files, 123 tests:

| File | Tests | What it proves |
|---|---|---|
| `deploy/test_deploy.py` | 63 | started; one POST with the two keys and the credential in its header; refused `not_on_the_list`; `not_a_name` with nothing read or sent; a malformed commit raises with nothing read or sent (uppercase, 39 and 41 characters, a newline, a space, a non-hex, empty, a branch name, a number, none, bytes); couldn't check for a credential not there, unreadable, not an answer, or raising (type only); no answer; the guard refusing; each unnamed status; answers can't be read as true or false; each answer holds only what its kind gives |
| `deploy/test_rule_21.py` | 4 | two asks send two POSTs, each started; the credential read once each ask; an ask after no answer is sent again; no secret held after a deploy |
| `deploy/test_rule_23.py` | 12 | the credential only in Authorization; not in a started answer or the caller's `repr`; seven replies that echo it, including as the name or the commit in a `202`; a source whose reason holds it; a source and a sender that raise with it |
| `deploy/test_rule_25.py` | 11 | each deploy is one POST to the deploy path on its host; each ask gives the guard its own permit, and neither permit allows the other's path; the deploy permit refuses nine other requests |
| `deploy/test_rule_26.py` | 1 | a deploy answer offers nothing that gives the credential |
| `deploy/test_rule_30.py` | 32 | one test for each reply check: not a JSON object, an extra key, a missing key, a key given twice, a start for another name, a start for another commit, a `403` that isn't the one refusal |

Choice 6's edits: `test_rule_26.py`'s two lists are `["deploy", "github_token"]`;
`test_rule_21.py`'s set gains `_deploy_permit`. `test_rule_25.py`'s row that the token permit
refuses `("POST", HOST, "/v1/deploy")` is unchanged and passes.

`make check`, locally with `SDS_TEST_DATABASE` naming my own database `sds_test_hq_w_497`, on the
commit that adds this report:

```
lint: passed (745 Python files)
format: passed (745 Python files)
types: passed (745 Python files)
tests: passed (9775 tests collected, 9775 passed: ...)
recorded failures: 0 failed
areas: passed (746 files of code)
words: passed (754 files)
secrets: passed (905 files, and 1736 versions of files and 163 commits)
secret files: passed (3 patterns of secret files)
pins: passed (53 locked dependencies and direct requirements)
all checks: passed
```

CI on PR #133 (run 48558948144, job `make check`, passed in 10m51s), on the commit before this
paragraph was added; it changes only this report:

```
tests: passed (9775 tests collected, 9775 passed: ...)
recorded failures: 0 failed
areas: passed (746 files of code)
words: passed (754 files)
secrets: passed (906 files, and 1737 versions of files and 165 commits)
all checks: passed
```

## Reviews

- `code-standards risk --repo .`: `high-risk` (the secrets rule matched every changed file in
  `identity_and_secrets`).
- `/code-review` (medium) gave two nits, both no change:
  - It suggested importing `COMMIT` from `sds.modules.github.repository` and not
    `sds.checks.word_list`. Choice 3 names `word_list`, and the foundation imports nothing from
    `modules`.
  - It asked to confirm that a bad commit raises before the name is judged. That's choice 2's
    `ValueError`, and a test pins it.
- `vendor-review`, review directory `/tmp/vr-w497-ojtG`: approved. Both seats that ran approved
  with no findings (claude: approve, 0 findings; codex: approve, 0 findings); 0 dropped. agy: off
  by configuration. The review covered the code diff from `0b435fe`, before this report was
  added.

## Files changed

- `src/sds/identity_and_secrets/landlord.py` (changed)
- `src/sds/identity_and_secrets/landlord_deploy.py` (new)
- `src/sds/identity_and_secrets/landlord_replies.py` (new)
- `src/sds/identity_and_secrets/__init__.py` (one sentence)
- `tests/identity_and_secrets/landlord/conftest.py` (the deploy path, the `deploy` fixture, the
  made-up commit `MERGED`)
- `tests/identity_and_secrets/landlord/test_rule_21.py`, `test_rule_26.py` (choice 6 only)
- `tests/identity_and_secrets/landlord/deploy/` (six new files)
- `docs/superpowers/reports/p2-s4-landlord-deploy-report.md` (this report)

## Self-review

- The credential reaches only `Outbound.send`'s `credential` argument. Every deploy reason passes
  through `scrub` with it, and every reason the code writes is fixed text, a status number, or the
  guard's reason, which names only an error's type.
- A `202` is used only when its object equals `deploy_body(resource, commit)`, so the name and the
  commit in the answer are the ones asked, never the landlord's.
- The deploy permit and the token permit are separate closures; rule 25's tests check each refuses
  the other's path.
- Nothing dead: `deploy_body` is used by both the ask and the reply check.

## Concerns

- **Three copies of the commit shape (follow-up, as choice 3 asks).** `COMMIT` in
  `src/sds/checks/word_list.py`, the copy in `src/sds/modules/github/repository.py`, and the one
  this piece imports (the first). The foundation can't import from `modules`, so merging them
  needs a home both can import.
- **Stale wording in existing tests.** `tests/identity_and_secrets/landlord/test_rule_25.py`'s
  docstring says the caller "sends to nothing but the one path", and `test_rule_26.py`'s says
  another part "may ... ask it for a GitHub token" and names a test `..._offers_only_the_ask`.
  Both now hold for each ask, not for the caller. Choice 6 allowed only assertion edits, so I left
  the wording; a later piece can reword it.
- **The stand-in's list is named `repositories`** and now serves both asks' names. It's test-only.
- **`landlord.py` re-exports through `__all__`.** It keeps existing imports working. A later piece
  could point the token tests at `landlord_replies` and drop the shared names from `__all__`.
- **The test database.** `make check` needs `SDS_TEST_DATABASE`; I created `sds_test_hq_w_497` on
  the local PostgreSQL and used no other.

## Rules followed

- **5 (the flow runs one way):** doesn't apply; no stage is touched.
- **6 (every stage is accounted for):** doesn't apply; no stage or record is touched.
- **9 (a change that breaks the app never rolled out):** doesn't apply; Release's use of the ask
  is a later piece.
- **10 (two acceptances):** doesn't apply; no acceptance is touched.
- **11 (the record names who acted):** doesn't apply; nothing is written to the record.
- **12, 14, 15, 18, 19:** wait for step 6 (an instance exists), as the handoff says; no test.
  The code keeps to 18: the instance holds only its landlord credential, and the full hosting
  credential stays with the landlord.
- **21 (a retry is always safe):** `deploy/test_rule_21.py`. Two asks send two POSTs, each started;
  the credential is read once each ask; an ask after no answer is sent again; no secret is held
  between asks.
- **23 (a secret goes only to the thing that uses it):** `deploy/test_rule_23.py`. The credential
  goes only in Authorization and never in an answer, a reason, or a `repr`, including when echoed
  back in each place a reason could quote, or when a source or sender raises with it.
- **25 (a module acts only on what its work names):** `deploy/test_rule_25.py`. One POST to
  `/v1/deploy` on the caller's host, for the one name and commit; the deploy permit allows only
  that, and the token ask still sends only to its path (`test_rule_25.py` unchanged). The ask
  deletes nothing.
- **26 (each part has only the access its job needs):** `deploy/test_rule_26.py` and choice 6's
  edits to `test_rule_26.py`: the caller offers exactly `deploy` and `github_token`, and a deploy
  answer offers nothing that gives the credential. Each ask passes its own permit.
- **27 (Release puts live the exact candidate):** the caller's side holds: a start for another
  commit is couldn't check (`deploy/test_rule_30.py::test_rule_30_a_start_for_another_commit_couldnt_check`).
  Release's side (fingerprint matching) doesn't apply here.
- **28 (SDS only adds to the record):** doesn't apply; nothing is written to the record.
- **30 (everything from outside is checked):** `deploy/test_rule_30.py`, one test for each reply
  check, and `deploy/test_deploy.py` for unnamed statuses.
- **33 (everything is pinned):** doesn't apply; no dependency is added.
- **35 (the Warden's stop):** doesn't apply; the ask isn't joined to any lane yet.
- **36 (a rolled-back change is held):** doesn't apply; no rollback is touched.

## Build qualities

1. **One home for each fact:** the deploy contract is in `landlord_deploy.py`; the shared names and
   helpers are in `landlord_replies.py`; `COMMIT` and `RESOURCE_NAME` are imported, not copied.
   The conftest imports every path, key, and status.
2. **Couldn't check is never fine:** every reply that isn't the contract's `202` or `403` is
   couldn't check, and `DeployAnswer.__bool__` raises.
3. **One part, one job:** the contract, the shared reading, and the caller are three files, each
   readable in one sitting.
4. **A stated contract, and something checks it:** the docstring states it; the reply check and
   `deploy/test_rule_30.py` check it.
5. **Tests prove behavior, and they run:** 123 new tests, all collected and passing in
   `make check`.
6. **Nothing dead stays:** the token ask's `_ask`, `_read_credential`, and `_object_from` moved
   or were folded into shared code; nothing unused remains.
7. **A document says what the code does:** `landlord.py`'s docstring points at the two other
   files; the area statement names the new ask.
8. **A standard checked by a machine:** no new standard; the existing checks ran.

## Standards followed

- **Code Brain 5 (never log or echo secrets):** no log line; every reason is scrubbed of the
  credential, and rule 23's tests prove it.
- **Code Brain 4 (never silently swallow an exception):** `read_credential` and `_send` each turn
  a caught error into a named answer, with a comment saying why it isn't swallowed.
  `object_from`'s comment is kept.
- **Code Brain 3 (structured JSON logs):** no log line added.
- **Code Brain 8 (no internals in an answer):** reasons name an error's type, never its text. The
  guard's `Refused` and `NoAnswer` reasons are the guard's own fixed text and type names.
- **Lesson 6 (credential only in a header):** the credential goes only in Authorization, never the
  URL or body (`deploy/test_rule_23.py`).
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format, pyright, and
  pytest all pass through `make check`; tests are behavior tests through the real outbound guard.
