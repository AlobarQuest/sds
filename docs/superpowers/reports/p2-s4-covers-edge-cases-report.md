Outcome: done

# Report: pin `_covers` on its `**/` edge cases, and tidy the long-line tests

Worker W-452. Branch `hq/p2-s4-covers-edge-cases`, from `c888d76`. `origin/main` had no commits
past `c888d76` when I checked before opening the PR, so the merge from `main` was a no-op.

## What I built

All changes are in `tests/checks/test_secret_files_check.py`. Nothing in `src/` changed: `git diff
c888d76 HEAD -- src` is empty.

1. **Follow-up 4.** I added a parametrized test,
   `test_how_a_rules_double_stars_are_read`, with 13 cases. It calls `_covers` directly with the
   pattern `SECRET_FILES[0]` (`*.env`). That's the first of the check's own patterns, the one
   `_covers` receives from `_uncovered` in `check_secret_files_ignored`.
2. **Proof that it guards.** I ran two mutations of the strip, as described in the "Mutations"
   section.
3. **Follow-up 2.** The two literal `".gitignore"` values passed to a reader now use `IGNORE_FILE`
   (imported from `sds.checks.secret_files_check`):
   - `_negations(".gitignore", ...)` in `test_only_a_negations_last_path_part_is_matched`.
   - `negations(".gitignore", line)` in `test_a_lines_readers_take_time_that_grows_with_its_length`.

   The `_covers` growth test already read `IGNORE_FILE` through a local `root_file`. I dropped
   that local for the imported name. I left every `".gitignore"` that names a file written to disk
   in a tree (`tree / ".gitignore"`, `x/.gitignore`, and others), the `git add .gitignore` call,
   and the expected reason strings (`".gitignore line 4"`). In those places the literal is the
   file's name as git or the check prints it, and the existing assertions stay as they were.
4. **Follow-up 3.** I added one comment per group of direct reader calls:
   - Before `test_only_a_negations_last_path_part_is_matched` (`_negations`).
   - Before the new `_covers` test.

   - In the growth group's existing opening comment, which now reads "The check's readers of a
     line, called without git, so the time measured is theirs alone." It stays one comment.

## Pinned cases

Every expected answer is the base commit's answer: I ran `_covers` at `c888d76` before writing the
test. I also checked each rule against `git check-ignore --no-index` (git 2.54.0, Apple Git-157) in a scratch repository,
with probes `x.env`, `x/x.env`, `sds-probe/x.env`, and `a/b/c.env`. For the nested case, the rule
was in `sub/.gitignore` and I added the probe `sub/x.env`.

| id | source | rule | `_covers` | git ignores | Why |
|---|---|---|---|---|---|
| `no-slash` | `IGNORE_FILE` | `*.env` | True | all | No `/`: matches at any depth. |
| `leading-any-depth` | `IGNORE_FILE` | `**/*.env` | True | all | gitignore(5): a leading `**/` matches in all directories. |
| `rooted-any-depth` | `IGNORE_FILE` | `/**/*.env` | True | all | `/**/` matches zero or more directories from the root. |
| `repeated-any-depth` | `IGNORE_FILE` | `**/**/**/*.env` | True | all | Each `**/` matches zero or more folders; all are cut. |
| `rooted-repeated-any-depth` | `IGNORE_FILE` | `/**/**/*.env` | True | all | As before, after the leading `/`. |
| `bare-double-star` | `IGNORE_FILE` | `**` | True | all | No `/`, and `**` matches every name. |
| `double-star-name` | `IGNORE_FILE` | `**.env` | True | all | gitignore(5): other consecutive asterisks are regular asterisks, so this reads as `*.env`. |
| `folders-only` | `IGNORE_FILE` | `**/` | False | not `x.env` | A trailing `/` matches only a folder. git ignores nested probes only because it ignores their folder. |
| `folder-left-after-the-cut` | `IGNORE_FILE` | `**/sub/*.env` | False | none | The `/` left after the cut binds the rule to `sub/`. |
| `any-depth-not-leading` | `IGNORE_FILE` | `a/**/*.env` | False | only `a/b/c.env` | The `**/` isn't leading, so the rule is bound to `a/`. |
| `rooted-trailing-double-star` | `IGNORE_FILE` | `/**` | **False** | all | Understated. See the "Concerns" section. |
| `triple-star-folder` | `IGNORE_FILE` | `***/*.env` | **False** | all | Agrees with gitignore(5), not with git. See the "Concerns" section. |
| `nested-gitignore` | `sub/.gitignore` | `*.env` | False | only `sub/x.env` | `rule[0]` isn't `IGNORE_FILE`. The rule text is the same as `no-slash`, so only the source differs. |

## Mutations

