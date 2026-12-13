"""Make.

Takes in: Not settled. What makes a candidate, its commit and its statement, isn't built.

Gives out: A candidate that isn't live (`candidate.Candidate`): its commit and the base it's built
on, its statement of each act Release will do that isn't a file, or both. The module that made it
writes it to the record as a `Made`: the stage gives back `Outcome.MADE`, naming that module's
reply, and the conveyor records the `Made` from it.
"""
