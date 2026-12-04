"""Decide.

Takes in: The proposal. The client's answer on a proposal version, approve or refuse, with a reason
if they give one, by the "add an answer" path: each answer carries the client's signed login token,
which the path checks before it adds the answer to the work's record.

Gives out:
The approval, explicit or made ahead of time, tied to the identity of whoever gave it and to the
fingerprint of the exact thing approved. What it gives out when nothing approves the proposal is
not settled.
"""
