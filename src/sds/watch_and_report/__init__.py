"""Watch and report.

Takes in: Work that reached its last stage: its record, with the round branches its `Made`
entries name, and, for an app Release deployed, the footprint Release part that keeps the address
of the running-commit read, which the conveyor passes in.

Gives out: A done line that names each round branch and what happened to it, deleted, left with
its head, or already gone, and, for an app Release deployed, that the app still reports the merged
commit, naming it. Work the Warden closed, or the client cancelled, has no read: its line names the
branches alone (D-152). Work with no round branch and no read gets "nothing was needed".

`stage.WatchAndReportStage` gives back one call a run: `branches` asks the GitHub module to delete
each round branch while its head is SDS's commit (D-141, D-148), and `read_again` asks the
running-commit module for the commit the app runs, for an app Release deployed, unless the work
ended (D-149, D-152). Another commit gives a new numbered read, so the work stays at Watch and
report. `calls` asks each call until this round holds its reply, asks the module's own couldn't
check again up to `this_round.TRIES` tries, and raises an error by name for a reply it can't use and
after the last try. The stage never gives back stuck. Every ending reaches it: the conveyor moves
the work here and runs it, passes the footprint Release part for an app Release deployed, and holds
the read back until the set time (`wait`) has passed since the work's arrival here.
"""
