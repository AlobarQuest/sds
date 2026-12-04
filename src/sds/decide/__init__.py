"""Decide.

Takes in: The proposal. The client's answer on a proposal version, approve or refuse, with a reason
if they give one, by the "add an answer" path: each answer holds the client's signed login token,
which the path checks before it adds the answer to the work's record.

Gives out:
The approval, explicit or made ahead of time, tied to the identity of whoever gave it and to the
fingerprint of the exact thing approved. Its stage is joined to the orchestrator: on the client's
approval of the stored proposal version, it gives out Decide's done line, which names the client. On
the client's refusal, it gives out Decide's "nothing was needed" line, which names the version and
its fingerprint, and the work ends.
"""
