"""The record.

Takes in:
One entry at a time about one piece of work, of a kind that the orchestrator states, from whoever
acted. One entry at a time about one member that isn't tied to one piece of work, such as a reported
fact, from whoever acted. The database's address. From a release of SDS, a copy of a record's
database.

Gives out:
Every entry about one piece of work, whole, in the order they were added, and every entry about one
member, in the same way. An entry that can't be kept whole, that conflicts, or whose reply its call
doesn't allow is refused by name. A row that can't be read whole raises by name. Whether the
migrations keep every entry of a copy, whether a record meets the orchestrator's contract, and
whether a record meets the contract for entries about a member, each in one of three answers.
"""
