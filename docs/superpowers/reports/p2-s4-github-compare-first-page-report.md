Outcome: done

# Report: the files-changed read asks GitHub for the comparison's first page

Worker W-427. Branch `hq/p2-s4-github-compare-first-page`, PR https://github.com/AlobarQuest/sds/pull/66 (not merged).
Branched from `origin/main` at `8a35448`; `origin/main` was still `8a35448` at the final push, so the merge brought nothing.

## What I built

- `src/sds/modules/github/reader.py`:
  - `FIRST_PAGE = (("page", "1"), ("per_page", "1"))`, declared once beside `FILE_LIMIT`. Its comment quotes the reference's
    sentence, "the list of changed files is only shown on the first page of results", and names the URL
    (https://docs.github.com/en/rest/commits/commits#compare-two-commits).
  - `files_changed` sends its one GET with `FIRST_PAGE` through `_get`'s existing query argument.
  - After the ancestry check, `replies.items(body, "commits")` must be a list of at most one commit. More than one gives
    couldn't check with "GitHub's comparison didn't come back as its first page". A missing `commits` gives "GitHub's reply has no
    commits", and a non-list `commits` gives "GitHub's commits isn't a list" (the existing helper's reasons). No reason names a path.
  - The docstring reads "`base` has to be `candidate` or an ancestor of it", and ends with one sentence saying the read asks
    for the first page, the only page GitHub documents as listing the whole comparison's files.
  - Unchanged: the ancestry check, the 300-file couldn't check, the statuses, the scrubbed reasons, and `is_ancestor`'s
    unpaged call.
- No `replies.py` helper was needed.

## Tests and checks run

The tests came first. They failed (23 failed) against the old reader, then passed after the change.

- `tests/modules/github/test_files_changed.py`:
  - `test_the_read_sends_one_get_for_the_comparisons_first_page_through_the_permit`: one GET, no body, the comparison's
    path on GitHub's API host, and a query of exactly `page=1` and `per_page=1` (compared as a sorted list of pairs, so a
    repeated or extra parameter fails it). It's also asserted that the answer is the answer, so the GET went through the permit.
  - `test_a_reply_that_isnt_the_first_page_is_couldnt_check`, three cases (two commits, no `commits`, a `commits` that
    isn't a list): each couldn't check, no value, the exact reason, and no path in it.
  - `test_a_comparison_with_no_commits_is_a_first_page`: an identical comparison with an empty `commits` list gives an
    empty set.
  - `test_is_ancestor_reads_no_files_so_asks_for_no_page`: `is_ancestor` still sends no query.
- `make check` with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_427`, on `6a6bd09`: lint, format, types,
  tests, areas, words, secrets, and secret files passed; `recorded failures: 0 failed`; `all checks: passed`.
- Collected tests: **5395 before** (`main` at `8a35448`, counted with `pytest --collect-only` on a `git archive` copy in a
  new `/tmp` directory, since removed) and **5400 after**. `test_files_changed.py` went from 34 to 39.
- Mutations, each run against `tests/modules/github` and then reverted:
  - Drop `page=1` from `FIRST_PAGE`: 23 tests fail (every route the fake answers carries `page=1`, and the query test).
  - Accept two commits (`> 2` in place of `> 1`): 1 test fails (the two-commit case).
  - Remove the commits check: 3 tests fail (the two-commit, no-commits, and not-a-list cases).
- `code-standards risk --repo .`: `normal`, so no `vendor-review`.
- `/code-review` (medium) on `origin/main...HEAD`: three nits, none changed. See the self-review.
- CI on PR #66: given in the "CI on PR #66" section at the end of this report.

## Departures

I asked HQ (`p2-s4-github-compare-first-page-question.md`, answered) because the stop points list an existing test whose
assertion changes. HQ answered "keep it as on the PR" and recorded a scope amendment covering the following three changes
to `test_the_read_sends_one_get_to_the_comparison_through_the_permit`:

1. **Its URL and query assertions changed.** `sent.url == f"https://{API_HOST}{made.REPO}/compare/{BASE}...{CANDIDATE}"`
   and `sent.query == {}` became `sent.path == f"{made.REPO}/{COMPARISON}"`, `urlsplit(sent.url).netloc == API_HOST`, and
   a sorted query of exactly `[("page", "1"), ("per_page", "1")]`. The handoff's first listed test replaces them.
2. **It's renamed** `test_the_read_sends_one_get_for_the_comparisons_first_page_through_the_permit`.
3. **It gained an assertion:** `reader.files_changed(BASE, CANDIDATE).answer is Read.THE_ANSWER`.

Its other assertions (one send, `GET`, no body) are unchanged. No other existing assertion changed.

## Files changed

- `src/sds/modules/github/reader.py`
- `tests/modules/github/conftest.py`: `Made.comparison` takes an optional `commits`, stored as given (so a test can give a
  `commits` that isn't a list). A fixture change; no assertion changed.
- `tests/modules/github/test_files_changed.py`

Fixtures changed (fake replies gaining `commits`, and routes gaining the first page's query):

- The `compare` fixture: its reply carries `commits=[{"sha": CANDIDATE}]` by default, and its route is answered only for
  `page=1&per_page=1`.
- `test_a_listed_file_of_the_wrong_shape_is_couldnt_check`: its body carries the same one commit, and its route the
  first page's query.
- `test_a_reply_that_cant_be_read_is_couldnt_check`: its route carries the first page's query (otherwise the fake's own
  404 would have answered the 502 and not-JSON cases).

## Self-review

- One existing test's assertions changed, under HQ's scope amendment; see "Departures".
- The `/code-review` nits:
  1. The reason "didn't come back as its first page" fires when GitHub returns more commits than `per_page=1`, which is
     a sign the reply doesn't match the request, not proof it's a later page. The reason text is HQ's choice 3, verbatim.
  2. A missing `commits` is now couldn't check where it used to be read. That's HQ's choice 3 (rule 30).
  3. Whether `per_page=1` also limits `files`: GitHub's reference says paging applies to the commits, and that the file
     list on the first page covers the whole comparison (up to 300 files). HQ's choice 1 rests on that. The tests use the
     fake, so only a call to GitHub itself could confirm it; this piece uses no network.
- The `commits` check sits after the ancestry check, so a comparison that isn't built on its base keeps its existing reason.
- The reply's commit entries aren't inspected, only counted: the read uses none of them.

## Concerns

- I used my own test database, `sds_test_hq_w_427`, and dropped it at the end.
- During the mutation runs I kept a backup of `reader.py` as a single file, `/tmp/w427-reader.bak`, not in a new `/tmp`
  directory. It's deleted.
- No standard or rule disagreed with the repository's code or `CLAUDE.md`.

## Rules followed

- **5** (the flow runs one way): the read only reads; nothing it does sends work back. Not otherwise touched.
- **6** (every stage is accounted for): not touched; the read isn't called from Verify yet (left out, on purpose).
- **21** (work never waits silently; a retry is safe): the read is one GET with the outbound guard's timeout; a second
  run sends the same GET and changes nothing.
- **25** (a module acts only on what its work names): the GET goes to the one repository's comparison of the two commits
  the caller gave, through the permit; the only change is two fixed query parameters. The rule 25 tests still pass.
- **30** (what arrives from outside is checked): the reply's `commits` is checked as a list of at most one before the files
  are used; anything else is couldn't check. The existing checks on status, merge base, and files stay.
- **9** (a change that breaks the app never rolled out): not touched by this read.
- **10** (two acceptances): not touched.
- **16** (SDS checks a step done by hand): not touched.
- **27** (Release puts live the exact candidate Verify checked): not touched; the read names the candidate by its commit.
- **34** (Make can't change what Verify checks): the query is a constant in the module, not an input.
- **11** (the record names who acted): no record entry is written by this read.
- **28** (SDS only adds to the record): no record write.
- **12** (an instance holds only its own client's secrets): the reader takes one repository's token; unchanged.
- **23** (a secret goes from the store to what uses it): the token stays in the Authorization header only; the query holds
  no secret; the rule 23 tests still pass.
- **35** (the Warden's stop outranks everything): not touched.

## Build qualities

1. **One home for each fact:** the first page's query is declared once, as `FIRST_PAGE`, beside `FILE_LIMIT`.
2. **Couldn't check is never fine:** a reply that contradicts the request is couldn't check, never a file set.
3. **One part does one job:** `files_changed` gains two lines; no new part.
4. **Parts talk through a stated contract:** the reply's shape is checked through the existing `replies` helpers.
5. **Tests prove behavior, and they run:** the new tests fail against the old reader, and three mutations each fail a test.
6. **Nothing dead stays:** nothing added is unused.
7. **A document says what the code does:** the docstring and the constant's comment say what the read asks for and why.
8. **A standard that matters is checked by a machine:** `make check` ran all checks, including words and secrets.

## Standards followed

- **Code Brain 4** (never silently swallow an exception): no new `except`. The new couldn't check is raised as
  `CouldntCheck`, which `_answer` turns into the third answer, as its inline comment says.
- **Code Brain 5** (never log secrets): nothing is logged; no reason holds the token or a path, and the tests assert no path.
- **Code Brain 3** (structured JSON logs): not applicable; no logging added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format pass, types pass, `make check` is the
  gate, and the tests were written first with mutations shown.
- Infra Brain: no infrastructure touched.

## CI on PR #66

- Run 47378111861 on `42eeb61` (the code, the tests, and this report before this section): `make check` succeeded.
  `tests: passed (5400 tests collected, 5400 passed)`, `recorded failures: 0 failed`, words and secrets passed, and
  `all checks: passed`.
- The tests check took about 6 minutes 23 seconds (from `types: passed` at 16:38:31 UTC to `tests: passed` at 16:44:55 UTC),
  under the 15-minute revisit line. The whole job took 7 minutes 4 seconds.
- The commit after `42eeb61` adds only this section.
