"""The GitHub module, its read half: one reader for one repository, over the outbound guard.

`reader.GitHubReader` holds the reads. It sees only checks that GitHub lists as check runs.
"""
