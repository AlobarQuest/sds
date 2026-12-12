"""The health module: one read of the address where a member's app answers its health check
(D-154).

`reader.HealthReader` sends one GET to the app and gives passed, failed, or couldn't check with a
reason.
`call` is the read as a module call: the ask, the reply, and the reply's strict read.

Nothing calls it yet. Release (before the merge) and Watch and report (after the set time) call
it in later pieces, and what a failed check does there (the rollback, the hold, and the alert)
isn't built here.
"""
