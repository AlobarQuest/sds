"""The health module: one read of the address where a member's app answers its health check
(D-154).

`reader.HealthReader` sends one GET to the app and gives passed, failed, or couldn't check with a
reason.
`call` is the read as a module call: the ask, the reply, and the reply's strict read.

Release asks it before the merge (`sds.release.health_before`), and the reply in the record is what
`sds.release.failing_before` reads. No station joins it to an instance yet. Watch and report's read
after the set time, and what a failed check does there (the rollback, the hold, and the alert),
come in later pieces.
"""
