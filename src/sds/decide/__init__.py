"""Decide.

Takes in: The proposal. For work the client asked for, the client's answer on a proposal version,
approve or refuse, with a reason if they give one, by the "add an answer" path: each answer holds
the client's signed login token, which the path checks before it adds the answer to the work's
record. For work that came in because something happened, the version's kind of change, which the
module that reported the fact wrote, and what's known of the version's member: its directives, the
house rules' kinds of change, and the house rules turned off for it, by a reader the caller gives.

Gives out:
The approval, explicit or made ahead of time, tied to the identity of whoever gave it and to the
fingerprint of the exact thing approved. Its stage is joined to the orchestrator: on the client's
approval of the stored proposal version, it gives out Decide's done line, which names the client. On
the client's refusal, it gives out Decide's "nothing was needed" line, which names the version and
its fingerprint, and the work ends. For work that came in because something happened, when a
directive or a house rule covers the version's kind, it gives out Decide's done line, which names
the version, its fingerprint, and what covers, and says the approval is a house rule's or a
directive's. A rotation the Warden asked for is approved by house rule 2 alone. When the house rule
that covers its kind is turned off for the member, it gives out Decide's "nothing was needed" line,
which names the rule, and asks no one. When nothing covers otherwise, it asks the client, and the
wait is an alert; the client may answer such work only once Decide has asked them, and their answer
then gives out Decide's line as for work they asked for. When what's known can't be read, it gives
out couldn't check.

Work left unanswered is reminded and expires (rule 21): past the instance's reminder time, the
record gets one reminder of the version, which Change Manager shows; past Decide's time limit, the
version expires, the Warden gets an alert, and Decide gives out its "nothing was needed" line, which
names the version and its fingerprint, so the work ends as a refusal ends it. An answer after the
expiry is refused, and is never an approval.
"""
