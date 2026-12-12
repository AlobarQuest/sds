Outcome: done

# Report: p2-s4-ignore-line-bound

Branch `hq/p2-s4-ignore-line-bound`, PR AlobarQuest/sds#177 (not merged). Commits:
- `efc3f12`: the first bound, as the handoff described it.
- `348f59d`: HQ's answer, option B and bytes.
- `763bffb`: read only regular files, from the vendor review.

Main hadn't moved, so merging `origin/main` brought nothing new.

## What I changed

- **The bound.** `LONGEST_LINE_BYTES = 10_000` sits in `src/sds/checks/secret_files_check.py`, beside the check's other values. Its comment gives sds #88's numbers: git's matching grows with the square of a line of many `**/`, at 1.1 s for 20,003 bytes, 26.5 s for 100,004, and a crash past about 200,000. Following HQ's answer, it counts bytes, because git's cost follows bytes, and the unchecked text says bytes.
- **Bound before any git call that reads rules.** The question (`p2-s4-ignore-line-bound-question.md`) showed the gap: `git ls-files --exclude-standard`, which lists the ignore files, matches the long line too (2.4 s per call at 60,005 bytes). `check_secret_files_ignored` now:
  1. confirms the repository;
  2. lists every `.gitignore` in the index or the tree with `git ls-files --cached --others -z -- :(glob)**/.gitignore` (`_every_ignore_file`), without the excludes, so git reads no rule;
  3. reads each listed file once, as bytes (`_read`);
  4. if any line of any file is longer than the bound, returns `Found` with one unchecked entry per such line, `<file> line <n> is longer than 10000 bytes, so git wasn't asked`. No `--exclude-standard` listing and no `check-ignore` runs, and the answer is couldn't check;
  5. otherwise runs today's `_ignore_files` and `_rules`, and takes each file's text from what it has already read.
- **Shared listing.** `_ignore_files` and `_every_ignore_file` share `_listed`. Its `ls-files` arguments and name filter are the ones `_ignore_files` used before.
- **Regular files only** (from the vendor review). `_read` reads a file only if `stat` says it's a regular file; otherwise its reason is `it isn't a regular file`. The listing without excludes reaches untracked `.gitignore` files inside ignored folders. One linking to a FIFO held the check without end, outside git's time limit. I reproduced that, and with the fix the reproduction passes in 0.03 s.
- **Race case.** A file that `_ignore_files` lists but the first listing didn't is reported as `can't be read: it appeared after the bound was checked`, never read unbounded. Only a file created between the two calls can do that.
- **Docstring.** The module docstring now says the files are read, and the bound applied, before git is asked anything that reads their rules.
- **Measured.** On the measured case, a `.gitignore` with a line of `'**/' * 20000 + '*.env'` (60,005 bytes), the whole check now answers couldn't check in 0.006 s. Before, git's two listing calls alone took about 5 s.

## The cases moved

All five `LONG_LINES` shapes are over 10,000 bytes:
- `![…`: 20,001 bytes
- `![\]…`: 60,001 bytes
- `![[:…`: 60,001 bytes
- `!a␣…a`: 200,003 bytes
- `*[…`: 20,001 bytes

So every case of `test_a_long_line_is_passed` moved to `test_a_line_longer_than_the_bound_is_couldnt_check_and_named[shape0-4]`, with the same shapes at full length. That test asserts couldn't check and the exact reason. None stayed at "passed" at its old length, because none is at or under the bound. To keep each shape's passed coverage, `test_a_line_as_long_as_the_bound_is_passed[shape0-4]` cuts each shape to exactly 10,000 bytes, keeping its tail, and asserts passed.

The timing tests that use `LONG_LINES` (`test_a_lines_readers_take_time_that_grows_with_its_length`) call `_negations` directly, without git. They're unchanged.

## New tests (`tests/checks/test_secret_files_check.py`)

The file had 124 tests at `c31e49d` and has 138 now. The 5 old long-line cases moved, and 19 tests are new, so the file gains 14:
- `test_a_line_as_long_as_the_bound_is_passed[shape0-4]` (5)
- `test_a_line_of_multibyte_characters_as_long_as_the_bound_is_passed`: 5,000 × `é`, which is 10,000 bytes
- `test_a_line_longer_than_the_bound_is_couldnt_check_and_named[shape0-4]` (5, moved)
- `test_one_byte_over_the_bound_is_couldnt_check_and_doesnt_quote_the_line`: its exact-reason assertion proves no text is quoted
- `test_a_line_under_the_bound_in_characters_but_over_it_in_bytes_is_couldnt_check`: 5,001 × `é`
- `test_over_the_bound_git_reads_no_rule`: records every git call through the git seam (`sds.checks.git.subprocess.run`). The only `ls-files` or `check-ignore` call is `ls-files --cached --others -z -- :(glob)**/.gitignore`.
- `test_under_the_bound_git_is_asked_as_before`: through the same seam, two `--exclude-standard` listings and one `check-ignore`, and the answer is passed
- `test_a_long_line_in_a_second_gitignore_is_couldnt_check`
- `test_a_long_line_in_a_gitignore_inside_an_ignored_folder_is_couldnt_check`: this documents the superset cost
- `test_a_gitignore_that_isnt_a_regular_file_is_couldnt_check_and_not_read`: a symlink to `/dev/null`. It ends even when the guard is broken, so a regression can't hang the suite.
- `test_a_gitignore_that_isnt_a_regular_file_inside_an_ignored_folder_is_passed`

