Outcome: done

# Report: the secret files check, two gaps closed (sds #39's follow-ups 1 and 2)

Worker W-397. Branch `hq/p2-s4-secret-files-gaps`, PR [#41](https://github.com/AlobarQuest/sds/pull/41), not merged.

## Summary

- **Both reproductions now fail.** `*.env` plus `!production.env` fails, naming `*.env`, the `.gitignore`, and the line. `/*.key` plus `x/` fails, naming `sds-probe/x.key`.
- **A negation is found by glob overlap, not by matching one glob as a name.** The first `vendor-review` (Codex, high, reproduced) showed `!prod*`, `!prod*.e*`, and `!production.en?` passing under the handoff's literal "matches by glob". The check now fails when some name matches both the negation's last path part and a pattern.
- **`/code-review` found four more misses, all fixed:** case (`!Production.ENV`), a POSIX class (`[[:lower:]]`), an escaped `\*` read as a wildcard, and a long line giving `RecursionError`.
- **The second `vendor-review` found two over-reports, both reproduced and left open (concerns 1 and 2).** Each answers failed where git still ignores the file; neither can give a wrong passed.

## What I built

| File | What changed |
|---|---|
| `src/sds/checks/secret_files_check.py` | A second probe folder; listing and reading the tree's `.gitignore` files; finding negations by glob overlap |
| `tests/checks/test_secret_files_check.py` | 58 tests, up from 17. New tests cover both reproductions, negations, escapes, nested files, unreadable files, and git's time limit |
| `README.md` | The secret files paragraph says what the check also fails on, and when it gives couldn't check |

`secret_files.py`, `git.py`, `test_make_check.py`, and `word_exceptions.toml` are unchanged.

### The second probe folder

`PROBE_NAME = "x"` and `PROBE_FOLDERS = ("x", "sds-probe")` are the probe names' one home. Each pattern gets three probes: `x.env`, `x/x.env`, and `sds-probe/x.env`. The second folder's name doesn't start with `x`, so one rule such as `x*/` can't cover both, and no pattern of secret files names it. The existing `make check` proof asserts the substring `*.key isn't ignored: x.key, x/x.key`; the new probe comes last, so that proof holds without a change.

### How the `.gitignore` files are listed

`git ls-files --cached --others --exclude-standard -z -- ':(glob)**/.gitignore'`, run through the existing `git()` runner (fixed arguments, no shell, the caller's `GIT_*` dropped, the 120-second limit). That lists every tracked `.gitignore`, wherever it is, and every untracked one outside an ignored folder. The code keeps only paths whose last part is `.gitignore`, and removes duplicates (an unmerged file is listed once for each version). A tracked `.gitignore` inside an ignored folder is still listed and read, and a test covers it. The listing runs inside the same `try` as the probes, so git failing or timing out gives "no pattern of secret files was examined: …".

### How a negation is found

Each listed file is read as bytes and decoded with `surrogateescape`. A file that can't be read goes on `Found.unchecked` as `<path> can't be read: <reason>`, so the answer is couldn't check unless another finding makes it failed. Each line is read the way git reads it. I confirmed each case with `git check-ignore -v --no-index` in a scratch repository:

- Split on `\n`; drop one trailing `\r` and a leading byte order mark.
- Drop trailing spaces unless a backslash escapes them (`!production.env  ` is a negation).
- A negation starts with `!`. ` !x.env` (leading space), `\!x.env`, and `#!x.env` aren't negations.
- Take the part after the last `/`. A negation ending in `/` names only folders; its last part is empty and matches no pattern (`!keys/` and `!x.env/` pass).
- Read the part and each pattern as tokens: `*`, `?`, a bracket class, or a literal. `\c` is a literal `c`, `*` and `?` included. A bracket holding a POSIX class such as `[:lower:]` is read as any one character. Case is folded on both sides, as git does where `core.ignoreCase` is set, so the answer is the same on every machine.
- The two token lists overlap when some name matches both. A table filled from the ends decides that, with no recursion, so a 5,000-character line is read.

A finding is `<pattern> is un-ignored at <file> line <n>`. It names the pattern, the file, and the line number, never the line's text.

## Reproductions

Each case is a `.gitignore` in a new git repository. I ran it through `run_check` with `HOME` set to an empty folder.

| Case | Before (at `c7a0258`) | After |
|---|---|---|
| `*.env`, `*.password`, `*.key`, `!production.env` | `passed` | `failed`: `*.env is un-ignored at .gitignore line 4` |
| `*.env`, `*.password`, `/*.key`, `x/` | `passed` | `failed`: `*.key isn't ignored: sds-probe/x.key` |

The first `vendor-review` finding was reproduced in the same way: `!prod*.e*`, `!prod*`, and `!production.en?` each un-ignore `production.env` (git's `check-ignore -v` names the negation), and the check answered passed. All three now fail and are in the test file.

## Tests and checks

| Check | Result |
|---|---|
| `tests/checks/test_secret_files_check.py` | 58 passed |
| `make check`, before merging `0de9438` | `all checks: passed` |
| `make check`, after merging `main` at `0de9438` | `all checks: passed`. A first run failed one proof, because I wrote this report into the tree while the run copied it. I committed the report, and the rerun passed |
| `code-standards risk` | `high-risk` (`secrets:` both changed files), so `vendor-review` ran |
| `vendor-review` 1 (Claude and Codex; agy off by configuration) | Exit 0. One merged finding, high, reproduced, fixed |
| `/code-review` (medium) | Two important and three nits. All fixed |
| `vendor-review` 2, on the final diff (Claude and Codex; agy off by configuration) | Exit 0. Two findings, both reproduced, both over-reports (concerns 1 and 2) |
| CI, PR #41 | [Run 47149217633](https://github.com/AlobarQuest/sds/actions/runs/47149217633) on `8b1dec1`: passed. 3,874 collected; the tests check took 13m45s (from `types` passing at 16:20:14 to `tests` passing at 16:33:59 UTC); the job took 14m27s |

`make check` after the merge:

```
lint: passed (260 Python files)
format: passed (260 Python files)
types: passed (260 Python files)
tests: passed (3874 tests collected, 3873 passed: … tests/checks/test_make_check.py 72, … tests/checks/test_secret_files_check.py 58, …)
recorded failures: 1 failed
  tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
areas: passed (261 files of code)
words: passed (269 files)
secrets: passed (317 files, and 522 versions of files and 46 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

### What the new tests prove

- **Both reproductions:** `!production.env` fails, and so does a rule for `x/`, which fails at `sds-probe/x.key`.
- **Negations that fail and name their pattern and line:** `!production.env`, `!config/*.env`, `!*.key`, `!*.passwor?`, `!production.en?`, `!*.[e]nv`, `![!a]*.key`, `!**/staging.password`, `!production.env  `, `!production.en\v`, `!a!b[*].key`, `!Production.ENV`, `!production.[[:lower:]]nv`, and `!production.[![:digit:]]nv`. Each fails on its one pattern only.
- **Negations that fail every pattern:** `!*`, `!prod*`, `!prod*.*`, and `!*.[ekp]*`.
- **Lines that pass:** `!.env.example`, `!keys/`, `!x.env/`, `\!x.env`, ` !x.env`, `#!x.env`, `!*.md`, `!*.en`, `!*.[!e]nv`, `!README*.md`, `!production.env\ `, `!production\*.md`, and `!production.en\?`.
- **Nested files:** a negation in `deep/er/.gitignore` (CRLF line endings) fails, naming that file and line 3. One after a byte order mark fails. An untracked `.gitignore` in an ignored folder isn't read, and a tracked one there is.
- **Couldn't check:** an unreadable `.gitignore` (`Path.read_bytes` patched to refuse, so the test doesn't depend on file modes or on running as root) gives `sub/.gitignore can't be read: Permission denied`. A tracked `.gitignore` deleted from the tree gives `… No such file or directory`. git running past its limit, for `check-ignore` and for `ls-files`, gives `… git <command> ran past 120 seconds`. The test patches `subprocess.run` in `sds.checks.git` to raise `TimeoutExpired` for that command only, and runs every other git call for real, so it doesn't wait.
- **Long lines:** a 5,000-character negation is read, not `RecursionError`.

### Mutations

Each mutation was applied to `secret_files_check.py`, the test file was run, and the original was restored (confirmed with `cmp`).

| Mutation | Tests failing |
|---|---|
| No `.gitignore` listed | 15 |
| `ls-files` without `--others` / without `--cached` / without `--exclude-standard` | 12 / 2 / 1 |
| An unreadable file reported as failed, not unchecked | 2 |
| Line numbers from 0 | 10 |
| No trailing-space strip / no CR strip / no byte-order-mark strip | 1 / 1 / 1 |
| A leading space before `!` still negates | 1 |
| One probe folder only | 8 |
| No case folding | 1 |
| A POSIX class split at its first `]` / kept as text | 2 / 2 |
| `\*` read as a wildcard | 1 |
| A negated class read as a plain one | 1 |
| No bracket classes | 1 |
| Overlap: the first glob's `*` matches nothing / the second's | 4 / 17 |
| Overlap: unequal ends overlap | 28 |
| Overlap: any two characters fit | 26 |

Two mutations survived, and I removed the code each showed was dead. A separate check for a trailing `/` was redundant, because the empty last part already matches nothing. A set of every printable character as overlap candidates was also redundant, because each pattern of secret files is `*` plus literals, so a literal is always a candidate. One more survives: a literal written as `[c]` rather than `glob.escape(c)`. It's wrong only for `c` = `!`, and a literal `!` only ever lines up against a pattern's `*`, which absorbs it unchecked. I kept `glob.escape`, which is correct.

## Files changed

- `src/sds/checks/secret_files_check.py`
- `tests/checks/test_secret_files_check.py`
- `README.md` (the secret files paragraph)
- `docs/superpowers/reports/p2-s4-secret-files-gaps-report.md` (this report)

## Self-review

- **Scope:** the handoff asked for a negation whose last path part "matches one of the secret-file patterns by glob". Read literally (one glob tested as a name against the other), `!prod*` passes, which Codex rated high and I reproduced. I read "matches by glob" as "some name matches both", which every example in the handoff still satisfies: `!production.env`, `!config/*.env`, and `!*.key` fail; `!.env.example` and `!keys/` pass. I didn't ask HQ first, because the stricter reading only adds failures, and the handoff's stop points don't cover it.
- **Fail closed:** every limit left open answers failed when git still ignores the file. None answers passed for a file that can be committed.
- **Size:** `secret_files_check.py` is 170 lines. The tokenizer and the overlap table are about 50 of them. They could move to their own module, but no other code uses them, and the files I own don't include a new one.
- **No secrets:** a finding never holds a line's text. No token-shaped value is in a test.

## Concerns

1. **A POSIX class is read as any one character, so it over-reports.** Codex (second review, medium) reproduced: `!production.[[:digit:]]nv` fails, though git still ignores `production.env`. Reading each class exactly needs a table of class names. I chose the fail-closed reading. HQ may want it exact.
2. **A `.gitignore` that's a symlink is read through its link.** git doesn't read a symlinked `.gitignore`, so a negation in the linked file fails the check though git ignores it. This was my finding in the second review, and I reproduced it. It fails closed.
3. **Case folding fails closed on a case-sensitive repository.** `!PRODUCTION.ENV` fails everywhere, though on Linux git doesn't match `PRODUCTION.ENV` with `*.env`. Folding always gives the same answer on every machine; reading `core.ignoreCase` would make the answer depend on the clone.
4. **Overlap candidates are the characters the two tokens name.** That's exact while every pattern of secret files is `*` plus literal characters, as the list is now. A pattern with two bracket classes facing each other could need more candidates. The docstring of `_fits_both` says so.
5. **The tests check in CI:** it took 13m45s in CI, 75 seconds under the 15-minute line, with 3,874 tests collected (#39's run had 3,723 and took 13m56s). This change adds 41 tests to `test_secret_files_check.py`, which take about 5 seconds, and no new proof in `test_make_check.py`. The margin is still thin.
6. **Left out on purpose:** #39's follow-up 4, the other names in sds's `.gitignore` (`.env`, `.env.*`, `.envrc`, `.pypirc`). Also follow-up 5, a relative `core.excludesFile` named `.gitignore`.
7. **`vendor-review` ran Claude and Codex both times; agy is off by configuration.** No seat failed.
8. **The `/code-review` fork started its own `make check`.** It doesn't say with which database, and it timed out and moved to the background. Mine ran with `sds_test_hq_w_397` and passed. I stopped only my own two earlier `make check` runs (by task id), which the next commits had made out of date.

## Rules followed

This is version 1's code (the checks foundation), so I wrote ordinary tests, not rule tests.

| Rule | How the change meets it |
|---|---|
| 5 | Doesn't apply: no flow between stages. The check only reads. |
| 6 | Doesn't apply to this code: no stage record is written. |
| 21 | Both git calls run with the runner's 120-second limit. Past it the answer is couldn't check, and a test proves it for each call without waiting. The check writes nothing, so running it twice does no harm. |
| 30 | What comes from outside SDS is checked before use. git's `check-ignore` output must hold four fields for each probe. `ls-files` paths are kept only when named `.gitignore`. A file that can't be read is couldn't check. |
| 9 | The check blocks at Verify through `make check`. Every existing test and proof still passes. |
| 10 | It's a machine's check at Verify and gives one of three answers. |
| 16 | The check asks git which paths it ignores, and reads the files git lists, rather than trusting what a `.gitignore` seems to say. |
| 27 | Doesn't apply: no Release. |
| 34 | The check lives in the checks foundation, outside anything Make produces. |
| 11 | Doesn't apply: no record entry. |
| 28 | Doesn't apply: no record entry. |
| 12 | Doesn't apply: no secret is held or read. |
| 23 | No secret appears anywhere. A finding names a pattern, a probe path, a file, and a line number, never a file's contents. |
| 35 | Doesn't apply: no lane or acting. |

Build qualities: the probe names have one home (1). An unreadable file, a git failure, and git's time limit each give couldn't check, never passed (2). Dead code that mutations exposed was removed (6). The README paragraph says what the check does (7).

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
