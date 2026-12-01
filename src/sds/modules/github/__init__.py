"""The GitHub module: a reader and a writer for one repository, over the outbound guard.

`reader.GitHubReader` holds the reads. It sees only checks that GitHub lists as check runs.
`writer.GitHubWriter` holds the one write: a candidate commit put onto the default branch.
"""
