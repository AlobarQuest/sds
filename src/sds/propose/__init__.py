"""Propose.

Takes in: A client's request. What it takes in for other work is not settled.

Gives out:
A proposal: what exactly would change, and what it may touch. For a client's request it's the
restatement that the client approves.

It holds a proposal version, the content that the client approves, and that content's fingerprint.
The stage itself isn't built.
"""
