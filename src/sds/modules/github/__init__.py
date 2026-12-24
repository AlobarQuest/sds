"""The GitHub module: a reader and four writers for one repository, over the outbound guard.

`reader.GitHubReader` holds the reads. It sees only checks that GitHub lists as check runs. Its
`manifest_text` reads npm's manifest at the repository's root at a commit, as its text, for the
toolchain module's spec form read and for the npm members' direct dependencies. Its
`locked_versions` reads those dependencies' versions from one read of the lock file, for
onboarding's readiness checks, and its `installed` everything the lock file installs (`installed`),
for Intake's npm reporter. `dependency_name` holds the check of an npm name. Its `file_at` reads
whether a file is at the repository's root at a commit, and its `protection` a branch's rule, its
required checks, and whether it requires a review, with what its rulesets add (`branch_ruleset`),
for onboarding's readiness checks. Its `runs_on_branch` reads the check runs a commit has for one
branch.
`whole_file` reads a file whole, over 1 MB from its git blob, up to SDS's cap. A read's couldn't
check holds GitHub's HTTP status where GitHub answered with one (`answers.GitHubAnswer.status`). The
module has four writes. `writer.GitHubWriter` puts a candidate commit onto the default branch, once
it has read the branch's rule (`branch_rule`, read by the reader): moved forward to it, or, for a
branch that requires a pull request and refuses one that's behind it, merged from the round's branch
through a pull request with a merge commit (`pull_request_write`).
`branch_writer.GitHubBranchWriter` writes a round's changed, added, and removed files as one commit
on the round's new branch, named by `branch_writer.round_branch`. `branch_answers` holds its
answers. `onboarding_brancher.GitHubOnboardingBrancher` makes onboarding's one branch, at a commit
already there; `pushed_checks` pushes it, waits for its checks, and deletes it, to say whether the
required checks run on the branches SDS pushes. `round_write` is the round's write from a launch,
the one call that drives it: it asks the secret store module's landlord caller to read the launch's
files out, then has the branch writer write them; `round_write_call` holds that call's ask and its
reply, which holds each file's path, mode, and blob id, never its content.
`revert_writer.GitHubRevertWriter` writes a merge's revert: one commit on the merged commit whose
files are those of the commit before the merge, on a branch of its own that
`branch_writer.revert_branch` names, only while the default branch's head is the merged commit; the
put then moves the default branch to it. `revert_answers` holds its answers; `revert_call` is its
call, which Watch and report asks once the app is back on the commit before the merge.
`branch_deleter` deletes a round's branch, a revert's, or onboarding's, only at SDS's commit;
`branch_delete_call` is its call. `update_refs` holds GitHub's GraphQL `updateRefs` and the
repository's read it needs, which the branch deleter and the revert writer share. `replies` holds
the checks on what GitHub returns. `files_changed_call` holds the files read's call: the module's
name, its ask, and its reply. `head_call` holds the head read's call: its ask, and its reply, which
holds the default branch's head. `default_branch` holds the parse of the default branch's name and
of a branch's ref, which the writer and the reader share. `locked_version_call` holds the locked
version read's call: its ask, and its reply for two commits. `same_change` holds the comparison of
two rounds' line-by-line changes and modes, and its answers. `same_change_call` holds the
comparison's call: its ask, for two rounds, and its reply. `member_checks_call` holds the member's
checks read and its call: whether the checks the default branch requires passed at a candidate's
commit, its ask, and its reply. `scripts_call` holds the scripts read and its call: whether the
scripts in npm's manifest differ between a candidate's base and its commit, its ask, and its reply,
which holds no script. `put_call` holds the write's call: its ask, and its reply, which never holds
the write's reason; a refusal for GitHub's own reason holds GitHub's message, bounded, as
`githubs_reason`. `station.GitHubStation` takes a module call to the GitHub module, tells its call
by its ask's keys, and does that one read or write; the wiring builds it.
`repository_token.RepositoryToken` asks the secret store module's landlord caller for a short-lived
token for the member's repository at each call, which the station and the toolchain module's station
share (D-130).
"""
