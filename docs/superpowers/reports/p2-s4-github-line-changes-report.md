Outcome: done

# Report: p2-s4-github-line-changes

Worker W-485. Branch `hq/github-line-changes`, from `origin/main` at `e3ebee6`. PR:
https://github.com/AlobarQuest/sds/pull/123 (open, not merged).

## What I built

- **`GitHubReader.lines_changed(base, candidate)`** (`src/sds/modules/github/reader.py`). It takes
  two commits, each checked with `a_commit`, and nothing else. It returns
  `GitHubAnswer[tuple[FileChange, ...]]` with the three `Read` cases, and never not there.
- **`FileChange`** holds a file's `status` (from `FILE_STATUSES`), `path` (`filename`),
  `previous_path` (a rename's `previous_filename`, else None), and `lines`: its patch's lines in
  order.
  - Each hunk header becomes the fixed marker `HUNK` (`"@@"`), without its numbers or section text.
  - Every other line keeps its text whole, first character included.
  - Files are sorted by path, then by previous path, so the same reply gives the same answer.
- **One shared helper for the comparison** (build quality 1). `GitHubReader._compared_files` sends
  the one GET to `compare/{base}...{candidate}` with `FIRST_PAGE`. It owns the three couldn't-check
  cases: not built on its base (`_ancestry`), not the first page, and `FILE_LIMIT` files or more.
  `files_changed` and `lines_changed` both call it. `files_changed`'s tests are unchanged and pass.
- **One home for a listed file's names.** `_named` reads `filename`, `status`, and a rename's
  `previous_filename`. `_paths` (the files read) and `_file_change` (the lines read) both use it.
- **Couldn't check for the lines read.** Each reason names no path and no line:
  - A file without `patch`, whatever its status or counts: "GitHub's comparison leaves out a
    file's changes".
  - A `patch` that isn't text, or is empty: "GitHub's patch isn't text" (through `replies.text`).
  - A patch whose first line isn't a hunk header.
  - A hunk header that doesn't match `@@ -a[,b] +c[,d] @@`.
  - A line whose first character isn't `+`, `-`, a space, or `\`. This includes an empty line,
    such as the one a trailing newline leaves.
  - An unknown status, or a rename without `previous_filename`, through `_named`.
- **`identical` gives the answer with no files** (`()`).
- **The Modules area's statement** (`src/sds/modules/__init__.py`) gains one clause on this read,
  in the "Gives out" sentence for GitHub reads.

### The stop point, answered

Adding a public read fails `test_rule_25_the_reader_has_its_reads_and_no_other_method`, which pins
the reader's public methods to `READS`. I stopped and asked
(`p2-s4-github-line-changes-question-answered.md`). HQ answered yes to three test-file edits, and I
made those three and no others:

1. `tests/modules/github/test_rule_25.py`: `"lines_changed"` added to `READS`.
2. `tests/modules/github/test_rule_25.py`:
   `test_rule_25_every_request_is_a_get_with_no_body_on_the_one_repository` also calls
   `reader.lines_changed(...)`.
3. `tests/modules/github/test_rule_23.py`: `every_read` also calls `reader.lines_changed(...)`.

No assertion changed. `test_rule_30.py`'s list is unchanged. The new read's 404, 5xx, and not-JSON
cases are in `tests/modules/github/test_lines_changed.py`.

### Small choices I made

- I named the read `lines_changed`, its type `FileChange`, and the marker `HUNK`. HQ accepted the
  first two names.
- A patch has to start with a hunk header, and a hunk header has to match the unified-diff form.
  Without that check, a malformed header would read as the marker (rule 30).
- The patch is split on `\n` only, so a `\r` inside a line stays part of that line's text.
- An empty patch line is couldn't check, because it has no first character. If GitHub ever sent a
  patch ending in `\n`, the read would be couldn't check, not a wrong answer. GitHub's documented
  examples don't end in one.
- Each answer is sorted by path and then by previous path, so two renames to one path can't swap.

## Tests and checks run

Tests were written first. `tests/modules/github/test_lines_changed.py` failed to collect (no
`FileChange`, no `HUNK`) before the code was written.

`tests/modules/github/test_lines_changed.py` has 36 tests. It covers each case the handoff lists:

- The answer:
  - A modified file whose two hunks have different numbers and section text, giving the same
    marker.
  - An added file, a removed file, and a rename with its old path.
  - A `\ No newline at end of file` line.
  - `identical` with no files.
  - Files sorted by path whatever GitHub's order.
  - A list one short of `FILE_LIMIT`.
- Couldn't check:
  - A file without `patch`: one binary-shaped, and one modified with counts above 0.
  - A patch that isn't text, and an empty patch.
  - A line with an unknown first character, and an empty last line.
  - No hunk header first, and a hunk header of the wrong form.
  - An unknown status, and a rename without `previous_filename`.
  - Through the shared helper: behind, diverged, a second page, and exactly `FILE_LIMIT` files.
  - A 404, a 502, and a body that isn't JSON.
- No path and no patch line in any reason: a distinctive path and a distinctive line, asserted
  absent across seven shapes.
- One GET only, to the comparison's path with `FIRST_PAGE`, on GitHub's API host, through the
  permit.
- Two reads of two bases whose patches differ only in hunk numbers give equal answers.
- A commit of the wrong shape sends nothing.

### Mutations

I ran these in a throwaway copy, `/tmp/w485-mut.CUkI`. The sandbox denied `rm -rf`, so the copy is
still there; it's safe to delete. Each mutation failed named tests:

| Mutation | Failed tests (`tests/modules/github/`) |
|---|---|
| Keep a hunk header's numbers (`return line`, not `HUNK`) | `test_lines_changed.py::test_a_modified_files_lines_are_given_in_order_each_hunk_header_as_one_marker`, `::test_two_bases_whose_patches_differ_only_in_hunk_numbers_give_equal_answers`, and 2 more |
| Give a file without `patch` as no lines | `test_lines_changed.py::test_a_file_without_a_patch_is_couldnt_check[a binary file]`, `[a modified file with counts]`, and 1 more |
| Accept `FILE_LIMIT` files (`>` for `>=`) | `test_lines_changed.py::test_a_list_at_githubs_limit_may_leave_files_out_so_is_couldnt_check`, `test_files_changed.py::test_a_list_at_githubs_limit_may_leave_files_out_so_is_couldnt_check[0]` |
| Don't sort | `test_lines_changed.py::test_files_are_given_sorted_by_path_whatever_githubs_order`, and 1 more |
| Accept any first character | `test_lines_changed.py::test_a_file_of_the_wrong_shape_is_couldnt_check[a line with an unknown first character]`, and 2 more |

The third mutation failed both reads' tests, which shows the shared helper is one home.

### `make check`

I ran it locally, with `SDS_TEST_DATABASE` set to my own database, `sds_test_hq_w_485`, on the
local PostgreSQL. It ended `all checks: passed`:

- lint, format, and types passed (703 Python files).
- `tests: passed (9251 tests collected, 9251 passed)`.
- `recorded failures: 0 failed`.
- `areas: passed (704 files of code)` and `words: passed (712 files)`.
- `secrets`, `secret files`, and `pins` passed.

The collected-test count was 9,215 at `e3ebee6` and is 9,251 after the change (+36, all in
`test_lines_changed.py`). The two calls added to rule tests are inside existing tests.

The first full run hit my tool's 10-minute background limit and was stopped mid-tests. Nothing
else ran from it. I reran it with a longer limit, and that run is the one reported here.

In CI, run 48378846376 on commit `3e29fe1`, `make check` ended `all checks: passed`:

- `tests: passed (9251 tests collected, 9251 passed)`.
- `recorded failures: 0 failed`.
- `areas` and `words` passed, and `secrets: passed (852 files, and 1624 versions of files and 153
  commits)`.
- The tests check took 6 minutes 39 seconds (`types` ended at 18:51:55Z, and `tests` reported at
  18:58:35Z). The whole `make check` step took 6 minutes 56 seconds.

This report's own commit triggers one more CI run.

### Reviews

- `code-standards risk`: `normal`, so `vendor-review` wasn't required or run.
- `/code-review` (medium, `origin/main...HEAD`) gave four findings. I changed nothing:
  1. "A pure rename, a mode-only change, or an empty added file has no `patch`, so couldn't check
     loses the whole read." HQ's choice 4 requires this: couldn't check "whatever its status or
     counts". The concerns section carries the cost.
  2. "A `copied` file's `previous_filename` is dropped." HQ's choice 3 keeps a rename's old path,
     "as `_paths` already requires". `files_changed` already behaves this way.
  3. "An empty line is couldn't check." This is intended (rule 30), and listed under the small
     choices.
  4. "The question file is committed and stale." This repository commits answered questions
     (17 on `main`). This report records the answer and its outcome.

## Files changed

- `src/sds/modules/github/reader.py`
- `src/sds/modules/__init__.py` (one clause)
- `tests/modules/github/test_lines_changed.py` (new)
- `tests/modules/github/test_rule_23.py` (one call, as HQ answered)
- `tests/modules/github/test_rule_25.py` (one name and one call, as HQ answered)
- `docs/superpowers/reports/p2-s4-github-line-changes-question-answered.md` (HQ's answered
  question)
- This report

## Self-review

- The diff stays inside the files the handoff lists, plus the three test edits HQ approved. I added
  no dependency and no entry kind, migration, `StepKind`, or setting.
- `files_changed` behaves exactly as before. Its file is untouched and its 39 tests pass.
- Every reason is a fixed phrase or a count. The test asserts that the distinctive path, the
  distinctive line, and their shared `zz` text are absent.

## Concerns

- **A no-patch file voids the whole read.** GitHub omits `patch` for a pure rename, a mode-only
  change, and an empty added or removed file. Each of these makes `lines_changed` couldn't check
  for the whole candidate, as choice 4 requires. When the later comparison piece uses this read,
  any rebuilt round that has a pure rename goes to the client again. That's safe (rules 7 and 10)
  but may come up often. The later piece may want to weigh a rule for zero-count files.
- **A copy's source is dropped.** `previous_filename` is read only for `renamed`, so a `copied`
  file gives `previous_path=None`. A copy with no edits from its source has no patch anyway.
- **The throwaway copy remains.** `/tmp/w485-mut.CUkI` couldn't be deleted (the sandbox denied
  `rm -rf`). It holds only copies of this worktree's source and tests.
