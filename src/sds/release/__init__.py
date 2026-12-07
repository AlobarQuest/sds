"""Release.

Takes in: The exact candidate that Verify checked, matched by fingerprint, once it's accepted.

Gives out: The candidate, live in production.

`stage.ReleaseStage` reads the acceptance the work's door calls for, and asks the GitHub module to
put this round's candidate on the member's default branch, for a branch that doesn't require a pull
request. It reads the write's reply. When the module itself replied that it couldn't check, the
stage asks the write again, each try with a name of its own, up to `this_round.TRIES` tries in a
round. A reply a person stood in for, a reply that can't be read, and the last try's couldn't check
each raise an error by name, and are never asked again. GitHub's refusal because the default branch
moved gives a failed line with the fact that says so, and the work goes round again at Make in the
next round. GitHub's own refusal gives the work out as stuck (D-127), naming the call whose reply
holds it. Every other answer raises an error by name, since what Release gives out after the merge
isn't built.

`add_an_acceptance` is the path that takes the client's acceptance, or their not accepting, of a
round of work they asked for, and adds it to the record at Release (D-132).
"""
