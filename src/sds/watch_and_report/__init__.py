"""Watch and report.

Takes in: Work that reached its last stage: its record, with the round branches its `Made`
entries name, and, for an app Release deployed, the footprint Release part that keeps the addresses
of the running-commit read and the health read, which the conveyor passes in.

Gives out: A done line that names each round branch and what happened to it, deleted, left with its
head, or already gone, and, for an app Release deployed, that the app still reports the merged
commit, naming it, and that the app answers its health check. Work the Warden closed, or the client
cancelled, has no read: its line names the branches alone (D-152). Work with no round branch and no
read gets "nothing was needed". For an app whose change was rolled back and that reports the commit
before the merge, the hold, in place of a line (rule 36); for one whose release changed a setting,
the hold with nothing rolled back, in place of a line (D-154 addition 3). For one with a step of the
rollback refused, failed, or not checked, stuck, on the reply that holds why, in place of a line
(D-154 addition 2, D-158, D-162).

`stage.WatchAndReportStage` gives back one call a run: `branches` asks the GitHub module to delete
each round branch while its head is SDS's commit (D-141, D-148), and `read_again` asks the
running-commit module for the commit the app runs, for an app Release deployed, unless the work
ended (D-149, D-152). Another commit gives a new numbered read, so the work stays at Watch and
report. Past its time limit, `slower_reads` makes that read less often, and gives an answer only
when it differs from the last one recorded.
Once the app reports the merged commit, `health_after` asks the health module whether the
app answers its health check (D-154). A failed check for an app that wasn't failing before the merge
(`sds.release.failing_before`), whose candidate holds no statement, is rolled back. First
`app_back` reads the commit the app runs, and, when that's the merged one, asks the landlord,
through the secret store module, to deploy the commit before the merge, and reads until the app
reports it; any other commit deploys nothing. That gives back held, with the hold: the commit before
the merge and the read that reported it. The conveyor records it as a `Held` entry. Then, once the
app passes its health check, `revert` brings the default branch after it: the GitHub module writes
the revert on a branch of its own, its required checks are read until they're done, and the default
branch moves to it. `catching_up` reads whether the branch still has to follow. A step that's
refused, fails, or can't be checked gives the work out as stuck, and the app keeps running what it
runs. After the Warden's retry of stuck work, the call it names and every call after it are asked
again under new names (D-158), and before the hold, so are the calls before it, from the read of
what the app runs (D-162); the health read keeps its name, so the failed check stands. The work
waits held at Watch and report, raised as an alert, until the Warden lifts the hold (rule 36); then
the conveyor sends it round again at Make, in the next round (D-156), and this stage doesn't
run for the held round again.
A failed check for a candidate with a statement, when the app wasn't failing before the merge or
SDS can't say, gives back held at once, with no commit and no rollback asked, since a revert
doesn't undo a setting (D-154 addition 3); the work waits held until it's closed or cancelled and
the Warden lifts the hold (D-156 change 4). Any other failed check raises `HealthFailedError`,
holding whether the app was failing before the merge. Each error leaves the work waiting at Watch
and report, alerted past its limit. When SDS can't say whether the app was failing before the merge,
and the candidate holds no statement, the Warden may retry the work there, naming the health read's
reply (D-157 A); the stage then asks for the rollback, as above, and doesn't read the health address
again, so the failed check stands. The Warden's close of it, or of an app that was already failing,
says the release stays live. `calls` asks each call until this round holds its reply, asks the
module's own couldn't check again up to `this_round.TRIES` tries, and raises an error by name for a
reply it can't use and after the last try. Every ending reaches it: the conveyor moves the work here
and runs it, passes the footprint Release part for an app Release deployed, and holds the
running-commit read back until the set time (`wait`) has passed since the work's arrival here.

For a rotation of one of SDS's own secrets (`rotation`): once the conveyor's wait has passed,
the secret store module reads Change Manager's health again, and then deletes the temporary secret,
named first (rule 25). Not healthy, or a refused delete, gives the work out as stuck; ended work, or
work whose switch didn't happen in the round, deletes the temporary secret with no health read.

For a restart of a member's app (`restart`, house rule 4): once the conveyor's wait has passed,
the health module reads the app again. Passed ends the work; failed raises by name, so the work
waits and is alerted. Ended work, or work Release didn't restart in the round, reads nothing.

For a backup of the member's databases (`backup`, house rule 5): no call; the done line names each
database Release backed up in the round, with its time and size, from Release's replies. Ended
work, or work Release didn't back up in the round, reports nothing.
"""
