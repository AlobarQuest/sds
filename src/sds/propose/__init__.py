"""Propose.

Takes in: A client's request. What it takes in for other work is not settled. Its draft reader
takes in a model's reply, the client's name and the member's name from the work's request, and the
size limit's value.

Gives out:
A proposal: what exactly would change, and what it may touch. For a client's request it's the
restatement that the client approves. The draft reader gives one of three answers: a proposal
version, built with the client and the member it's given; the work comes to the Warden, with the
case and who called it, a model by its flag or a module by the size check; or refused, for a reason
by name that repeats nothing the reply held.

It holds a proposal version, the content that the client approves, and that content's fingerprint;
the draft reader; and the size limit's declaration, which no instance reads yet. The stage itself
isn't built or joined to the orchestrator.
"""
