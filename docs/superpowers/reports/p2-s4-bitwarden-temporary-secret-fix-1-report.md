Outcome: done

# Report: a rotation's temporary secret, fix round 1 (sds PR #50)

Worker W-411. PR AlobarQuest/sds#50, branch `hq/p2-s4-bitwarden-temporary-secret`, fast-forward on `b64c544`.
`git log b64c544..origin/hq/p2-s4-bitwarden-temporary-secret` was empty after a fetch, so no later commit existed.

The branch is checked out in W-409's worktree, so `git checkout -B` refused it here. I didn't touch that worktree. I worked
on a detached head at `origin/hq/p2-s4-bitwarden-temporary-secret` and pushed `HEAD:hq/p2-s4-bitwarden-temporary-secret`, a
fast-forward push with no force.

## What I built

This round's commits:

- `f00bc1d` Say what a temporary secret's create holds when two run at once, and test the interleaving.
- The commit after it applies `/code-review`'s nits and adds this report.

The changes are the following:

1. **Item 1, the false claim.** `temporary.py`'s module docstring no longer says two creates never both answer created. It
   says a create that answers created names a secret with the temporary key, in SDS's own project, that was the only one with
   that key there in its last list. It says that doesn't rule out a create for the same work and name at the same time writing a
   different value into it, or making a second secret later, and that one create for each work and name at a time is the
   caller's to ensure. (Fix round 2 gave this wording; round 1's also said how the caller ensures it, which isn't settled.) The
   other copies in the PR's diff are fixed too:
   - `src/sds/modules/__init__.py`, the area statement: "A repeated create makes no second secret" became "A create repeated
     after an earlier one ends makes no second secret", followed by a sentence naming the overlapping outcomes and the
     caller's duty.
   - `src/sds/identity_and_secrets/store.py`, `create_temporary`'s docstring: "Repeated, it makes no second one" had the same
     gap, so it now says "Repeated after an earlier create ends" and names the caller's duty.
   - W-409's report: the create summary, the vendor-review paragraph, and concern 1.
2. **Item 2.** `test_two_creates_at_once_never_both_answer_created` is renamed
   `test_a_create_whose_list_after_shows_a_second_secret_couldnt_check`. Its docstring and assertions are unchanged.
3. **Item 3.** `test_a_create_inside_anothers_create_writes_into_its_secret_and_both_answer_created` wraps the fake SDK's
   `create` with `monkeypatch`, so a second whole create runs between the first's create and its list after. It asserts both
   answer created with the same ID, one temporary secret is held, it holds the second create's value, and the calls ran in the
   order `login, list_secrets, create, login, list_secrets, get, update, list_secrets`. It's an ordinary test, not a rule
   test.
4. **Item 4.** W-409's report: concern 1 now lists the three outcomes (both created with one ID; both couldn't check with two
   secrets; one created and a later second secret), and the create summary under "What I built" says what a created answer
   holds. The mutation-table row and the vendor-review paragraph name the renamed test.

No code behaves differently: only docstrings, the area statement, the report, and tests changed.

### The grep, before and after

`grep -n -i "at once\|both answer"` over the PR's files (`git diff --name-only 3e6a9b2...HEAD`).

Before, at `b64c544`:

- `temporary.py:18`: "two creates for one work and name at once never both answer created" (false).
- W-409's report, lines 120 to 123: "Whichever create lands second always sees both, so two creates never both answer created"
  (false).
- `account.py:11`: "Calls at once share one" session. This is about login sessions, not creates, and is unchanged.

After:

- `temporary.py`: no match.
- `modules/__init__.py:49`: "both answer created with one ID, the secret holding whichever value was written last" (true).
- W-409's report: line 123 and 124 describe the first vendor review's repro at `90f292a`, which was true there; lines 126 to
  128 and concern 1 say both creates can answer created (true).
- `test_temporary.py:121`: the new test's docstring (true).
- `account.py:11`: unchanged, as before.

## Tests and checks

