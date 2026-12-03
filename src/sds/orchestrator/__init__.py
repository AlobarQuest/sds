"""The orchestrator.

Takes in:
One piece of work's identity, what the record holds about it, and the time. From each stage it takes
one outcome and what that stage adds to the record. From each station it takes a reply. On the
"cancel my work" path, it takes a person at the client's cancel: the work's name, their login token,
checked by the login token checker it's given, and when it arrived.

Gives out:
The same work, moved to the next stage, with every act added to the record. Work that Decide needed
nothing for changes nothing: every later stage gets a "nothing was needed" line, no later stage
runs, and the work finishes. Work someone asked for waits for the client's acceptance before
Release, whatever approved it. Work something happened to start is accepted by SDS's check at
Verify, whatever approved it, and the record names that acceptance as a machine's. When the work
can't go on, it gives out the reason and whether that's an alert. Sending the alert is another
part's job.

A cancel is an entry that names the person at the client who made it, at the stage where the work
stands. The client may cancel work they asked for, or work they or a directive approved, until
Release starts; never work a house rule approved. Cancelled work goes no further, and it isn't
waiting, so it's never past its limit. The path gives one of three answers: stored, refused with its
refusal by name, or couldn't check with a reason.
"""
