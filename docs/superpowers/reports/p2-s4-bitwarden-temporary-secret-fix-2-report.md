Outcome: done

# Fix round 2: a rotation's temporary secret (sds PR #50)

Worker W-412. Branch `hq/p2-s4-bitwarden-temporary-secret`, fast-forwarded from `9484f7b`. The branch was checked out in
W-409's worktree, so I committed on my own branch from `origin/hq/p2-s4-bitwarden-temporary-secret` and pushed
`HEAD:hq/p2-s4-bitwarden-temporary-secret`, with no force. `git log 9484f7b..origin/hq/p2-s4-bitwarden-temporary-secret`
was empty before each push.

## What I built

This round changes prose only. No code behavior or test changed.

1. **Item 1, how the caller ensures one create at a time.** `temporary.py`'s module docstring ends the sentence at "One create
   for each work and name at a time is the caller's to ensure." The clause naming how Make's piece ensures it is gone. The other
   places in `git diff 753a097...HEAD` that stated how changed too:
   - `p2-s4-bitwarden-temporary-secret-report.md`, the create summary: it says the caller's to ensure, and that how isn't
     settled. Concern 1 keeps the record claim as one option for Make's piece, worded as not settled.
   - `p2-s4-bitwarden-temporary-secret-fix-1-report.md`: item 1, the code-review nit, and concern 3 no longer state how the
     caller ensures it. Item 1 says fix round 2 gave the wording.
   - `src/sds/identity_and_secrets/store.py` and the Bitwarden lines of `src/sds/modules/__init__.py` already ended at "the
     caller's to ensure", so they didn't change.
2. **Item 2, what a created answer holds.** "that was the only one listed with that key when it answered" became "that was the
   only one with that key there in its last list", in the docstring and in both reports' copies. Checked against the code:
   - The create path: `create_temporary`'s last list is `after`, and it answers created only when `after == [secret_id]`.
   - The found path: `_write_found` runs after the only list, `found`, which held one ID; it does a get and an update, with no
     list after.
   - `_found` keeps only secrets whose projects are exactly SDS's own project, which is what "there" names.

Commits this round:

- `98a958f` Say only what a created answer holds on both paths, and leave how the caller ensures one create at a time unsettled.
- The commit that adds this report.

## Grep in `src/`, before and after

`grep -rn -i "claim\|Make's piece\|when it answered" src/`:

- **Before (`9484f7b`):** `src/sds/modules/bitwarden/temporary.py:22` ("only one listed with that key when it answered") and
  `:24` ("Make's piece must claim the step in the record first"). The other hits were outside this PR's subject: a token's
  `sub` claim in `identity_and_secrets/__init__.py:29`, JWT claims in `login_tokens.py`, "the type it claims" in
  `intake/something_happened.py:4`, and `checks/word_list.json:75`.
- **After (`98a958f`):** none in `temporary.py`, `store.py`, or `modules/__init__.py`. The unrelated hits stay unchanged.

## Tests and checks

- **`make check`** at `98a958f`, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_412`: `all checks: passed`. Lint, format,
  and types passed (309 Python files). Tests passed: 4,787 collected, 4,786 passed, the same count as `9484f7b`.
  `recorded failures: 1 failed` (`tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`).
  Areas passed (310 files), words passed (318 files), secrets passed (372 files, 672 versions, 60 commits), secret files
  passed.
- **`/code-review`** (medium) on `9484f7b..98a958f`: no findings.
- **`vendor-review`:** not run. The handoff says not to for a prose-only round.
- **CI:** see "CI on the new head".

## Files changed

- `src/sds/modules/bitwarden/temporary.py` (module docstring only)
- `docs/superpowers/reports/p2-s4-bitwarden-temporary-secret-report.md`
- `docs/superpowers/reports/p2-s4-bitwarden-temporary-secret-fix-1-report.md`
- `docs/superpowers/reports/p2-s4-bitwarden-temporary-secret-fix-2-report.md` (this report)

## Self-review

- The diff touches only docstring and report text: `git diff 9484f7b..98a958f -- tests` is empty, and the one source file's
  change sits inside its module docstring.
- The new sentence holds on both paths, as item 2 shows.
- The reports still record the overlap and the option for Make's piece, worded as an option that isn't settled.

## Concerns

1. **The branch was checked out in W-409's worktree,** so I pushed from my own branch instead of the handoff's
   `git checkout -B`, as the handoff allows.
2. **I edited round 1's report as well as the first report,** because both repeated the two sentences. Round 1's report now
   says fix round 2 gave the wording, so its history stays readable.
3. **How one create for each work and name at a time is ensured stays open** for Make's piece. Nothing enforces it yet.

## Rules followed

- **21 (a retry is always safe):** No change in behavior. The docstring still says a create repeated after an earlier one ends
  makes no second secret, and that overlapping creates are the caller's to keep apart.
- **25 (a module acts only on what its work names):** No change in behavior.
- **30 (everything from outside is checked):** No change in behavior. The docstring keeps the check that the list after a
  create shows the new secret alone.
- **23 (a secret goes from the store to what uses it):** No change; nothing added prints or logs a value.
- **12 (an instance holds only its own client's secrets):** No change. The created answer's description names SDS's own
  project.
- **5, 6, 9, 10, 11, 14, 15, 16, 18, 19, 26, 27, 28, 33, 34, 35, 36, 37:** Don't apply. This round changes prose only.
- **Build quality 7 (a document says what the code does):** The item this round fixes. The docstring no longer names a way of
  ensuring one create at a time that isn't designed, and its sentence about a created answer is true on both paths.
- **Build quality 1 (one home):** The reports repeat the docstring's sentence as a summary; I changed every copy together.
- **Build qualities 2, 3, 4, 5, 6, 8:** No change in behavior or tests, nothing dead added, no new standard.

## Standards followed

- **Code Brain 4 (never swallow an exception silently):** No catch changed; every "Not swallowed" comment stays.
- **Code Brain 5 (never log secrets):** Nothing logs.
- **Code Brain 3 (structured JSON logs):** No logging added.
- **Infra Brain 591, 592, 593 (no Bitwarden token in a tracked file, in history, or inline):** No token added; the secrets
  check passed over the branch's history.
- **Infra Brain 595 (reference secrets by stable ID):** No change.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** `make check` passes, with no skips or marks.

## CI on the new head

The `Check` run on PR #50 for `98a958f` (run 47258212107) succeeded. Its checkout line says
`HEAD is now at 2cb16f5 Merge 98a958f… into 753a097…`, so it merged into `753a097`. Its log shows `tests: passed (4843 tests
collected, 4842 passed`, `recorded failures: 1 failed` (rule 2's,
`tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`), `words: passed (328 files)`,
and `all checks: passed`. GitHub reports the PR as mergeable, so I didn't merge `main` into the branch. The commit that adds
this report changes only this report.
