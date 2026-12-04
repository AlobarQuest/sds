"""Verify.

Takes in: The candidate, and what was approved. For the check that the candidate touches only
the files it may touch: the approved proposal version's list of what it may touch, and the paths
of the files the candidate touches. For the check that the candidate is of its kind of change: the
proposal version, the candidate, and the declared kinds of change with the check declared for each.
For the check that the candidate's statement names only what it may touch: the approved proposal
version's list of what it may touch, and the candidate.

Gives out: For each check, a result: passed, failed, or couldn't check. For work the client asked
for, which has no kind, the kind check gives that no kind check applies, which is not a result.
For a candidate whose statement is empty, the statement check gives that the candidate names no act
that isn't a file, which is not a result either.
"""