"No answer changes for a tree with no line over the bound" is shown by every existing test still passing with its assertion unchanged, by `test_under_the_bound_git_is_asked_as_before`, and by the at-the-bound tests. That includes the negation, nested, ignored-folder, unmerged, unreadable, deleted, and timeout tests.

No existing assertion changed. The only removed test is `test_a_long_line_is_passed`, whose cases moved as described above.

## Mutations (the guard proved)

Each mutation was made in the worktree, the file was run, and the code was restored. After restoring, all 138 pass.

1. **Bound removed** (`if len(line) > LONGEST_LINE_BYTES` → `if False`): 10 failed. These were the five over-the-bound shapes, one byte over, the multibyte over, git reads no rule, the second file, and the ignored folder.
2. **Bound counts characters** (`len(line.decode())`): 1 failed, `test_a_line_under_the_bound_in_characters_but_over_it_in_bytes_is_couldnt_check`.
3. **`_ignore_files` (with `--exclude-standard`) run before the bound:** 2 failed, `test_over_the_bound_git_reads_no_rule` and `test_under_the_bound_git_is_asked_as_before`.
4. **Regular-file guard removed:** 1 failed, `test_a_gitignore_that_isnt_a_regular_file_is_couldnt_check_and_not_read`.

On the first design (`efc3f12`), removing the bound failed 8 tests. Keeping the entry but still calling `check-ignore` failed the no-git-call test.

## Tests and checks run

