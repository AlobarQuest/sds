"""Release.

Takes in: The exact candidate that Verify checked, matched by fingerprint, once it's accepted.

Gives out: The candidate, live in production.

`stage.ReleaseStage` reads the acceptance the work's door calls for, and asks the GitHub module to
put this round's candidate on the member's default branch, for a branch that doesn't require a pull
request. It reads the write's reply, and stops there: what Release gives out after the merge isn't
built, so each answer raises an error by name.
"""
