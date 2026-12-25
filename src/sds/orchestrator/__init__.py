"""The orchestrator.

Takes in:
One piece of work's identity, what the record holds about it, and the time. From each stage it takes
one outcome and what that stage adds to the record. From each station it takes a reply. It takes
the value of Propose's size limit, checked when it's built. For work a fact started, it takes a
reader of the member's version limits. On the
"cancel my work" path, it takes a person at the client's cancel: the work's name, their login token,
checked by the login token checker it's given, and when it arrived. On the Warden's close path, it
takes the Warden's close: the same three, with a token the checker names the Warden for.

Gives out:
The same work, moved to the next stage, with every act added to the record. Work that Decide needed
nothing for changes nothing: every later stage gets a "nothing was needed" line, no later stage
runs, and the work finishes. Work someone asked for waits for the client's acceptance before
Release, whatever approved it. Work something happened to start is accepted by SDS's check at
Verify, whatever approved it, and the record names that acceptance as a machine's. Work whose failed
Verify line says the proposal is out of date ends: Release and Watch and report each get a "nothing
was needed" line, no further round runs, and there's no alert. Work a fact started whose dependency
update is past the client's version limit ends at Propose: no proposal version is kept, Propose and
every later stage get a "nothing was needed" line that says the version limit stops it, and there's
no alert. Limits that can't be read or checked leave the work at Propose, refused, until its time
limit raises it. Work whose "nothing was needed" line at Make says the install changed nothing and
the dependency was already at the approved version ends quietly at Make, in any round: Verify and
Release each get a "nothing was needed" line, and there's no alert (D-165). When the work can't go
on, it gives out the reason and whether that's an alert. Sending the alert is another part's job.

While SDS doesn't take change requests (`sds.intake.change_requests`), work a person at the client
asked for is refused at Intake, or at Propose, Decide, or Make when it was past Intake already: that
stage's line says nothing was needed, with the reason, every later stage gets its line, and the work
finishes, with no model called and no alert.

At Propose, it reads the model's draft from the stored reply, with Propose's draft reader and the
size limit's value its caller gives, and adds one entry: proposal version 1, by the model; or the
request's coming to the Warden, called by the model or by the size check. A refused draft stops the
work, for a reason in fixed words, and the reply stays in the record.

A request that's too big, too vague, or not offered comes to the Warden at Propose. Its entry names
the case, and names a model or a module as who called it. Such work gets no line at Propose and
doesn't move: each step answers that it came to the Warden, which is an alert, and it stays under
Propose's time limit, until the Warden closes it. Sending it on isn't built.

A cancel is an entry that names the person at the client who made it, at the stage where the work
stands. The client may cancel work they asked for, or work they or a directive approved, until
Release starts; never work a house rule approved. Work cancelled before Make goes no further, and
it isn't waiting, so it's never past its limit. Work cancelled at Make or later goes on to Watch and
report, which deletes its round branches (D-148), and only there is it held to a limit. A cancel of
work SDS stopped lifts the stop. The path gives one of three answers: stored, refused with its
refusal by name, or couldn't check with a reason.

A close is an entry that names the Warden who made it, at the stage where the work stands, and it's
the only entry the close adds (rule 7). The Warden may close a request that came to them, or work
that SDS raised as stuck, or unfinished work at any stage that SDS stopped or that's past its time
limit, until it's cancelled or closed. A close lifts the stops before it (D-150). The
first of a cancel and a close in the record wins. Work closed before Make goes no further, and it's
never past its limit; work closed at Make or later goes on to Watch and report as cancelled work
does. The close path gives the same three answers as the cancel path.

Work closed or cancelled that SDS then stopped, at Make or later, may be retried by the Warden,
which lifts the stop: Watch and report runs again, and work stopped at an earlier stage goes on to
it, without running that stage again. Or the Warden closes it a second time (D-153), which they may
also do once it's past Watch and report's time limit with no stop. The second close is Watch and
report's account, naming each branch left; it ends the work where it stands, with no stage run and
no call placed, it's never past its limit, and no retry or close after it is taken.

Each station is told the work's name outside the record with its call: its id and its first entry's
time (`work_name`). Every name SDS makes from a work for something outside the record, a launch, an
ask id, or a round's branch, is made from it, so a work that arrives again under a deleted work's id
never takes the old one's.
"""
