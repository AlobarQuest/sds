"""Verify.

Takes in: For the stage, what the record holds for the work: the approved proposal version, which is
Propose's in round 1; Make's line and its candidate in this round; the GitHub module's reply to the
files read of the candidate's commit; and, when the approved version names a dependency, its reply
to the locked version read of that dependency at the candidate's base and commit. The stage is
joined with the declared kinds of change and the check declared for each: SDS's are the two
dependency-update kinds, each with a check that compares the approved version's old and new version
by major number, and house rule 7's patch, whose check takes the approved version's dependency and
advisory. A vulnerable range takes in a range text from npm's advisory data, and the lowest fix
takes the installed version, the published versions, and a range. The check that the candidate
touches only the files it may touch takes the approved version's list of what it may touch and the
paths of the files the candidate touches. The check that the candidate is of its kind of change
takes the proposal version, the candidate, and the declared kinds of change with their checks. The
check that the candidate's statement names only what it may touch takes the approved version's list
and the candidate. The two checks of a dependency's move take the approved dependency and the base's
and the commit's locked version reads. The two comparisons of a dependency's version, within its
major version and to a new major version, and whether one version is later than another, each take
the old and the new version text. Whether a text is a full SemVer version, and whether it's a
release version, each take the text. A version's three numbers take the text and which version it
is.

Gives out: The stage gives out one outcome and its line: done when every check passed, failed when
any check failed, and nothing was needed when Make made nothing. A failed line whose base check
failed, because the base doesn't hold the approved old version, also says why the work ends: the
proposal is out of date. Until the files read has its reply, it gives out the module call for it,
and then, for a version that names a dependency, the module call for the locked version read,
whatever the files read's reply says, so the locked version read's first call can come before the
files read's next try. A failed check fails the round, whatever else couldn't check (D-110).
Otherwise, when a check couldn't check, the stage gives out the next try of a read whose latest
reply is the module's own couldn't check, the files read's before the locked version read's. Each
try has a name of its own, up to `this_round.TRIES` tries of each read in a round. A reply a person
stood in for, and a reply that can't be read, are never asked again. When a check couldn't check and
no read is asked again, it gives out an error by name, and no line. Each check gives out a result:
passed, failed, or couldn't check. For work the client asked for, which has no kind, the kind check
gives that no kind check applies, which is not a result. For a candidate whose statement is empty,
the statement check gives that the candidate names no act that isn't a file, which is not a result
either. Each comparison gives out what it found, for `run_check`: one dependency version change
examined, and one problem when the new major number isn't the old one's (within its major version)
or isn't greater (to a new major version). Whether one version is later gives true or false, by
SemVer 2.0.0's precedence. A text that isn't a full SemVer version is couldn't check. Whether a text
is a full SemVer version gives true or false: it's the one parse of a version text, which Propose's
dependency uses too. Whether a text is a release version gives true or false: SemVer's three numbers
and nothing more, as a version limit holds. A version's three numbers give its major, minor, and
patch numbers, ordered as numbers, with its pre-release and build parts ignored; a text that isn't a
full SemVer version is couldn't check. The patch's check finds one problem each when the approved
new version isn't later than the old one, or the advisory's range still holds it; a version with no
dependency or no advisory is couldn't check. A vulnerable range, read in its narrow form or couldn't
check, says whether it holds a version; the lowest fix is the lowest published release version later
than the installed one and outside the range, or none.

For a rotation of one of SDS's own secrets (`rotation`), the stage takes Make's candidate,
the approved version, and the secret store module's reply to its check; it gives out failed when the
candidate isn't the approved rotation of the secret, or the module finds the switch can't go ahead,
naming why, and done when SDS can change the secret, the store holds both values, and the instance
takes the new one beside the old. Couldn't check is asked again, and never passed.
"""
