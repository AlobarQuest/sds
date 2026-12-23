"""Release.

Takes in: The exact candidate that Verify checked, matched by fingerprint, once it's accepted.

Gives out: The candidate, live in production.

`stage.ReleaseStage` reads the acceptance the work's door calls for. The conveyor passes in the
member's footprint Release part on every step. For an app that deploys, before the write is first
asked at its naming, `health_before` asks the health module whether the app answers its health
check (D-154); passed and failed both go on. Then the stage asks the GitHub module to put this
round's candidate on the member's default branch: moved forward to the candidate, for a branch that
doesn't require a pull request; merged from the round's branch through a pull request with a merge
commit, for one that requires a pull request and refuses one that's behind it. It reads the write's
reply. When the module itself replied that it couldn't check, the
stage asks the write again, each try with a name of its own, up to `this_round.TRIES` tries in a
round. A reply a person stood in for, a reply that can't be read, and the last try's couldn't check
each raise an error by name, and are never asked again. GitHub's refusal because the default branch
moved gives a failed line with the fact that says so, and the work goes round again at Make in the
next round. GitHub's own refusal gives the work out as stuck (D-127), naming the call whose reply
holds it, and so does a branch that requires a pull request and doesn't refuse one that's behind it,
and a merge commit whose files aren't the candidate's (rule 27). After done, merged, or already
there, the merge landed, and the footprint Release part says what Release gives out: for an app
that doesn't deploy, Release's done line names the candidate's commit, or the merge commit. For an
app that deploys, `deploy.after_the_merge` reads the head, sets each setting the candidate's
statement names to its approved value (`sets`, D-160), asks the landlord to run the member's
migrations on the database the statement names (`migrations`, D-172), reads the head again after
any set or the run, deploys, and reads the commit the app runs. It gives the work out as stuck too,
naming the call whose reply holds why, when the head moved past the merge (D-147), the landlord
refused a set, a run, or the deploy (D-143), or a run exited with a code other than 0, with nothing
deployed. A candidate refused as off its base raises an error by name. A candidate with no commit, a
statement that names anything but settings and databases, a setting or a database for an app that
doesn't deploy, a database for a member whose footprint names no migrations, and two databases for
one app are refused by name before the write.

`add_an_acceptance` is the path that takes the client's acceptance, or their not accepting, of a
round of work they asked for, and adds it to the record at Release (D-132).

`deployed.deployed_in_round` is the one home of whether Release deployed a round's merged commit:
its running-commit read came before its done line. The conveyor and Watch and report read it.
`failing_before.failing_before_the_merge` is the one home of whether the app was failing its health
check before the merge, read from the record; Watch and report's health read after the set time
reads it when that read fails. `asking` is how each of Release's calls is asked and its reply read.
`not_deployed` and `settings_not_deployed` read, for a close at Release, whether the write merged
and which settings were set, with no deploy after them.

For a rotation of one of SDS's own secrets (`rotation`), with SDS's check's acceptance in this
round, the stage asks the secret store module to switch: the new value is placed in Change Manager
and checked at once (rule 16), healthy, opening the instance's paths, with the old one refused, and
only then swapped into the secret. A check that didn't pass, or a refused place, gives a failed line
that says the old value is back, and the work goes round again under rule 37's budget; an old value
that isn't known to be back gives the work out as stuck. Each try after the first waits
(`switch_pause`), so a store that refuses writes for a while doesn't use up the tries at once.

For a restart of a member's app (`restart`, house rule 4), with SDS's check's acceptance in this
round, the stage asks the secret store module to restart the app the approved version names, with
the work's ask id, so asking again restarts it once (rule 21); a refusal gives the work out as
stuck. Then it reads the app's health until it passes, each read after the first waiting the set
time after the one before; past Release's time limit the work is an alert.

For a backup of the member's databases (`backup`, house rule 5), with SDS's check's acceptance in
this round, the stage asks the secret store module to back up each database the approved version
names, in turn, with an ask id made from the work's name outside the record, its id and its first
entry's time, and the database's, so asking again never dumps a stored backup twice (rule 21). Each
reply, with the backup's time, size, checksum, and key, is in the record. A refusal gives the work
out as stuck; couldn't check after the tries waits, and past Release's time limit the work is an
alert.
"""
