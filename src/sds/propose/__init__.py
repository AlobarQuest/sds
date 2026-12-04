"""Propose.

Takes in: A client's request, as Intake stored it in the work's record. What it takes in for other
work is not settled: its stage raises an error for work with no request, by name, and gives back
nothing that moves it. Its draft reader takes in a model's reply, the client's name and the member's
name from the work's request, and the size limit's value.

Gives out:
A proposal: what exactly would change, and what it may touch. For a client's request it's the
restatement that the client approves. Its stage is joined to the orchestrator. With no proposal
version in the round, the stage gives back a call to a model for a draft, which asks in fixed words
and then gives the request's text. With one, it gives back done, with a line that names only the
version's number. It never reads a model's words.

The draft reader, which the orchestrator calls on the stored reply, gives one of three answers: a
proposal version, built with the client and the member it's given; the work comes to the Warden,
with the case and who called it, a model by its flag or the size check, a module, by its count; or
refused, for a reason by name that repeats nothing the reply held.

A proposal version holds its kind of change for work that came in because something happened,
written by a module, and none for a request: a model never says it, so the draft reader refuses a
draft that holds one, and every version it builds holds none.

It holds a proposal version, the content that the client approves, and that content's fingerprint;
the stage, its draft call, and the size check's name; the draft reader; and the size limit's
declaration. No instance's declarations hold it yet: the orchestrator's caller gives its value.
"""
