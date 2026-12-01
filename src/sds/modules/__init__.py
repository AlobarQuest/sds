"""Modules.

Takes in:
For the GitHub reader: one repository's owner and name, a short-lived token for it as a secret's
value, the outbound guard to send through, and a timeout; and for each read, the commits, the
check's name, the pull request's number, the branch, and the page limit its caller gives.

Gives out:
For each GitHub read, the answer, not there, or couldn't check with a reason: how the check runs of
one name concluded at a commit; whether one commit is an ancestor of another; a pull request's
state, head commit, and merge commit; the workflow runs at a commit; and the status checks a
branch's protection requires.
"""
