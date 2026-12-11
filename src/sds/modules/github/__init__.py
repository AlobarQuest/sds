"""The GitHub module: a reader and two writers for one repository, over the outbound guard.

`reader.GitHubReader` holds the reads. It sees only checks that GitHub lists as check runs.
The module has two writes. `writer.GitHubWriter` puts a candidate commit onto the default branch.
`branch_writer.GitHubBranchWriter` writes a round's changed, added, and removed files as one
commit on the round's new branch, named by `branch_writer.round_branch`. `branch_answers` holds
its answers.
`branch_deleter` deletes a round's branch only at SDS's commit; `branch_delete_call` is its call.
`files_changed_call` holds the files read's call: the module's name, its ask, and its reply.
`head_call` holds the head read's call: its ask, and its reply, which holds the default branch's
head.
`default_branch` holds the parse of the default branch's name and of a branch's ref, which the
writer and the reader share.
`locked_version_call` holds the locked version read's call: its ask, and its reply for two commits.
`same_change` holds the comparison of two rounds' line-by-line changes and modes, and its answers.
`same_change_call` holds the comparison's call: its ask, for two rounds, and its reply.
`put_call` holds the write's call: its ask, and its reply, which never holds the write's reason;
a refusal for GitHub's own reason holds GitHub's message, bounded, as `githubs_reason`.
"""
