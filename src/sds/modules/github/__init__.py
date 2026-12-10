"""The GitHub module: a reader and a writer for one repository, over the outbound guard.

`reader.GitHubReader` holds the reads. It sees only checks that GitHub lists as check runs.
`writer.GitHubWriter` holds the one write: a candidate commit put onto the default branch.
`files_changed_call` holds the files read's call: the module's name, its ask, and its reply.
`locked_version_call` holds the locked version read's call: its ask, and its reply for two commits.
`same_change` holds the comparison of two rounds' line-by-line changes and modes, and its answers.
`same_change_call` holds the comparison's call: its ask, for two rounds, and its reply.
`put_call` holds the write's call: its ask, and its reply, which never holds the write's reason;
a refusal for GitHub's own reason holds GitHub's message, bounded, as `githubs_reason`.
"""