- **`make check`** on the final tree with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_411`: `all checks: passed`.
  Lint, format, and types passed (309 Python files). `tests: passed (4787 tests collected, 4786 passed)`. `recorded failures:
  1 failed`, rule 2's (`tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`).
  Areas passed (310 files), words passed (318 files), secrets passed, secret files passed.
- **Collected count:** 4,786 at `b64c544`, 4,787 now: the one new test. `test_temporary.py` holds 102.
- **The two tests alone:** both passed before the prose changed.
- **CI:** see "CI on the new head".
- **`/code-review`** (medium) on `b64c544..f00bc1d`: three nits, no bugs.
  - The docstring stated how Make's piece ensures one create at a time as fact, though Make's piece doesn't exist yet. I
    reworded it as a duty; fix round 2 removed the clause, because how the caller ensures it isn't settled.
  - The new test passes only while the overlap is unprevented, and a later fix would make it fail. I added "This is what
    happens today, not a rule" to its docstring. I didn't mark it xfail: this repository's `CLAUDE.md` forbids skips and marks,
    and the handoff asks for a test that asserts today's behavior. Whoever adds serialization changes this test with it.
  - The mutation-table row led with the old test name. It now leads with the new name and gives the old one as the name when
    the mutation ran. The reviewer also asked for a mutation row for the new test; I added none, since this round changes no
    code and the handoff asks for no mutation run.
- **`vendor-review`:** not run. This is a prose-and-test round, and the handoff says not to.
- **`code-standards risk`:** not run, for the same reason; the handoff names the reviews for this round.

## Files changed

- `src/sds/modules/bitwarden/temporary.py` (module docstring)
- `src/sds/identity_and_secrets/store.py` (`create_temporary`'s docstring)
- `src/sds/modules/__init__.py` (the Bitwarden temporary secrets' "Gives out" lines)
- `tests/modules/bitwarden/test_temporary.py` (one rename, one new test)
- `docs/superpowers/reports/p2-s4-bitwarden-temporary-secret-report.md`
- `docs/superpowers/reports/p2-s4-bitwarden-temporary-secret-fix-1-report.md` (this report)

Nothing of W-410's is touched. `recorded_failures.toml` and `word_exceptions.toml` are unchanged.

## Self-review

- No assertion of an existing test changed. The renamed test keeps its body.
- The new test builds its values at run time and uses only the fake SDK.
- No suppression comments, no logging, and every "Not swallowed" comment is still in place.
- No new glossary word was needed. The words check passed.
- I created `sds_test_hq_w_411` on the local PostgreSQL and left it. Drop it with `dropdb sds_test_hq_w_411`.

## Concerns

1. **The branch was checked out in W-409's worktree,** so I pushed from a detached head instead of the handoff's
   `git checkout -B`. The push was a fast-forward of the named branch, with no force.
2. **The new test pins behavior that a later fix changes.** When Make's piece or the store adds one create for each work and
   name at a time, this test fails and must change with it. Its docstring says so.
3. **The caller's duty isn't built yet.** The docstrings say one create for each work and name at a time is the caller's to
   ensure. How isn't settled, and nothing enforces it yet; W-409's concern 1 names one option, not settled.
4. **No standard covers serializing calls to a vendor with no conditional create,** as W-409 reported.

## Rules followed

- **21 (a retry is always safe):** The docstrings now say what holds: a create repeated after an earlier one ends makes no
  second secret. Overlapping creates aren't a retry, and the docstrings say they're the caller's to keep apart.
- **25 (a module acts only on what its work names):** No change in behavior. The new test shows the overlap acts only on the
  temporary secret for that work and name.
- **30 (everything from outside is checked):** No change in behavior. The docstring keeps the check that the list after shows
  the new secret alone.
- **23 (a secret goes from the store to what uses it):** The new test's values are made at run time, and nothing prints them.
- **12 (an instance holds only its own client's secrets):** No change. The created answer's description names SDS's own
  project.
- **5, 6, 9, 10, 11, 14, 15, 16, 18, 19, 26, 27, 28, 33, 34, 35, 36, 37:** Don't apply. This round changes prose and tests
  only.
- **Build quality 7 (a document says what the code does):** The item this round fixes. Every copy of the false claim in the
  PR's diff now says what the code does, and the caller's duty is stated as a duty, not as something done.
- **Build quality 5 (tests prove behavior, and they run):** The new test drives the interleaving and asserts the call order,
  so it can't pass without the overlap happening.
- **Build quality 1 (one home):** The new test reuses `_temporary_secrets`, `_sent`, and the fake SDK.
- **Build qualities 2, 3, 4, 6, 8:** No change in behavior, nothing dead added, no new standard.

## Standards followed

- **Code Brain 4 (never swallow an exception silently):** No catch changed; every "Not swallowed" comment stays.
- **Code Brain 5 (never log secrets):** Nothing logs.
- **Code Brain 3 (structured JSON logs):** No logging added.
- **Infra Brain 591, 592, 593 (no Bitwarden token in a tracked file, in history, or inline):** Test values are made at run
  time; the secrets check passed over the branch's history.
- **Infra Brain 595 (reference secrets by stable ID):** No change; the new test's secret is reached by the ID the create gave.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** `make check` passes, with the test in the area's test
  directory and no skips or marks.

## CI on the new head

The `Check` run on PR #50 for `08033be` (run 47253749358) succeeded. Its log shows `tests: passed (4843 tests collected,
4842 passed`, `recorded failures: 1 failed` (rule 2's, `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`),
`words: passed (328 files)`, and `all checks: passed`.

The count is 4,843, not the handoff's 4,787, because CI checks the PR merged into `main` (`f3a3db2`, merging `08033be` into
`753a097`). `main` gained #51 (`753a097`, W-410's Propose work) after the handoff was written, which adds 56 tests. The branch
alone collects 4,787 (local `make check`). I didn't merge `main` into the branch; the handoff asks for a fast-forward with this
round's commits only. The commit that adds this section changes only this report.
