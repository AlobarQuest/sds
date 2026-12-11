"""Watch and report.

Takes in: Work that reached its last stage: its record, with the round branches its `Made`
entries name, and, for an app Release deployed, the footprint Release part that keeps the address
of the running-commit read, which the conveyor passes in.

Gives out: A done line that names each round branch and what happened to it, deleted, left with
its head, or already gone, and, for an app Release deployed, that the app still reports the merged
commit, naming it. Work with no round branch and no read gets "nothing was needed".

`stage.WatchAndReportStage` gives back one call a run: `branches` asks the GitHub module to delete
each round branch while its head is SDS's commit (D-141, D-148), and `read_again` asks the
running-commit module for the commit the app runs, for an app Release deployed (D-149). Another
commit gives a new numbered read, so the work stays at Watch and report. `calls` asks each call
until this round holds its reply, asks the module's own couldn't check again up to
`this_round.TRIES` tries, and raises an error by name for a reply it can't use and after the last
try. The stage never gives back stuck. It isn't joined to the conveyor yet.
"""
