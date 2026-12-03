Outcome: done

# Report: the secret files check (secret files are ignored)

Worker: W-395. Handoff: `p2-s4-secret-files-ignored`. PR: [AlobarQuest/sds pull request 39](https://github.com/AlobarQuest/sds/pull/39), open, not merged.

- **The check passes on the sds tree:** `secret files: passed (3 patterns of secret files)`.
- **Local `make check`:** `all checks: passed`, before and after merging `main` (`b1222f2`, which brought PR 37's tests): 3,723 collected before, 3,787 after. This branch adds 18 tests: 17 in `tests/checks/test_secret_files_check.py` and 1 proof in `tests/checks/test_make_check.py` (3,705 at `8ab4944`).
- **CI:** [run 47131928643](https://github.com/AlobarQuest/sds/actions/runs/47131928643) on `88370e6` passed: `all checks: passed`, 3,723 tests collected. The job took 14m36s (12m54s at `8ab4944`). **The tests check itself took 13m56s** (from the `types` line at 14:54:05 UTC to the `tests` line at 15:08:01 UTC), under the 15-minute line by 64 seconds. [Run 47135345724](https://github.com/AlobarQuest/sds/actions/runs/47135345724) on `a2d90d5`, which GitHub ran merged with `b1222f2`, the tree this branch now holds, passed with 3,787 collected; its tests check took 12m02s (15:11:12 to 15:23:14 UTC). See concern 6.
- **`vendor-review` didn't approve.** Codex rated one finding high, and I reproduced it: a `.gitignore` with a specific negation such as `!production.env` passes. A second limit, a rule for the probe folder `x`, also reproduces. Both come from the probe design the handoff specifies, so I left them open for HQ (concerns 1 to 3).
- **The commits after `88370e6` add only this report and the merge of `main`.**

## What I built

| File | What it does |
|---|---|
| `src/sds/checks/secret_files.py` | The one list, `SECRET_FILES = ("*.env", "*.password", "*.key")`. Its docstring names the source rule, file, and commit, and why `*-migration/` isn't there |
| `src/sds/checks/secret_files_check.py` | `check_secret_files_ignored(root) -> Found`, the `secret files` check |
| `src/sds/checks/git.py` | The git runner (`git`) and repository check (`confirm_the_repository`), moved from `secrets_check.py` |
| `src/sds/checks/secrets_check.py` | Imports the two helpers instead of defining them; no other change |
| `src/sds/checks/own_checks.py` | Joins `("secret files", check_secret_files_ignored)` to `CHECKS`, after `secrets` |
| `tests/checks/test_secret_files_check.py` | 17 tests (15 functions; one is parametrized over the three patterns) |
| `tests/checks/test_make_check.py` | `NAMES` gains `secret files`; one proof |
| `README.md` | The checks list, and a paragraph on what the check does, with the list's home |

### The patterns and their source

Copied from security-standards' rule `bws.secret-files-gitignored`, `check.globs` in `src/security_scan/rules_cache.json`, at `origin/main` `568376e`: `*.env`, `*.password`, `*.key`. Left out: `*-migration/` (HQ's choice), because it names a folder, not a kind of file that holds a secret, and the rule's text gives no reason for it.

### How the check works

1. It resolves the root and confirms it's the top of a git repository (the moved `confirm_the_repository`).
2. For each pattern it makes two probes: `pattern.replace("*", "x")` at the root, and the same name in `x/` (for example `x.env` and `x/x.env`).
3. It runs `git check-ignore --no-index --verbose --non-matching -z --stdin` once for all six probes, without a shell, through the moved runner (fixed arguments, the caller's `GIT_*` variables dropped, a 120-second limit). `--no-index` makes the answer depend on the patterns alone, not on what's tracked.
4. Each record is the source, line, pattern, and path. A probe counts as ignored only when the source is a relative path whose file name is `.gitignore` and the pattern doesn't start with `!`.
5. A pattern with any probe not ignored is a finding: `*.key isn't ignored: x.key, x/x.key`. It names the pattern and probe paths, never a file's contents.
6. Couldn't check, with "no pattern of secret files was examined: <reason>", when the folder isn't a repository's top, git fails, git runs past its limit, or git's output doesn't hold four fields for each probe.

**How `.git/info/exclude` and global excludes are kept out (handoff item 4):** I didn't use `-c core.excludesFile=`. It doesn't turn off `.git/info/exclude`, and putting `-c` first would make the shared runner's messages say "git -c exited". Instead the check reads git's `--verbose` source for each probe. git reports the pattern that decides the path, and in-tree `.gitignore` files outrank `.git/info/exclude`, which outranks `core.excludesFile`. So when the tree's own files don't decide a probe, the source is `.git/info/exclude` (rejected by its name) or the excludes file by its full path (rejected as absolute), including a global file named `.gitignore` and git's default `$XDG_CONFIG_HOME/git/ignore`. Tests cover all three: `.git/info/exclude`, a global excludes file named `.gitignore` in `HOME`, and the XDG default.

### The moved helpers

`git` and `confirm_the_repository` moved to `src/sds/checks/git.py` with `SECONDS` and `DROPPED_PREFIX`. Their bodies are unchanged except one addition: a keyword `accepted: tuple[int, ...] = (0,)`, the exit codes that are answers. `check-ignore` exits 1 when it ignores none of the paths, which is the "every pattern missing" answer, not an error. Every existing caller passes no `accepted`, so it raises on any non-zero exit exactly as before. `tests/checks/test_secrets_check.py` needed no change: it doesn't import or patch the helpers. `src/sds/checks/word_list_generator.py` has its own `_git` with different behavior (no time limit, different errors); I left it, as it's outside what I own.

## Tests and checks run

| What | Result |
|---|---|
| `uv run pytest tests/checks/test_secret_files_check.py tests/checks/test_secrets_check.py` | 50 passed, then 17 + 34 after the two added tests |
| `make check` (before merging `main`, no `SDS_TEST_DATABASE`) | Every proof in `test_make_check.py` passed (72); `tests` failed only on the record tests needing the database |
| `git merge origin/main` | First up to date at `8ab4944`; later merged `b1222f2` (PR 37) without conflicts |
| `SDS_TEST_DATABASE=postgresql://…/sds_test_hq_w_395 make check` | `all checks: passed`, 8m31s on this Mac, output below; again after merging `b1222f2`: `all checks: passed`, 3,787 collected, `secret files: passed (3 patterns of secret files)` |
| `code-standards risk --repo .` | `high-risk` (the `secrets` rule matches the file names), so I ran `vendor-review` |
| `vendor-review` (Claude and Codex; agy off by configuration) | Exit 0; one merged finding, reproduced (see "Concerns") |
| `/code-review` (medium) | Three nits, answered in "Self-review" and "Concerns" |
| CI, [run 47131928643](https://github.com/AlobarQuest/sds/actions/runs/47131928643) | Passed; 3,723 collected; tests check 13m56s; job 14m36s |
| CI, [run 47135345724](https://github.com/AlobarQuest/sds/actions/runs/47135345724), merged with `b1222f2` | Passed; 3,787 collected; tests check 12m02s |

`make check` after the merge:

```
lint: passed (257 Python files)
format: passed (257 Python files)
types: passed (257 Python files)
tests: passed (3723 tests collected, 3722 passed: … tests/checks/test_make_check.py 72, … tests/checks/test_secret_files_check.py 17, …)
recorded failures: 1 failed
  tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
areas: passed (258 files of code)
words: passed (266 files)
secrets: passed (309 files, and 481 versions of files and 38 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

### What the tests prove

Each pattern ignored passes; a wider pattern (`*key`) passes; each pattern missing fails and is named with both probes; no `.gitignore` fails all three; a pattern anchored to the root (`/*.key`) fails at `x/x.key`; a pattern only in `x/.gitignore` fails at `x.key`; a negation `!x.env` fails; a pattern only in `.git/info/exclude`, only in a global excludes file named `.gitignore` in `HOME`, or only in git's default `$XDG_CONFIG_HOME/git/ignore` fails; a caller's `GIT_DIR` doesn't choose the repository; a folder below a repository's top and a folder outside any repository are couldn't check; `check-ignore` failing (a `git` shim on `PATH` that fails only `check-ignore`) is couldn't check; output that can't be read (the shim prints three fields) is couldn't check.

The `make check` proof drops `*.key\n` from a cut-down copy's `.gitignore` and gets `secret files: failed`, naming `*.key isn't ignored: x.key, x/x.key`, with every other check passed. The cut-down copy already holds `.gitignore` (it cuts only files under `tests/<area>/`), so `KEPT` is unchanged. Every existing proof's expected answers held with the new name in `NAMES`.

### Mutations

Each mutation was applied to a copy of `secret_files_check.py` and the original restored after (confirmed with `cmp`). Every one makes `test_secret_files_check.py` fail:

| Mutation | Tests failing |
|---|---|
| No folder-down probe (`return name, name`) | 6 |
| No in-tree test (`not Path(source).is_absolute()` → `True`) | 1 (the global `.gitignore` in `HOME`) |
| No negation test | 1 |
| No `.gitignore` name test | 1 (`.git/info/exclude`) |
| `accepted=(0,)` instead of `(0, 1)` | 1 (no `.gitignore`) |
| Never a finding (`if missed:` → `if False:`) | 10 |
| No field-count test | 1 |

The first two runs left the in-tree test and the field-count test unguarded; I added the global `.gitignore` and unreadable-output tests, and both mutations then failed.

## Files changed

`README.md`, `src/sds/checks/git.py` (new), `src/sds/checks/own_checks.py`, `src/sds/checks/secret_files.py` (new), `src/sds/checks/secret_files_check.py` (new), `src/sds/checks/secrets_check.py`, `tests/checks/test_make_check.py`, `tests/checks/test_secret_files_check.py` (new), and this report.

## Left out, on purpose

- **The manifest rules** (`.bws-secrets.toml` and its drift): the model says no repository holds a manifest for a client.
- **Referencing secrets by UUID:** the model has code ask by name, with settings mapping names to IDs.
- **The allowlist of acknowledged findings:** not copied, per the handoff. The handoff gives no reason; my reading is that nothing here may pass by being excused.
- **The bootstrap-token-inline rule** (Infra Brain 593): left out per the handoff, which gives no reason.
- **`*-migration/`:** see "The patterns and their source".

## Self-review

- The check never says passed; `run_check` works out the answer from `Found`.
- The README describes the check without repeating the patterns; it points at `secret_files.py`, the list's one home.
- `/code-review` nits: (1) the `x/` folder rule, and (2) a relative `core.excludesFile` ending in `.gitignore`, are in "Concerns". (3) The sds `.gitignore` also lists `.env`, `.env.*`, `.envrc`, and `.pypirc`, which the check doesn't verify. The handoff limits the list to the rule's globs, so I didn't add them; HQ may want to.

## Concerns

1. **Reproduced: a specific negation passes.** Codex's high finding, which `vendor-review` merged with mine. A `.gitignore` of `*.env`, `*.password`, `*.key`, and `!production.env` passes, though `production.env` can be committed. The probes test only `x.env` and `x/x.env`. Reproduction: that `.gitignore` in a new git repository; the check answers passed. (I ran it as a pytest test outside the repo; it failed on `answer is not Answer.PASSED`.)
2. **Reproduced: a rule for the probe folder passes the nested probe.** `/*.key` plus `x/` (or `*.key` only in `x/.gitignore`) passes, though `other/a.key` isn't ignored. Reproduction: a `.gitignore` of `*.env`, `*.password`, `/*.key`, and `x/` in a new git repository; the check answers passed.
3. Both come from the probe design the handoff specifies (the scanner's own probe, plus one folder down), so I didn't change it. A possible follow-up: also fail on any `!` line in a tracked `.gitignore` whose name matches a secret-file pattern, and probe a second, unlikely folder name. It's HQ's choice.
4. **A relative `core.excludesFile` named `.gitignore`** would be read as one of the tree's own files. git reports such a file by the path as configured. This needs a person's config to point at a relative `.gitignore`; I judged it not worth more code.
5. **`vendor-review` ran Claude and Codex; agy is off by configuration.** Both seats finished; none failed.
6. **The tests check in CI is 64 seconds under the 15-minute line.** The new `make check` proof runs one more cut-down copy, and runner time varies between runs, so the next proof added to `test_make_check.py` may cross it. The line is HQ's to revisit.
7. Other sessions' `make check` runs were on this Mac while mine ran; mine passed regardless. I stopped no process.

## Rules followed

This is version 1's code (the checks foundation), so I wrote ordinary tests, not rule tests.

| Rule | How the change meets it |
|---|---|
| 5 | Doesn't apply: no flow between stages here. The check only reads. |
| 6 | Doesn't apply to code in this change: no stage record is written. |
| 21 | git runs with a 120-second limit; past it the answer is couldn't check, naming what wasn't examined. The check writes nothing, so running it twice does no harm. |
| 30 | git's output is checked before it's used: four fields per probe, or couldn't check. |
| 9 | The new check blocks at Verify through `make check`; every existing proof and check still passes. |
| 10 | The check is a machine's check at Verify; it gives one of three answers. |
| 16 | The check asks git rather than trusting that `.gitignore` says the right thing. |
| 27 | Doesn't apply: no Release. |
| 34 | The check lives in the checks foundation, outside anything Make produces. |
| 11 | Doesn't apply: no record entry. |
| 28 | Doesn't apply: no record entry. |
| 12 | Doesn't apply: no secret is held or read. |
| 23 | No secret appears anywhere: a finding names a pattern and probe paths, never a file's contents. |
| 35 | Doesn't apply: no lane or acting. |

Build qualities: 1, the patterns have one home and the git helpers were moved, not copied; 2, every failure to examine is couldn't check; 3, the list, the check, and the git helpers are separate small modules; 4, the check returns `Found`, which `run_check` checks; 5, the tests run in `make check` and the mutations show they guard each part; 6, nothing dead (the moved code left `secrets_check.py`); 7, the README describes what the check does; 8, the standard (D-104) is now checked by a machine.

## Standards followed

| Standard | How the change meets it |
|---|---|
| Code Brain 4 | No exception is swallowed: each git failure becomes `CouldntCheckError` with its reason. |
| Code Brain 5 | A finding names a pattern and probe paths, never a file's contents. |
| Code Brain 3 | No logging added. |
| Infra Brain 591 | No token-shaped literal in any file on the branch; the `secrets` check passes. |
| Infra Brain 592 | Same for history: `secrets: passed (… 481 versions of files and 38 commits)`. |
| Infra Brain 593 | Holds: no bootstrap token inline. The rule isn't copied (see "Left out"). |
| Infra Brain 211 | The PR targets `main`. |
| Infra Brain 2 | No secret or `.env` file tracked; this check now guards that `.gitignore` covers them. |
| Infra Brain 212, 1032 | Not applicable: nothing has a public domain or holds a credential. |