I edited `src/sds/checks/secret_files_check.py` in my worktree and ran the whole test file for each
mutation. Afterward I restored the file with `git restore` and confirmed it matched a saved copy
byte for byte (`cmp`).

1. **Under-strip: cut only the first `**/`** (`while` changed to `if`). 3 failed, 121 passed:
   - New: `[repeated-any-depth]` and `[rooted-repeated-any-depth]`.
   - Existing: `test_a_rule_that_ignores_every_name_at_every_depth_is_passed[**/**/*.key]`.
2. **Over-strip: drop every leading `/`, and read `***/` as `**/`.** 6 failed, 118 passed:
   - New: `[rooted-trailing-double-star]` and `[triple-star-folder]`.
   - Existing: `test_a_pattern_ignored_only_at_the_root_is_failed`,
     `test_a_rule_for_the_first_probe_folder_doesnt_pass_the_pattern`,
     `test_rules_that_ignore_every_probe_but_not_every_depth_are_failed`, and
     `test_a_narrower_rule_after_a_wide_one_is_failed`.

Existing tests also catch both of those broad mutations. To find what only the new test catches, I
ran three narrower ones the same way:

3. **Don't cut a leading `/**/`** (the handoff's example: `start` always 0). 3 failed, 121 passed:
   - New: `[rooted-any-depth]` and `[rooted-repeated-any-depth]`.
   - Existing: `test_a_rule_that_ignores_every_name_at_every_depth_is_passed[/**/*.key]`.
4. **Read `***/` as `**/`, nothing else changed.** 1 failed, 123 passed: only the new
   `[triple-star-folder]`.
5. **Read a bare `/**` as `**`, nothing else changed.** 1 failed, 123 passed: only the new
   `[rooted-trailing-double-star]`.

Before this change, no test failed on mutation 4 or 5. After the mutations, `git diff c888d76 HEAD
-- src` is empty and `git status` shows no change in `src/`.

## Tests and checks run

