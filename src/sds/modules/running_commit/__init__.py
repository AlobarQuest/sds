"""The running-commit module: one read of the commit a member's app reports it runs.

`reader.RunningCommitReader` sends one GET to the app and gives the commit it reports, or couldn't
check with a reason.
`call` is the read as a module call: the ask, the reply, and the reply's strict read.
`station.RunningCommitStation` takes a module call to the running-commit module, reads once, and
replies as the module; the wiring builds it.
"""
