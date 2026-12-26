"""The record.

Takes in:
One entry at a time about one piece of work, of a kind that the orchestrator states, from whoever
acted, and one for each night the record itself was backed up, from the instance. One entry at a
time about one member that isn't tied to one piece of work, from whoever acted: a reported fact; an
onboarding proposed, with the member's footprint, what's missing, and each feature's readiness, from
the Warden; the client's answer to it, from a person at the client; onboarding's entry, with the
member's footprint and repository, from the Warden by hand until B7; a directive or a version limit,
and each change to one, from a person at the client; and house rule 4 or 5 turned off for the
member, or on again, from the Warden. A client's members, as a portfolio. The database's address.
From a release of SDS, a copy of a record's database, or the record's own to copy.

Gives out:
Every entry about one piece of work, whole, in the order they were added, and every entry about one
member, in the same way. Each of a client's members it holds an entry about. Which directives and
version limits are in force for a member, and which house rules are turned off for it, by the newest
change of each, with how many changes each directive and version limit has had, a removed one too,
as the instance's reads show them for each onboarded member. Onboarding's entry, a directive's, and
a version limit's each give out the part they hold, and refuse, as they're made, one that fails that
part's checks or is from an actor that can't set it. A page of one client's works, newest first,
each with its member and the person it waits for, and beside it every work that waits for a person;
and one work, whole, with where it stands and, for each proposal version, its content, its
fingerprint, and whether the client may answer it now; unread, with the reason, when a work read is
about a member that isn't the client's. A rotation's work is the client's instance's own, and is
given out with the client and no member. The record's own backups are given out as no client's work.
An entry that can't be kept whole, that conflicts, or whose reply its call doesn't allow is refused
by name, and so are an answer to any but the onboarding proposed last and onboarding's entry before
the client approved its footprint. Whether a member's onboarding is approved, in one of three
answers, and each member's onboarding proposed last, with the client's answer to it. A row that
can't be read whole raises by name. Whether the migrations keep every entry of a copy, whether a
record meets the orchestrator's contract, whether a record meets the contract for entries about a
member, and whether the last release reads what this code writes, each in one of three answers.
Where a record stands beside the code's migrations. Whether one runner alone holds the record, by a
lock on a connection of its own (`runner_lock`). The Warden's separate way to delete one work's
rows, a command no operational part calls (`delete_work`).
"""
