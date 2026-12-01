# Question: p2-s4-security-checks (W-372)

The check, the shapes, the tests, and the README are built, committed, and pushed on
`hq/p2-s4-security-checks`, in draft PR #16. Two things need HQ's answer before the PR can pass CI.
Both cross the edge of the files this handoff gives me.

## 1. CI's checkout is shallow, so the history check gives couldn't check there

The workflow's `actions/checkout` step sets no `fetch-depth`, so CI clones one commit. The run log
for main's `c444102` shows `fetch-depth: 1` and `git fetch ... --depth=1`. The handoff asks for
"every revision reachable from `HEAD`". In a shallow clone the earlier commits aren't there, so the
check answers couldn't check ("the history is shallow, so its earlier commits weren't examined"),
and `make check` in CI ends `all checks: couldn't check`. Passing on a shallow history would report
couldn't check as fine (build quality 2), so I didn't do that.

The fix is one line in `.github/workflows/` (the `Check` workflow), which I don't own:

```yaml
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
          fetch-depth: 0
```

The sds history is 15 commits, so the full clone costs little. On a pull request, `HEAD` is the
merge commit that checkout makes, so the branch's commits and main's are both reachable.

**Question 1:** may I add `fetch-depth: 0` to the workflow's checkout step in this PR?

## 2. `test_make_check.py` needs more than the new proofs

The handoff gives me that file "only the new proofs". Every proof's copy is untarred from
`git archive`, with no `.git`, so the new check would answer couldn't check in every existing
proof. Making the proofs right needs these changes beyond the two new proofs:

- `copy_of` runs `git init` and commits the copy (one commit) before `uv sync`, through a small
  `commit_all` helper that the history proof also uses.
- `NAMES` gains `"secrets"`, so every proof expects the new check's line.
- Two existing proofs expect `secrets` to give couldn't check too, and say why:
  - `test_a_check_that_raises_an_error_is_couldnt_check`: git lists files and only warns (exit 0)
    about the unreadable `.nox`. The check reads that warning as a file not examined.
  - `test_a_file_that_cant_be_opened_is_couldnt_check`: the unreadable `docs/notes.md` isn't
    examined.

The README's paragraph about the copies says that each is a repository of one commit.

**Question 2:** may these changes to `test_make_check.py` stay in this PR?

## What I found in the sds tree and history

Nothing. The check passes on the tree: `secrets: passed (196 files, and 249 versions of files and
15 commits)`, in about 0.1 seconds.

## Where the branch stands

- Commit `43aba73` is pushed, and draft PR #16 is open against `main`
  (https://github.com/AlobarQuest/sds/pull/16). It holds every change named in this question.
- CI run 46596789228 on the PR: lint, format, types, tests, areas, and words passed. `secrets`
  gave `couldn't check (196 files, and 196 versions of files and 1 commits): the history is
  shallow, so its earlier commits weren't examined`, so the run ends couldn't check, as expected.
- The tests check in CI: 6 min 38 s, 2,449 tests collected (2,448 passed, plus the one recorded
  failure). Main at `eaa2fd4` (run 46594848732): 5 min 50 s, 2,418 collected. The 31 new tests
  are the 29 unit tests and the 2 proofs.
- Every mutation of the check is caught by a test (12 in the check and shapes, plus leaving the
  check out of `CHECKS`, caught by a `make check` proof).

With both answers yes, I add the workflow line, push, confirm CI passes, and write the report.
