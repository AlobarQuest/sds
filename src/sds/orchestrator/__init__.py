"""The orchestrator.

Takes in:
One piece of work's identity, what the record holds about it, and the time. From each stage it takes
one outcome and what that stage adds to the record. From each station it takes a reply.

Gives out:
The same work, moved to the next stage, with every act added to the record. When the work can't go
on, it gives out the reason and whether that's an alert. Sending the alert is another part's job.
"""
