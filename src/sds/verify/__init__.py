"""Verify.

Takes in: Verify's stage takes what the record holds for the work: the approved proposal version,
which is Propose's in round 1; Make's line and its candidate in this round; and the GitHub module's
reply to the files read of the candidate's commit. It's joined with the declared kinds of change
and the check declared for each. Its checks each take their part. The check that the candidate
touches only the files it may touch takes the approved version's list of what it may touch and the
paths of the files the candidate touches. The check that the candidate is of its kind of change
takes the proposal version, the candidate, and the declared kinds of change with their checks. The
check that the candidate's statement names only what it may touch takes the approved version's
list and the candidate.

Gives out: The stage gives out one outcome and its line: done when every check passed, failed when
any check failed, and nothing was needed when Make made nothing. Until the files read has its
reply, it gives out the module call for it. When a check couldn't check, it gives out an error by
name, and no line. Each check gives out a result: passed, failed, or couldn't check. For work the
client asked for, which has no kind, the kind check gives that no kind check applies, which is not
a result. For a candidate whose statement is empty, the statement check gives that the candidate
names no act that isn't a file, which is not a result either.
"""
