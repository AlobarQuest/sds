Outcome: done

# Report: the secrets check (secret shapes in files and history)

Worker: W-372. Handoff: `p2-s4-security-checks`. PR: [AlobarQuest/sds pull request 16](https://github.com/AlobarQuest/sds/pull/16), ready for review, not merged.

- **The check passes on the sds tree and its history**, so nothing real was found: `secrets: passed (197 files, and 263 versions of files and 19 commits)`.
- **CI:** [run 46600235751](https://github.com/AlobarQuest/sds/actions/runs/46600235751) on `7f57546` passed: `all checks: passed`, with `fetch-depth: 0`. The later commit adds only this report and the answered question.
- **Collected tests:** 2,418 on main at `eaa2fd4`; 2,454 on this branch. The 36 new tests are 34 in `tests/checks/test_secrets_check.py` and 2 proofs in `tests/checks/test_make_check.py`.
- **HQ's answers** (2026-12-01 ~07:30 UTC) allowed `fetch-depth: 0` in the workflow and the listed `test_make_check.py` changes. The question is in `p2-s4-security-checks-question-answered.md`.

## What I built

| File | What it does |
|---|---|
| `src/sds/checks/secret_shapes.py` | The one list of secret shapes, `SECRET_SHAPES`, with `kinds_in(text)` and `redacted(text)` |
| `src/sds/checks/secrets_check.py` | `check_secrets(root) -> Found`, the `secrets` check |
| `src/sds/checks/own_checks.py` | Joins `("secrets", check_secrets)` to `CHECKS`, so `make check` runs it |
| `.github/workflows/check.yml` | `fetch-depth: 0` on the checkout step, and nothing else |
| `tests/checks/test_secrets_check.py` | 34 tests |
| `tests/checks/test_make_check.py` | Copies are git repositories; `NAMES` gains `secrets`; 2 proofs |
| `README.md` | The checks list, and what the secrets check reads and answers |

### The shapes and their source

Copied from security-standards `src/security_scan/token_shapes.py` (`SECRET_SHAPES`) at `origin/main`
`568376e77cb411428c1e99b4f24f774346c63013`. Each kind's name and pattern are unchanged:

| Kind | What the pattern matches |
|---|---|
| private key | A PEM private key's first line |
| AWS access key | `AKIA` and 16 capitals or digits |
| GitHub token (twice) | The classic prefixes, and the fine-grained `github_pat_` prefix |
| Slack token | The `xox` prefixes |
| OpenAI or Anthropic API key | `sk-` and 20 or more characters, with the lookbehind that refuses a lowercase letter, digit, or `-` before it |
| BWS access token | `0.`, a 36-character id, `.`, and 20 or more characters |

The source keeps the BWS pattern in its own constant (`BWS_TOKEN_REGEX`), because a bash hook mirrors it
by hand. Here it sits inline in the list, with the same pattern; nothing else here uses it.

### What the check reads

- **Files:** every file git tracks or would track (`git ls-files --cached --others --exclude-standard`),
  read from the tree. Text that isn't UTF-8 is still searched, because the shapes are ASCII. A link is
  searched as the path it holds. A tracked file deleted from the tree has nothing to read; its text is in
  the index and the history. A directory in the listing is another repository (a submodule, or one git
  won't commit) and is left to its own check.
- **The index:** the staged version of each file whose tree version differs (`git diff-files`), because
  a commit takes the staged version.
- **The history:** every object reachable from `HEAD` (`git rev-list --objects HEAD`), read in one
  `git cat-file --batch`: each version of each file, and each commit's message. A finding in a file's
  version names the commit that added it (`git log --find-object`); when git can't name one, the finding
  stands and says why.
- **Messages:** a finding names the file, the commit, and the kind. Every message, findings and
  couldn't-check reasons alike, passes through `redacted()`, which replaces any secret's shape with
  `<kind>`, so a path or git's own error text can't carry one.
- **Couldn't check:** the folder isn't the top of a git repository (a folder inside another repository
  doesn't count as one), git can't start, exits non-zero, or runs past 120 seconds, git warns that it
  couldn't list a directory, a file can't be read, the index or history can't be read, the history is
  shallow, or an object is missing. The files' findings still count when the history can't be read.
- **Git:** run without a shell, with fixed arguments (object ids go on stdin, or are checked as hex
  before `--find-object`), and with every `GIT_` variable dropped from its environment, so a caller's
  `GIT_DIR` can't point it at another repository.

### Left out, because each assumes one owner or one secret store

Each waits on the restated security standards (the model's "Not settled" list):

- the rule that the BWS bootstrap token isn't written inline;
- secret-file coverage in `.gitignore`;
- the manifest rules (`.bws-secrets.toml` and its drift);
- referencing secrets by UUID;
- the allowlist;
- the rules loader (`rules.py` and its cache).

### How a secret shape in the history is cleared

This piece has no allowlist, so a finding in the history can't be excused. The only way to clear it is
to rewrite the history so that no commit reachable from `HEAD` holds it. A real secret is rotated first:
rewriting removes the copy, not the leak. On `main`, a rewrite is a force-push, which only the Warden can
do (workers can't force-push). A false positive, such as a test value written as a literal, blocks in
the same way. That's why every token-shaped test value here is joined from pieces when the tests run.

A follow-up that I recommend: a list of acknowledged history findings, each naming the commit, the path,
the kind, and the rotation or the reason it isn't a secret, held to the record's rules. It belongs with
the restated security standards, because whose acknowledgement counts depends on the client.

## Tests and checks run

- **`make check` on `7f57546`** (the final commit before this report; `origin/main` was still `eaa2fd4`,
  so the merge was a no-op), with `SDS_TEST_DATABASE` naming my local test database
  `sds_test_hq_w_372`: every check passed.

  ```
  lint: passed (169 Python files)
  format: passed (169 Python files)
  types: passed (169 Python files)
  tests: passed (2454 tests collected, 2453 passed: ...)
  recorded failures: 1 failed
    tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
  areas: passed (170 files of code)
  words: passed (178 files)
  secrets: passed (197 files, and 263 versions of files and 19 commits)
  all checks: passed
  ```

- **CI, first run** (46596789228, before `fetch-depth: 0`): every check passed but `secrets`, which gave
  `couldn't check ... the history is shallow`. That's the answer the check should give on a shallow clone.
- **CI, final run:** run 46600235751 on `7f57546`: `all checks: passed`. Its checkout shows `fetch-depth: 0`, and `secrets: passed (196 files, and 263 versions of files and 20 commits)`; the 20th commit is the merge commit that checkout makes for a pull request.
- **Tests check time in CI:** main at `eaa2fd4` (run 46594848732): 5 min 50 s, 2,418 collected. This
  branch: 6 min 15 s (from the types line at 07:40:42 to the tests line at 07:46:57 UTC), 2,454 collected, 2,453 passed and the 1 recorded failure. The limit is 10 minutes.
- **Code-standards risk:** `high-risk` (CI: the workflow; secrets: the new files). So I ran the vendor
  review and `/code-review`, as the following section shows.

### Mutations that show each part is checked

Each mutation was applied alone, the tests were run, and the code was restored.

| Mutation | Result |
|---|---|
| Lookbehind removed from the `sk-` shape | 1 failed (the slug test) |
| Matched text put in the finding | 19 failed |
| `GIT_` variables passed to git | 1 failed |
| Top-level folder not compared with the root | 1 failed |
| Untracked files not listed | 5 failed |
| git's warnings ignored | 1 failed |
| A deleted tracked file is couldn't check | 1 failed |
| A shallow history passed | 1 failed |
| Commit messages not searched | 1 failed |
| Files' history versions not searched | 7 failed |
| A history that can't be read is dropped | 1 failed |
| Text that isn't UTF-8 refused | 1 failed |
| The index not searched | 2 failed |
| The index searched for unchanged files too (the same secret named twice) | 1 failed |
| Messages not redacted | 1 failed |
| A directory in the listing read as a file | 1 failed |
| `("secrets", check_secrets)` taken out of `CHECKS` | the `make check` proof failed |

One mutation survived: printing an `OSError`'s whole text instead of its reason. Redaction already
covers the path in that text, so the shorter message is only tidier.

## Reviews

- **Vendor review** (Claude and Codex; agy off by configuration; no seat failed; nothing dropped):
  two findings, both reproduced by tests in the review's scratch directory, and both fixed in `f6e5ac7`.
  - High (Codex): a file staged with a secret and then cleaned or deleted in the tree passed, though a
    commit takes the staged version. Fixed by reading the index.
  - Medium (Claude): a path that holds a secret's shape was printed in a finding. Fixed by `redacted()`.
- **`/code-review`** (medium): six findings.
  - Fixed in `7f57546`: a submodule (a directory in the listing) gave couldn't check forever.
  - Not fixed, and listed under concerns: the whole history in one batch and one 120-second limit; one
    path named for a blob that sits at several paths; a path holding a newline; files marked
    assume-unchanged or skip-worktree, whose staged version isn't read.
  - Not a defect: it read `git couldn't list every file` as git's wording, which differs across
    versions. It's the check's own prefix; git's warning follows it.

## Files changed

`.github/workflows/check.yml`, `README.md`, `src/sds/checks/own_checks.py`,
`src/sds/checks/secret_shapes.py` (new), `src/sds/checks/secrets_check.py` (new),
`tests/checks/test_make_check.py`, `tests/checks/test_secrets_check.py` (new), and this report with the
answered question.

## Self-review

- The check never says "passed": it returns a `Found`, and `run_check` works out the answer.
- No literal in the branch matches a shape, so the check passes on its own tests and on the commits of
  this branch. I didn't print or commit a token-shaped value in a mutation, a test, or this report.
- `secrets_check.py` is about 200 lines, with one job per function. It doesn't use `tree.py`'s walk,
  because this check's list of files comes from git, not from the folder.
- `test_make_check.py`'s copies now run `git init` and one commit, which adds a few seconds to each
  proof.

## Concerns

- **History size.** The history is read in one `cat-file --batch`, held in memory, under one 120-second
  limit. On a repository of several GB that gives couldn't check (honestly, but not usefully). The sds
  history takes about 0.1 seconds. Streaming the batch is the fix when a member's repository needs it.
- **One path per blob.** A version of a file found at several paths is named at the first one git lists.
  Its commit and kind are right; the other paths aren't named.
- **Paths with a newline** break the `rev-list --objects` parse. The stray line reaches `cat-file` as an
  object it can't read, so the answer is couldn't check, never a pass.
- **assume-unchanged and skip-worktree.** `git diff-files` doesn't report such files, so a staged
  version that differs from the tree isn't read. The tree's version and the history still are.
- **Untracked files git would track are read** as well as tracked ones. The handoff said "tracked
  files"; reading those git would add too finds a secret before it's committed, and `make check`'s
  proofs write new files that only this finds.
- **The model's word "revision"** is on the list of words not to use, so the code says "commit" and
  "version" where the handoff says "revision".
- **A local test database.** I made `sds_test_hq_w_372` on the local PostgreSQL server to run the record's
  tests, following the earlier workers' `sds_test_hq_w_<n>` names. It's left in place.

## Rules followed

| Rule | How this change meets it |
|---|---|
| 5 | The check only reads; nothing it does returns work to an earlier stage. |
| 6 | Every run gives one of three answers with what it examined, including when nothing could be. |
| 21 | Every git call has a 120-second limit, and running past it is couldn't check. The check only reads, so running it again does no harm. |
| 30 | What git returns is checked before use: the top folder is compared with the root, object ids are checked as hex, a missing object is couldn't check, and git's warnings are read. A caller's `GIT_` variables are dropped. |
| 9 | A change that adds a secret's shape now fails at Verify, so it doesn't roll out. |
| 10 | This is SDS's own check at Verify for a house rule (no secret in a tracked file or the history); `make check` runs it. |
| 16 | The check reads the files and history itself, and doesn't take anyone's word. |
| 27 | Doesn't apply: nothing here is released. |
| 34 | The check lives in the checks foundation and is joined to `CHECKS`; nothing at Make changes it. |
| 11 | Doesn't apply: the check writes nothing to the record. A commit it names is a git fact, not an actor. |
| 28 | Doesn't apply: nothing here touches the record. |
| 12 | Only general secret shapes are copied. Nothing assumes one owner or one secret store, and nothing reads a store. |
| 23 | No message holds a secret: findings name the kind, and `redacted()` replaces any shape in any message, paths and git's errors included. Tests assert the value never appears in the output. |
| 35 | Doesn't apply: the check doesn't act. |

## Standards followed

| Standard | How this change meets it |
|---|---|
| Code Brain 4 | Every caught error becomes couldn't check with its reason, or, for naming a commit, part of the finding's text. Nothing is swallowed. |
| Code Brain 5 | No finding or reason holds a matched value; `redacted()` covers paths and errors too. |
| Code Brain 3 | No logging added; nothing here runs in production. |
| Code Brain 6 | No `print()` added; the runner's existing output prints the answer. |
| Code Brain 68 | Each predicate asks one thing, and the unmatched case is refused: an object header that isn't three fields, a folder that isn't the top, an entry that isn't a file. |
| Infra Brain 591 and 592 | Copied and generalized: every shape in the list, in tracked files (and those git would track) and in the history reachable from `HEAD`. The branch holds no token-shaped literal; the check passes on it. |
| Infra Brain 593 | Holds for this branch: no bootstrap token inline. Not copied (one secret store). |
| Infra Brain 211 | The PR targets `main`. |
| Infra Brain 2 | No secret or `.env` file is tracked. |
| Infra Brain 1, 3 to 6, 212, and 1032 | Don't apply: nothing deploys, builds an image, migrates a database, or holds a credential. |
