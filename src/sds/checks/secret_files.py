"""The patterns of files that hold secrets, which a repository ignores before any is created.

Copied from security-standards' rule `bws.secret-files-gitignored` (`check.globs` in
`src/security_scan/rules_cache.json`) at commit `568376e`. That rule's `*-migration/` isn't here:
it names a folder, not a kind of file that holds a secret.
"""

SECRET_FILES = ("*.env", "*.password", "*.key")