- **`uv run pytest tests/checks/test_secret_files_check.py`:** 138 passed.
- **`make check` locally** on `763bffb`, with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_534` (created with `createdb`). It ended with `all checks: failed: tests`:
  - Passed: lint, format, types, areas, words, secrets, secret files, pins, exception text.
  - `tests: failed (12360 tests collected, 11316 passed …)`.
  - The failures are the tests that need the record's test database. This machine's `pg_hba.conf` trusts only `devon` over TCP, and needs a password for any other role. The fixture in `tests/record/conftest.py` creates owner roles without one, so each connection fails with `fe_sendauth: no password supplied`.
  - That's the environment, not this change: no failing test touches this check, and `test_secret_files_check.py` passed all 138.
  - Collected count: 12,360 = the base 12,346 + 14, the new tests above.
- **CI on #177** (run 48943525187, on `763bffb`): `tests: passed (12360 tests collected, 12360 passed …)` and `all checks: passed`. Main's count was 12,346 (CI on sds #176). The difference is the 14 tests named below.
- **`code-standards risk`:** `high-risk`, because the paths contain "secret". So I ran both reviews below.
- **`/code-review`** (medium) on the first design found three things:
  - The `ls-files --exclude-standard` gap (important). That led to the question, and HQ chose option B.
  - The excludes outside the tree aren't bounded (pre-existing). HQ said to leave them.
  - Characters versus bytes (nit). HQ chose bytes.
- **`vendor-review`** on `348f59d`, in `~/.cache/code-standards/review/vendor-review-v2xhttlz`. Seats: Claude ok, Codex ok, agy off by configuration. Kept findings:
  - **Codex (high):** `.gitignore` symlinks that git would skip are followed. I reproduced it: `repro/test_fifo.py`, a `build/.gitignore` symlink to a FIFO inside the ignored `build/`, hung until `timeout 20` killed it, exit 143. Fixed in `763bffb`; the same reproduction now gives `1 passed in 0.03s`.
  - **Claude (low, cited, not reproduced):** a file is read whole before the bound. The regular-file guard covers the device case. A very large regular file is still read whole, as it was before this change; see the concerns.
  - Dropped: none.

## Files changed

- `src/sds/checks/secret_files_check.py`
- `tests/checks/test_secret_files_check.py`
- `docs/superpowers/reports/p2-s4-ignore-line-bound-report.md` (this report)

## Self-review

- **One home.** The bound is one constant. Both the unchecked text and the tests read it from there.
- **No double read.** Each file is read once. The second listing only selects texts that were already read.
- **Output order.** The order of problems is unchanged: coverage first, then negations, by file.
- **When the bound trips**, the check returns only the over-bound entries, with no negation findings. Without `_ignore_files`, it can't know which files git reads, so it can't name negations truthfully. The answer is couldn't check either way.
- **`_read` returns `bytes | str`**, the text or why it can't be read. That keeps the superset's unreadable files (inside ignored folders) out of the answer unless git reads them.
- **One small reason change.** `_read` falls back to `str(error)` when an `OSError` has no `strerror`, where the old code printed `None`. That only affects an `OSError` with no `strerror`; no existing test covers it.

## Concerns

1. **A disagreement with the handoff's own spec.** The handoff placed the bound before `_rules` only. Its own measurement (sds #88) applies to the `ls-files --exclude-standard` listing too. I asked, and HQ chose option B.
2. **The regular-file guard goes beyond the handoff's "nothing else changes"**, within my file.
   - A `.gitignore` that's a symlink to a device in a non-ignored place used to be read. A symlink to `/dev/null` gave passed; one to `/dev/zero` read without end. Both now give couldn't check.
   - That changes the answer for a tree with no long line, in that pathological case only. The change errs toward couldn't check, and git itself doesn't follow a `.gitignore` symlink.
   - A symlink to a regular file is still read, as before. git ignores such a file, so a negation in it is a finding git wouldn't act on. That was already so before this change.
3. **Follow-up, as HQ asked: the superset cost.** `.gitignore` files inside ignored folders, which git never reads (for example under `node_modules/`), are length-checked. One with a line over 10,000 bytes gives couldn't check. `test_a_long_line_in_a_gitignore_inside_an_ignored_folder_is_couldnt_check` records that.
4. **Follow-up, as HQ asked: the unfiltered walk.** The `--others` listing without excludes walks into ignored folders, which the `--exclude-standard` listings skip. A tree with a large ignored folder pays that walk. It's still bounded by git's 120 s limit.
5. **Follow-up: file size.** A very large regular `.gitignore` is read whole into memory before the bound is checked. That was true before this change too. A size cap, or a streaming line check, would close it.
6. **Left out, as the handoff said:** a separate `**/` count, the timeout's value, and sds #90's `/**` and `***/*.env`. I saw nothing new about them.
7. **Local database setup.** The record tests can't run on this machine as set up; see "Tests and checks run". CI is the authority for the full count.
8. **HQ's file in my worktree.** HQ renamed my question file to `p2-s4-ignore-line-bound-question-answered.md`. I left it untracked and didn't commit it.

## Rules followed

| Rule | How |
|---|---|
| 5 | Not touched: a check's answer only. |
| 6 | Not touched: no stage record. |
| 21 | Work no longer waits on git for up to 120 s per call because of one long line, or without end on a FIFO. The check answers in milliseconds. |
| 30 | The member's `.gitignore` files are checked (length, file type) before git uses them. |
| 9 | Not touched: no rollback path. |
| 10 | Applies through Verify's check: the check still gives one of three answers, and never passed for what it didn't examine. |
| 16 | Not touched. |
| 27 | Not touched. |
| 34 | Not touched: no change to what Make can run. |
| 11 | Not touched: no record entry. |
| 28 | Not touched: nothing written to the record. |
| 12 | Not touched: no secrets held. |
| 23 | The unchecked entry names the file and line number, never the line's text, so no member content (possibly a secret) reaches the answer. |
| 35 | Not touched. |

## Build qualities

| Quality | How |
|---|---|
| 1. One home | One constant, `LONGEST_LINE_BYTES`. One listing helper, `_listed`, for both listings. |
| 2. Couldn't check isn't fine | A line over the bound, a non-regular file, or a file that appears late gives couldn't check, never passed. |
| 3. One job, small | `_every_ignore_file`, `_listed`, `_read`, and `_too_long` each do one thing, in a few lines. |
| 4. Stated contract, checked | The check returns `Found`, and `run_check` gives the answer. The tests check the exact reason text through `run_check`. |
| 5. Tests prove behavior, and run | Tests were written first and failed first (import error, then the assertions). The mutations above show each guard is tested. |
| 6. Nothing dead | The old `test_a_long_line_is_passed` was replaced, not left empty. No unused code. |
| 7. A document says what the code does | The module docstring, the constant's comment, and the `_read`, `_listed`, and `_every_ignore_file` docstrings match the code. |
| 8. Checked by a machine | The bound is enforced inside the secret files check, which blocks at Verify. |

## Standards followed

| Standard | How |
|---|---|
| Code Brain rule 3 (structured JSON logs) | No logging added. |
| Code Brain rule 4 (no silent swallow) | The only `try` (`_read`) turns an `OSError` into an unchecked reason that reaches the answer. Nothing is swallowed. |
| Code Brain rule 5 (no secrets in logs) | The unchecked entry never quotes the line. A test asserts the exact reason. |
| `STANDARDS.md` | Small functions, no new suppression comments, and tests through the existing seams: the git seam, and `Path.read_bytes` for the unreadable test. |
| Repository rules (`CLAUDE.md`) | `answer` is compared with `is`. No exception text is matched. The words check passed. No rule-test files were touched. |
