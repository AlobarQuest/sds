Outcome: done

# Report: the secret files check, two gaps closed (sds #39's follow-ups 1 and 2)

Worker W-397. Branch `hq/p2-s4-secret-files-gaps`, PR [#41](https://github.com/AlobarQuest/sds/pull/41), not merged. The check's final code is `a198c6d`. `6ef8675` fixes one test for CI, and the commits after it change only this report.

## Summary

- **Both reproductions now fail.** `*.env` plus `!production.env` fails, naming `*.env`, the `.gitignore`, and the line. `/*.key` plus `x/` fails, naming `sds-probe/x.key`.
- **A negation is a finding when some name could match both its last path part and a pattern.** Three review rounds each found a negation the previous reading missed. I settled on a reading that can only be wider than git: every bracket counts as any one character, and case is folded. I compared it with git on 152 generated negations (76 forms, with `core.ignoreCase` off and on). There was no wrong passed; the 32 differences are all over-reports.
- **An untracked `.gitignore` that is itself ignored is read too,** because git reads it. The advisor found this gap, and I reproduced it.
- **One wrong passed is left, and it's the probe design's (concern 1).** `/*.key` plus `/*/*.key` passes, though `a/b/c.key` isn't ignored. Every fixed set of probes has a version of this, so it's HQ's choice.
- **Over-reports are left on purpose (concerns 2 to 5).** Codex rated one medium: `!production.[xy]nv` fails, though git still ignores `production.env`.

## What I built

| File | What changed |
|---|---|
| `src/sds/checks/secret_files_check.py` | A second probe folder. It lists and reads the tree's `.gitignore` files, and finds negations by glob overlap |
| `tests/checks/test_secret_files_check.py` | 65 tests, up from 17 |
| `README.md` | The secret files paragraph says what the check also fails on, and when it gives couldn't check |

`secret_files.py`, `git.py`, `test_make_check.py`, and `word_exceptions.toml` are unchanged.

### The second probe folder

`PROBE_NAME = "x"` and `PROBE_FOLDERS = ("x", "sds-probe")` are the probe names' one home. Each pattern gets three probes: `x.env`, `x/x.env`, and `sds-probe/x.env`. The second folder's name doesn't start with `x`, so one rule such as `x*/` can't cover both, and no pattern of secret files names it. The existing `make check` proof asserts the substring `*.key isn't ignored: x.key, x/x.key`. The new probe comes last, so that proof holds without a change.

### How the `.gitignore` files are listed

Two `git ls-files` calls, through the existing `git()` runner: fixed arguments, no shell, the caller's `GIT_*` dropped, and the 120-second limit. Both take the pathspec `':(glob)**/.gitignore'` and `--exclude-standard -z`.

1. `--cached --others`: every tracked `.gitignore`, wherever it is, and every untracked one that isn't ignored.
2. `--others --ignored --directory`: every untracked `.gitignore` that is itself ignored, such as one named by `/sub/.gitignore`. git still reads such a file. `--directory` names a wholly ignored folder (`.venv/`) instead of listing what's inside, so a `.gitignore` inside an ignored folder isn't read.

The code keeps only paths whose last part is `.gitignore`, which drops the folder names from the second call. It also removes duplicates: git lists a file with unmerged changes once for each version. A test covers each, and so does a mutation. The calls run inside the same `try` as the probes, so git failing or timing out gives "no pattern of secret files was examined: …". On the sds tree the listing is `['.gitignore']`.

### How a negation is found

Each listed file is read as bytes and decoded with `surrogateescape`. A file that can't be read goes on `Found.unchecked` as `<path> can't be read: <reason>`. The answer is then couldn't check, unless another finding makes it failed. Each line is read as git reads it. I confirmed each rule with `git check-ignore -v --no-index` in a scratch repository:

- Split on `\n`. Drop one trailing `\r` (git reads a CRLF file's `!g.env` as a negation) and a leading byte order mark.
- Drop trailing spaces unless a backslash escapes them, so `!production.env  ` is a negation.
- A negation starts with `!`. ` !x.env` (leading space), `\!x.env`, and `#!x.env` aren't negations.
- Fold case, as git does where `core.ignoreCase` is set, so the answer is the same on every machine.
- Read the line as tokens: any run (`*`), any one character (`?` or a whole bracket), or a character that stands for itself (`\c` is `c`). A bracket ends as git ends it. A `]` first, or after `!` or `^`, is a member, `\` escapes the next character, and `[:class:]` runs to its `:]`. A `[` that isn't closed stands for itself.
- Take the tokens after the last `/` token. A `/` inside a bracket isn't one. A negation ending in `/` names only folders, and its last part is empty, so it matches nothing.
- The last part and each pattern overlap when some name matches both. A table filled from the ends decides that, with no recursion, so a 5,000-character line is read.

A finding is `<pattern> is un-ignored at <file> line <n>`. It names the pattern, the file, and the line number, never the line's text.

## Reproductions

Each case is a `.gitignore` in a new git repository. I ran it through `run_check` with `HOME` set to an empty folder.

| Case | Before (at `c7a0258`) | After (at `a198c6d`) |
|---|---|---|
| `*.env`, `*.password`, `*.key`, `!production.env` | `passed` | `failed`: `*.env is un-ignored at .gitignore line 4` |
| `*.env`, `*.password`, `/*.key`, `x/` | `passed` | `failed`: `*.key isn't ignored: sds-probe/x.key` |

Each wrong passed that a review found was reproduced before its fix: git's `check-ignore -v` named the negation, and the check answered passed. Each case is now a test:

- `!prod*`, `!prod*.e*`, and `!production.en?`, from the first `vendor-review` (Codex, high).
- `!Production.ENV`, `!production.[[:lower:]]nv`, a 5,000-character line (`RecursionError`), and `\*` read as a wildcard (an over-report), from the first `/code-review`.
- `!prod.[!E]nv`, from the advisor. My case folding had turned `[!E]` into `[!e]`.
- `/sub/.gitignore` plus `sub/.gitignore` holding `!production.env`, from the advisor.

### The differential against git

`/tmp/w397/differential.py`, outside the repository, isn't committed. The root `.gitignore` holds `*.env`, and each generated negation sits in its own folder's `.gitignore`. Each negation is `prod.env` with one letter of `env` swapped for one of 19 forms: the letter, upper case, `?`, `[e]`, `[!e]`, `[!E]`, `[^e]`, `[E-e]`, `\e`, `[\]e]`, `[e/]`, `[[:lower:]]`, `[![:upper:]]`, `[[:alpha:]]`, `*`, an unclosed `[e`, `[]e]`, `[!]e]`, and `e*`. There are also 12 two-letter mixes and 7 others, such as `PROD.ENV`, `*/prod.env`, and `prod\.env`. One `check-ignore --stdin` call covers all of them, run once with `core.ignoreCase` false and once true: 152 cases.

| Result | Cases |
|---|---|
| Git and the check agree | 120 |
| Wrong passed (git un-ignores, the check passes) | 0 |
| Over-report (the check fails, git still ignores) | 32: negated classes such as `[!e]`, and case differences with `core.ignoreCase` false |

## Tests and checks

| Check | Result |
|---|---|
| `tests/checks/test_secret_files_check.py` | 65 passed, also with `user.useConfigOnly=true`, which stops git guessing an identity as CI's does |
| `make check` on `a198c6d`, which holds `main` at `0de9438` | `all checks: passed` (the output follows). The same on `955ba76`, after the test fix |
| `code-standards risk` | `high-risk` (`secrets:` both changed files), so `vendor-review` ran |
| `vendor-review` 1, on `dde2c45` (Claude and Codex; agy off by configuration) | Exit 0. One merged finding, high, reproduced, fixed in `7ffaccc` |
| `/code-review` 1 (medium), on `7ffaccc` | Two important and three nits, reproduced. Fixed in `3c96773` |
| `vendor-review` 2, on `3c96773` | Exit 0. Two over-reports, reproduced (POSIX classes, symlinks) |
| Advisor review, on `779f19c` | A wrong passed (`[!E]` folded) and an unlisted ignored `.gitignore`, both reproduced. Fixed in `a198c6d` |
| `vendor-review` 3, on `a198c6d` (Claude and Codex; agy off by configuration) | Exit 0. Three findings, all reproduced: the depth limit (concern 1), a bracket over-report (concern 2, Codex medium), and the symlink read-through (concern 4) |
| `/code-review` 2 (medium), on `a198c6d` | Three nits. An escaped `\/` splits the last part (an over-report, concern 5). A tracked `.gitignore` deleted from the tree gives couldn't check (deliberate and tested). A trailing `\r` is dropped: the reviewer says git keeps it, but git reads a CRLF negation as a negation, which I confirmed, so no change |
| CI, PR #41, on `a198c6d` ([run 47155893168](https://github.com/AlobarQuest/sds/actions/runs/47155893168)) | Failed. `test_a_gitignore_with_unmerged_changes_is_read_once` ran `git merge` with no committer identity under the fixture's empty `HOME`. macOS git guesses an identity; CI's refuses, so the merge never ran. Two `make check` proofs failed with it, because they run the same test in a copy. `6ef8675` names a committer and asserts the merge stops on a conflict (exit 1) |
| CI, PR #41, on `955ba76` ([run 47158363681](https://github.com/AlobarQuest/sds/actions/runs/47158363681)) | Passed. 3,881 collected. The tests check took 9m03s (from `types` passing at 17:06:26 to `tests` passing at 17:15:29 UTC); the job took 10m03s. Earlier runs on this branch: 13m45s on `8b1dec1` with 3,874 collected, and #39's 13m56s. Runner time varies more than this change adds |

`make check` on `a198c6d`:

```
lint: passed (260 Python files)
format: passed (260 Python files)
types: passed (260 Python files)
tests: passed (3881 tests collected, 3880 passed: … tests/checks/test_make_check.py 72, … tests/checks/test_secret_files_check.py 65, …)
recorded failures: 1 failed
  tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
areas: passed (261 files of code)
words: passed (269 files)
secrets: passed (317 files, and 525 versions of files and 48 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

An earlier run, after merging `0de9438`, failed one proof (`test_a_copy_leaves_out_only_the_proofs`). The cause was mine: I wrote this report into the tree while the run was copying it. I committed the report and ran it again, and it passed.

### What the new tests prove

- **Both reproductions:** `!production.env` fails, and a rule for `x/` fails at `sds-probe/x.key`.
- **Negations that fail, each on its one pattern, naming the pattern and line:**
  - Plain and path forms: `!production.env`, `!config/*.env`, `!*.key`, `!**/staging.password`.
  - Wildcards: `!*.passwor?`, `!production.en?`.
  - Brackets: `!*.[e]nv`, `![!a]*.key`, `!a!b[*].key`, `!production.[[:lower:]]nv`, `!production.[![:digit:]]nv`, `!prod.[!E]nv`, `!prod.[\]e]nv`, `!prod.[e/]nv`, `!prod.[]e]nv`, `!prod.[!]e]nv`.
  - Escapes and spacing: `!production.en\v`, `!production.env  `.
  - Case: `!Production.ENV`.
- **Negations that fail every pattern:** `!*`, `!prod*`, `!prod*.*`, `!*.[ekp]*`.
- **Lines that pass:** `!.env.example`, `!keys/`, `!x.env/`, `\!x.env`, ` !x.env`, `#!x.env`, `!*.md`, `!*.en`, `!README*.md`, `!production.env\ `, `!production\*.md`, `!production.en\?`.
- **Only the last path part counts:** with the list patched to `.env`, `!config/.env` fails. Each listed pattern starts with `*`, which a folder before the last part can't stop matching, so only a pattern like that one shows the rule.
- **Which files are read:**
  - A negation in `deep/er/.gitignore` (CRLF endings) fails, naming that file and line 3.
  - One after a byte order mark fails.
  - An ignored `sub/.gitignore` fails.
  - An untracked `.gitignore` inside an ignored folder isn't read; a tracked one there is.
  - A `.gitignore` with unmerged changes is read once.
- **Couldn't check:**
  - An unreadable `.gitignore` gives `sub/.gitignore can't be read: Permission denied`. The test patches `Path.read_bytes` to refuse, so it doesn't depend on file modes or on running as root.
  - A tracked `.gitignore` deleted from the tree gives `… No such file or directory`.
  - git running past its limit, for `check-ignore` and for `ls-files`, gives `… git <command> ran past 120 seconds`. The test patches `subprocess.run` in `sds.checks.git` to raise `TimeoutExpired` for that command only, and runs every other git call for real, so it doesn't wait.
- **Long lines:** a 5,000-character negation is read without a `RecursionError`.

### Mutations

These ran on the final `secret_files_check.py` (`a198c6d`) and the final tests. Each mutation was applied, the test file was run, and the original was restored (confirmed with `cmp`). Every one makes a test fail.

| Mutation | Tests failing |
|---|---|
| No `.gitignore` listed | 31 |
| No first `ls-files` call / no second call | 27 / 27 |
| First call without `--cached` / without `--others` | 3 / 26 |
| Second call without `--directory` | 1 |
| No name filter / no duplicate removal | 1 / 1 |
| An unreadable file reported as failed, not unchecked | 2 |
| Line numbers from 0 | 27 |
| No trailing-space strip / no CR strip | 1 / 1 |
| A leading space before `!` still negates | 1 |
| No case folding | 1 |
| The whole line matched, not its last part | 1 |
| One probe folder only | 8 |
| An escape ignored / an escape inside a bracket ignored | 1 / 1 |
| A bracket read as a literal `[` | 6 |
| A `]` right after `[` closes it / `!` after `[` not skipped | 2 / 1 |
| A `[:class:]` not skipped | 2 |
| `?` read as a literal | 2 |
| Overlap: the first glob's `*` matches nothing / the second's | 4 / 22 |
| Overlap: unequal ends overlap | 32 |
| Overlap: any two characters fit / any-one fits nothing | 30 / 8 |

Earlier rounds' mutations exposed three pieces of dead code, which I removed: a separate check for a trailing `/`, a set of printable characters as overlap candidates, and the class-matching code that the bracket reading replaced. The first round of this list left three mutations alive. I added the tests that kill them: `[]e]`, `[!]e]`, and the last-part rule.

## Files changed

- `src/sds/checks/secret_files_check.py`
- `tests/checks/test_secret_files_check.py`
- `README.md` (the secret files paragraph)
- `docs/superpowers/reports/p2-s4-secret-files-gaps-report.md` (this report)

## Self-review

- **How I read "matches by glob":** the handoff asks for a negation whose last path part "matches one of the secret-file patterns by glob". Read literally, as one glob tested as a name against the other, `!prod*` passes; Codex rated that high, and I reproduced it. I read it as "some name could match both", which every example in the handoff still meets. `!production.env`, `!config/*.env`, and `!*.key` fail; `!.env.example` and `!keys/` pass. I didn't ask HQ first, because the wider reading only adds failures.
- **Wider than git, on purpose:** brackets count as any one character, and case is folded. My earlier exact reading of classes, combined with case folding, gave a wrong passed (`!prod.[!E]nv`), and each review round found another place where exact reading diverged from git. The differential found no wrong passed in this reading.
- **Size:** `secret_files_check.py` is 181 lines. About 60 of them are the tokenizer, the bracket reader, and the overlap table. They could move to their own module, but no other code uses them, and the files I own don't include a new one.
- **No secrets:** a finding never holds a line's text. No token-shaped value is in a test.
- **What I changed outside the handoff's two gaps:** reading an ignored `.gitignore`. It's within the handoff's listing rule ("untracked, not inside an ignored folder"), which my first listing missed.

## Concerns

1. **A rule for each depth passes the probes (wrong passed, reproduced).** `*.env`, `*.password`, `/*.key`, and `/*/*.key` ignore every probe, so the check passes, though git doesn't ignore `a/b/c.key`. This is the same kind of gap as #39's follow-up 2, one level deeper, and any fixed set of probes has a version of it. One way out is to also fail on a pattern of secret files that's matched only by a rule holding a `/`. I left it for HQ, because the handoff fixes the probe design.
2. **A bracket counts as any one character, so it over-reports.** Codex (third review, medium) reproduced this one: `!production.[xy]nv` fails, though git still ignores `production.env`. The differential found 32 over-reports of this kind and the case kind among 152 cases. Reading brackets exactly, with case folded, needs git's class rules (escapes, POSIX classes, ranges under folding) reproduced exactly. My attempt at that gave a wrong passed. HQ may prefer exact reading.
3. **Case folding over-reports on a case-sensitive repository.** `!PRODUCTION.ENV` fails everywhere, though on Linux git doesn't match `PRODUCTION.ENV` with `*.env`. Folding gives the same answer on every machine; reading `core.ignoreCase` would make the answer depend on the clone.
4. **A `.gitignore` that's a symlink is read through its link.** git doesn't read a symlinked `.gitignore`, so a negation in the linked file fails the check, though git ignores it. This was my finding in the second and third reviews, and I reproduced it.
5. **An escaped `\/` counts as a path separator.** `/code-review` found this one: `!a\/.env` reads as folder `a` and name `.env`. It's an over-report and can't happen with the listed patterns.
6. **The tests check in CI:** 9m03s on `955ba76` and 13m45s on `8b1dec1`, both under the 15-minute line. This change adds 48 tests to `test_secret_files_check.py`, which take about 6 seconds, and no new proof in `test_make_check.py`. The gap between the two runs is the runner, not the change.
7. **Left out on purpose:** #39's follow-up 4, the other names in sds's `.gitignore` (`.env`, `.env.*`, `.envrc`, `.pypirc`). Also follow-up 5, a relative `core.excludesFile` named `.gitignore`. The last-part rule and its test are ready for a pattern like `.env`.
8. **`vendor-review` ran Claude and Codex all three times; agy is off by configuration.** No seat failed.
9. **Processes:** the first `/code-review` fork started its own `make check` and didn't say with which database. I stopped only my own `make check` runs, by task id, after later commits made them out of date.

## Rules followed

This is version 1's code (the checks foundation), so I wrote ordinary tests, not rule tests.

| Rule | How the change meets it |
|---|---|
| 5 | Doesn't apply: no flow between stages. The check only reads. |
| 6 | Doesn't apply to this code: no stage record is written. |
| 21 | Every git call runs with the runner's 120-second limit. Past it the answer is couldn't check, and a test proves it for `check-ignore` and `ls-files` without waiting. The check writes nothing, so running it twice does no harm. |
| 30 | What comes from outside SDS is checked before use. git's `check-ignore` output must hold four fields for each probe. `ls-files` paths are kept only when named `.gitignore`. A file that can't be read is couldn't check. |
| 9 | The check blocks at Verify through `make check`. Every existing test and proof still passes, locally and in CI. |
| 10 | It's a machine's check at Verify and gives one of three answers. |
| 16 | The check asks git which paths it ignores, and reads the files git lists, rather than trusting what a `.gitignore` seems to say. |
| 27 | Doesn't apply: no Release. |
| 34 | The check lives in the checks foundation, outside anything Make produces. |
| 11 | Doesn't apply: no record entry. |
| 28 | Doesn't apply: no record entry. |
| 12 | Doesn't apply: no secret is held or read. |
| 23 | No secret appears anywhere. A finding names a pattern, a probe path, a file, and a line number, never a file's contents. |
| 35 | Doesn't apply: no lane or acting. |

Build qualities:

- 1: the probe names have one home.
- 2: an unreadable file, a git failure, and git's time limit each give couldn't check. Every limit of the negation reading over-reports rather than passes. The one wrong passed left is concern 1.
- 6: dead code that mutations exposed was removed.
- 7: the README paragraph says what the check does.

## Standards followed

| Standard | How the change meets it |
|---|---|
| Code Brain 4 (BLOCK) | No exception is swallowed. An `OSError` on reading becomes an `unchecked` entry naming the file and reason, and git's errors become `CouldntCheckError`. |
| Code Brain 5 (BLOCK) | A finding names a pattern, a file, and a line number, never a line's text. |
| Code Brain 3 (BLOCK) | Nothing here runs in production; no logging added. |
| Infra Brain 591, 592 (BLOCK) | No token-shaped literal in any tracked file or commit. `make check`'s secrets check passed over the history. |
| Infra Brain 593 (BLOCK) | No bootstrap token anywhere on the branch. |
| Infra Brain 211 (BLOCK) | The PR targets `main`. |
| Infra Brain 2 | No secret or `.env` file is tracked. Tests write `.gitignore` files in temporary folders only. |
| Infra Brain 212, 1032 | Don't apply: nothing has a public domain or holds a credential. |
