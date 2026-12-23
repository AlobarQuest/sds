Outcome: done

# Onboarding checks what the later stages need

## What I built
- **npm's files:** onboarding reads the manifest and lock file through the reader and toolchain module the later stages use, up to 4 MiB. Workspaces, a version Make can't keep, or a file that can't be used is a reason on the client's page.
- **The pushed branch:** onboarding pushes one branch at the default branch's head, waits up to 30 minutes, and deletes it only while its head is still that commit. Update is ready only when every required check ran for this push. A check that ran and failed still ran.
- **The default branch's rule:** a required review is refused, with what to change. So is a ruleset that requires a merge queue, or a pull request that branch protection doesn't.
- **The secrets question:** the onboarding file must have `checks_hold_production_secrets`. Yes means that nothing is pushed, Update isn't ready, and the page says what to change.
- **Intake:** a move that Make can't handle is refused before the client is asked, and raised as an alert.

## Checks
- Each fault was confirmed first on `main`'s code: 6 tests, all failing.
- `make check`: run in two halves side by side, not as one command; both passed. One is `test_the_clean_tree_is_passed`, a real `make check` ending in `passed` over a clean copy of the whole tree but `test_make_check.py`. The other is that file's 74 other tests. They ran on this branch with `main` merged in; only this report changed after them. CI's result is in the pull request.
- `/code-review`: 7 findings; 5 fixed, 1 partly fixed (running the checks again), 1 open (earlier proposals).
- `code-standards risk`: high-risk. Vendor review: complete, Claude and Codex, agy off by configuration. Codex gave 4 findings: 3 fixed with tests, 1 open (earlier proposals, which it rates high). The Claude seat wrote this change and found none. Neither review ran again on the fixes.
- GitHub is a fake in every test. Nothing ran against a real repository.

## Concerns
- **A proposal made before this change still counts** when the file answers no, with its old, weaker checks. Any proposal not yet on the record as onboarded should be made again. Closing this in code means a new field on the record's entry, which I left to HQ.
- **The checks run once for a proposal.** After the client fixes something, they run again only if the footprint, what's created, or the secrets answer in the file changes. This was so before, but matters more now. HQ may want a way to ask again.
- An app that reports once for a commit, not once for a branch, gives couldn't check, so Update can't be ready with such a check required.
- A head commit marked to skip its checks, or path filters, can look like checks that don't run on pushed branches.
- Pushing the branch starts whatever the member's workflows do on a push. That's why the secrets question comes first.
- A run cut short can leave the branch. The next run at the same commit deletes it; otherwise the runbook says to do it by hand.
- Members onboarded earlier aren't checked again. A no to the secrets question is in the log, not on the record.
- **The tests don't always fit CI's 25-minute limit.** On a slower runner they're cut off, on other branches too, and that's couldn't check. Raising the limit is HQ's call, so I left it.

## My calls
- The branch is named by the repository and the commit, so a second run finds the first one's.
- 30 minutes, read every 15 seconds: well inside the hour a GitHub token lasts.
- The 4 MiB cap is one constant. Make's limit on a file it reads out was 1 MiB and now uses it, or a large lock file would pass here and fail there.
- A skipped or neutral run didn't run. A cancelled one, or one that needs an action, is couldn't check.
- Checks that a ruleset requires have to run too, but only branch protection's count as required, since Verify reads those.
- A dependency is named, the first 10 at most; its version's text never is, since it can hold a credential.
- A vulnerability with no published fix is still reported, since it proposes no version.

## Rules followed
- 4: refused moves are stopped at Intake; no new way in.
- 5: nothing returns to Decide.
- 6: each feature's answer goes on the proposal; no stage is skipped.
- 21: the wait has a limit, the push is sent once, and a second run is safe; tested.
- 25: the branch is named before its push and its delete, and the permit names each exact request; tested.
- 30: GitHub's replies, the two files, and the onboarding file are checked before use.
- 9, 10, 16, 27: don't apply; Verify, Release, and rotation are unchanged.
- 34: Make's commands and Verify's checks are unchanged.
- 11: the proposal names the Warden who ran it, as before.
- 28: entries are only added; no migration.
- 23: the token goes only in its header and is scrubbed from reasons; tested.
- 24: doesn't apply; no exposed secret is handled.
- 35: the Warden's stop is asked before the first read, the push, and the delete; tested.

## Standards followed
- Code Brain 3: the new lines go through the existing JSON log on stdout.
- Code Brain 4: each caught error becomes an answer with a reason, and says why.
- Code Brain 5: no secret, header, or file text is logged.
- Infra Brain 2, 591-593: no secret in a file, history, or config; the secrets check passed.
- `STANDARDS.md`: no new suppression comments; one home for each limit and list. I found no disagreement between `CLAUDE.md` and the rules.
