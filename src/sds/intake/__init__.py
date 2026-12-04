"""Intake.

Takes in: Everything that happened and everything someone asked. All work enters here.

Gives out:
Through the "something happened" door, a reported fact about a member, checked and stored as an
entry in the member's record, and one of three answers: stored (a fact sent again is stored again
and adds nothing), refused with its refusal by name, or couldn't check with a reason. It takes the
client's members, read whole or unread, the work's record, and the kinds of fact and of change that
SDS's code declares. A fact may hold its kind of fact and that kind's values, and then only a module
reports it. Its kind's rule gives a kind of change, none, or can't tell, before anything is stored.
A kind of change: the fact is stored and starts one work, whose first entry names the client, the
member, the fact, and the kind of change, and stored names that work; sent again, it finds the same
work. None: the fact is stored and starts no work. Can't tell: couldn't check, and nothing is
stored. It also gives out a check of whether a door meets that contract, in one of three answers.

Through the "add a request" path, the "someone asked" door: a request a person at the client typed,
about one member, with their login token, checked by the login token checker it's given, then
checked itself, then checked to be about one of the client's members, and stored as typed as the
first entry of the work named from the request's own name, naming that member. A name that starts
as a reported fact's work's names do is refused. It takes the
client's members, read whole or unread. It gives one of three answers: stored (a request sent again
is stored again and adds nothing), refused with its refusal by name, or couldn't check with a
reason. It also gives out a check of whether a path meets that contract, in one of three answers.
"""
