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

Its stage gives one line, done, saying the door the work came in by. Its npm reporter, given each
npm member's dependencies and locked versions, a registry reader, and the record, reports each
newer release through the "something happened" door, as the kind of fact `NPM_NEWER_VERSION`, and
each known vulnerability the registry's advisory data names in a locked version, as the kind of
fact `NPM_KNOWN_VULNERABILITY`, whose rule gives house rule 7's patch, and gives Intake's answer for
each, or couldn't check for a read that failed. The proposal texts for the
work it starts are `npm_texts.NPM_TEXTS`.
"""