- The test database `sds_test_hq_w_485` remains on the local PostgreSQL, as earlier workers' do.

## Rules followed

- **5** (The flow runs one way): it's a read only, and returns nothing to Decide.
- **6** (Every stage is accounted for): doesn't apply. It's a module read that adds no stage
  entry.
- **21** (Work never waits silently; a retry is safe): it's one GET with the reader's timeout
  through the outbound guard, so a failure is couldn't check. It sends no write, so repeating it
  does no harm.
- **25** (A module acts only on what its piece of work names): it takes only two commits, sends one
  GET to its one repository's comparison through the permit, and deletes nothing. Rule 25's read
  set and every-request test now cover it.
- **30** (Everything from outside SDS is checked before it's used): every field is checked. A
  status, line start, or hunk header outside GitHub's documented form is couldn't check, never a
  default. A missing patch is couldn't check, not "no lines".
- **9** (A change that breaks the app never rolled out): doesn't apply directly. The read is
  input to a later sameness check, and it never says "same" wrongly: a missing patch is couldn't
  check.
- **10** (Two acceptances): the read feeds the later decision on whether the client must be asked
  again. A wrong "same" would skip the client's acceptance, so every doubtful case is couldn't
  check.
- **16** (SDS checks a step done by hand): doesn't apply. No step is done by hand.
- **27** (Release puts live the exact candidate Verify checked): doesn't apply. It reads by commit
  and changes nothing.
- **34** (Make can't change what Verify checks): doesn't apply. Make isn't touched.
- **36** (A rolled-back change is held): doesn't apply.
- **11** (The record names who acted): doesn't apply. No record entry.
- **28** (SDS only adds to the record): doesn't apply. No record access.
- **12** (An instance holds only its own client's secrets): the reader holds only the token its
  caller gives for its one repository.
- **18** (No instance holds the full hosting credential): doesn't apply. No hosting credential.
- **23** (A secret never appears on a command line, in a log, or in the record): the token goes
  only in the Authorization header. `_answer` scrubs it from every reason. Rule 23's `every_read`
  covers the new read.
- **35** (The Warden's stop outranks everything): doesn't apply. It's a read inside the module.

## Build qualities

1. **Every fact has one home:** `_compared_files` holds the comparison and its couldn't-check
   cases for both reads. `_named` holds a listed file's names, and the constants hold the marker,
   header form, and line starts.
2. **"Couldn't check" is never "fine":** every doubtful reply is `Read.COULDNT_CHECK` with a reason.
3. **One part does one job:** the read, the helper, `_named`, `_file_change`, and `_line` are each
   a few lines.
4. **Parts talk through a stated contract:** `GitHubAnswer` and the frozen `FileChange`, checked by
   the tests.
5. **Tests prove behavior, and they run:** 36 tests, five mutations each caught, and
   `make check` passed.
6. **Nothing dead stays:** `files_changed`'s inline checks moved to the helper, and nothing is left
   behind.
7. **A document says what the code does:** the module docstring, the method's docstring, and the
   Modules area's statement describe the read.
8. **A standard that matters is checked by a machine:** doesn't apply. No standard's check is
   added.

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** `CouldntCheck` is raised and turned into
  the third answer by `_answer`, which already carries its inline reason. No new `except` is added.
- **Code Brain 5 (never log secrets):** nothing is logged. Reasons hold no token, path, or patch
  line, and the tests assert that.
- **Code Brain 3 (structured JSON logs):** doesn't apply. No logging is added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff lint and format and the
  type check pass. `make check` is the gate. Behavior tests use the fake transport under the real
  outbound guard, and the mutations show they bite.
