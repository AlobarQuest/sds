"""The health module: one read of the address where a member's app answers its health check
(D-154).

`reader.HealthReader` sends one GET to the app and gives passed, failed, or couldn't check with a
reason.
`call` is the read as a module call: the ask, the reply, and the reply's strict read.
`station.HealthStation` takes a module call to the health module, reads once, and replies as the
module; the wiring builds it.

Release asks it before the merge (`sds.release.health_before`), and the reply in the record is what
`sds.release.failing_before` reads. Watch and report asks it after the set time
(`sds.watch_and_report.health_after`): a failed check there raises by name, so the work waits and is
alerted past its limit. The rollback and the hold after a
failed check come in later pieces.
"""
