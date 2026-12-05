"""Release.

Takes in: The exact candidate that Verify checked, matched by fingerprint, once it's accepted.

Gives out: The candidate, live in production.

`stage.ReleaseStage` reads the acceptance the work's door calls for, and asks the GitHub module to
put this round's candidate on the member's default branch, for a branch that doesn't require a pull
request. It reads the write's reply. When the module itself replied that it couldn't check, the
stage asks the write again, with a new name for each try, up to `this_round.TRIES` tries in a round.
A reply a person stood in for, and a reply that can't be read, are never asked again. Every other
answer, and the last try's couldn't check, raises an error by name, since what Release gives out
after the merge isn't built.
"""