- `make check` with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_452`. I created the
  database with `createdb` first. Final run on the final tree: exit 0.

  ```
  lint: passed (543 Python files)
  format: passed (543 Python files)
  types: passed (543 Python files)
  tests: passed (7266 tests collected, 7266 passed: ...)
  recorded failures: 0 failed
  areas: passed (544 files of code)
  words: passed (552 files)
  secrets: passed (655 files, and 1204 versions of files and 120 commits)
  secret files: passed (3 patterns of secret files)
  all checks: passed
  ```

- **Count.** 7,266 collected and passed, against 7,253 at `c888d76`. The difference of 13 is the
  new test's cases, named in the "Pinned cases" table. `tests/checks/test_secret_files_check.py`
  went from 111 to 124. CI on PR #90 at head `a03fe28` (run 47577714371):
  `tests: passed (7266 tests collected, 7266 passed`, `all checks: passed`. That matches the local
  count. The only file changed after `a03fe28` is this report, so the count doesn't change.
- **Earlier runs.** The first run failed on lint (a comment line 102 characters long, which I
  shortened). One later run failed on a record test, not a growth test. See concern 4.
- **`/code-review`** (medium) on `fafa092`, the first commit: no findings. That was before I
  reworded the test's comment.
- **`code-standards risk`**: `high-risk`, matched rule `secrets: tests/checks/test_secret_files_check.py`.
  The file name contains "secret"; the change is test-only.
- **`vendor-review`**: claude ok (approve, 0 findings) and codex ok (approve, 0 findings). agy was
  off by configuration. Nothing was dropped. The blast radius shows no references to the changed
  test functions. The seats reviewed the diff from `c888d76` to `d84f758`. Since then, the test
  file changed in two ways, and `git diff d84f758 HEAD -- tests` shows only these:
  - I renamed the new test from
    `test_a_rules_leading_any_depth_is_read_as_gitignore_reads_it`, because that name claimed
    more than two of its cases show.
  - I added follow-up 3's reason to the growth group's comment.

  Neither change alters behavior, so I didn't rerun the seats.

## Files changed

- `tests/checks/test_secret_files_check.py`
- `docs/superpowers/reports/p2-s4-covers-edge-cases-report.md` (this report)

## Self-review

- Each case has an explicit id, so a failure names the edge case.
- The non-`IGNORE_FILE` case uses the same rule text as a `True` case, so it proves `rule[0]`
  decides the answer.
- My first draft of the test's comment said every answer was git's own except the two marked. That
  was wrong for `**/`, where git ignores nested probes through their folder. I reworded it before
  the vendor seats ran.
- No `try`, no logging, no skip, no suppression comment, and no change to an existing assertion.

## Concerns

1. **`/**` is understated.** gitignore(5) says: "A trailing "/**" matches everything inside. For
   example, "abc/**" matches all files inside directory "abc", relative to the location of the
   .gitignore file, with infinite depth." With an empty prefix, `/**` in the root `.gitignore`
   matches everything, and git ignores every probe. `_covers` answers False, so the check reports
   "isn't ignored everywhere" for a rule that does cover the pattern. The error leans the safe way:
   a false failure, never a false pass. That's why I didn't stop: `src/` needn't change for
   correctness. A later change could read a trailing `/**` with nothing before it as covering
   everything. I pinned the base's answer with a comment.
2. **`***/*.env`: gitignore(5) and git disagree.** gitignore(5) says: "Other consecutive asterisks
   are considered regular asterisks and will match according to the previous rules." Read that
   way, `***/*.env` is bound to one folder and doesn't cover, which matches `_covers`'s False. git
   2.54.0 ignores every probe, including `x.env` at the root, so git's wildmatch treats `***/` as a
   leading `**/`. Here too the error leans the safe way. I pinned the base's answer with a comment.
3. **Follow-up 7 (git's quadratic matching on a long `**/` rule).** I didn't run git on a long
   rule and saw nothing new. The new test calls `_covers` without git.
4. **Local `main` is stale.** In this worktree, `main` is behind `origin/main`, so
   `git diff main -- src` shows many unrelated files. I compared against `c888d76` and
   `origin/main` instead.
5. **An intermittent record test.** One full `make check` run, on the tree after my comment reword,
   failed one test that isn't a growth test:
   `tests/record/test_rule_29.py::test_rule_29_a_record_from_before_members_comes_through_their_migration_whole`.
   The log shows `answer=<Answer.COULDNT_CHECK: "couldn't check">, reason="the copy can't be read:
   OperationalError"` from the check `the migrations keep the record`, and pytest's summary gave
   no more detail. This change touches no record or migration code, and the test passed in every
   other full run. I ran `tests/record/test_rule_29.py` alone 3 times without an edit (`50 passed`
   each), and the next full `make check` passed. I didn't find the cause. One possibility is load
   on the shared local Postgres server from other workers. HQ might want to watch this test for
   flakiness.

## Rules followed

| Rule | How this change meets it |
|---|---|
| 5 | Doesn't apply: a test change moves no work between stages. |
| 6 | Doesn't apply to a test of a check; no stage's record changes. |
| 21 | Doesn't apply: no stage, time limit, or retry is touched. The new test runs no subprocess and repeats safely. |
| 30 | The check reads `.gitignore` text from the tree, which is outside input. The new cases pin how `_covers` reads unusual rule text, including rules it reads as narrower than they are. |
| 9 | The test pins `_covers`'s current answers, so a later change that alters them fails at Verify instead of shipping a silent change. Both mutations turned new cases red. |
| 10 | Doesn't apply: no acceptance path changes. |
| 16 | Doesn't apply: no step is done by hand. |
| 27 | Doesn't apply: no release or fingerprint changes. |
| 34 | The check Verify runs is unchanged (`src/` untouched); only its test grows. |
| 11 | Doesn't apply: nothing is recorded. |
| 28 | Doesn't apply: no record rows are touched. |
| 12 | Doesn't apply: no client secrets are touched. |
| 23 | No secret appears anywhere in the change. The rule texts are glob patterns, not secrets. |
| 35 | Doesn't apply: no lane or stop switch is touched. |

## Build qualities

| Quality | How this change meets it |
|---|---|
| 1. Every fact has one home | `IGNORE_FILE` replaces the literal passed to readers, and the pattern comes from `SECRET_FILES`. |
| 2. "Couldn't check" isn't "fine" | The check's three answers are unchanged. The test pins a reader's answer and adds no new path to "passed". |
| 3. One part, one job | One parametrized test, small enough to read in one sitting. |
| 4. A stated contract, checked | `_covers`'s docstring is its contract. The cases check it, and the two that understate gitignore(5) are marked. |
| 5. Tests prove behavior, and they run | The 13 cases run in `make check`, and the mutations show they fail when the strip changes. |
| 6. Nothing dead stays | The redundant `root_file` local is removed. |
| 7. A document says what the code does | The new comments say why the readers are called directly and which answers understate git. |
| 8. A standard that matters is checked by a machine | The `/**/` strip is now pinned by a test that blocks at Verify. |

## Standards followed

| Standard | How this change meets it |
|---|---|
| Code Brain rule 3 (structured JSON logs to stdout) | Doesn't apply: no logging. |
| Code Brain rule 4 (never silently swallow an exception) | No `try` was added. |
| Code Brain rule 5 (never log secrets) | No logging. |
| `testing-strategy` road / `STANDARDS.md` | Behavior-level assertions with explicit ids, no new suppression comments (`# noqa`, `# type: ignore`), no skip, and no allowlist. |
