"""Propose.

Takes in: A client's request, as Intake stored it in the work's record; or, for work a reported fact
started, the work's `Happened`, the fact's report in the member's record, the declared kinds of
fact, and the proposal texts the reporting module declares for each pair of a kind of fact and a
kind of change. Its stage raises an error by name for work with neither, and gives back nothing that
moves it. Its draft reader takes in a model's reply, the client's name and the member's name from
the work's request, and the size limit's value. Its version limit check takes in a dependency
update, its member, and that member's version limits, which the caller has read.

Gives out:
A proposal: what exactly would change, and what it may touch. For a client's request it's the
restatement that the client approves. Its stage is joined to the orchestrator. With no proposal
version in the round, the stage gives back a call to a model for a draft, which asks in fixed words
and then gives the request's text. With one, it gives back done, with a line that names only the
version's number. It never reads a model's words.

The draft station (`draft_station.DraftStation`) answers the draft call through the model station's
adapter: it sends the fixed words and the call's ask, and replies with a draft the reader doesn't
refuse, or gives no reply yet, recording the try (`DraftTried`) and sending again, told why, up to
the draft's tries (`draft_tries`, a setting), after which the work waits at Propose for its time
limit, and the Warden may retry it, which gives the tries again (`tries_used` counts them). Model
calls at other stages go to the station it's given.

The draft reader, which the orchestrator calls on the stored reply, gives one of three answers: a
proposal version, built with the client and the member it's given, with Propose's tasks for Make
beside it, never in it, which the orchestrator keeps in the record as the version's breakdown
(`BrokenDown`); the work comes to the Warden, with the case and who called it, a model by
its flag or the size check, a module, by its count; or refused, for a reason by name that repeats
nothing the reply held.

The version limit check gives out what it found, for `run_check`: one dependency update examined,
and one problem for each limit that names the dependency exactly and whose three numbers the new
version's equal or pass, its pre-release part ignored. It passes or fails; an unread store of limits
is the caller's couldn't check. A limit for another member is the caller's mistake.

A proposal version holds its kind of change for work that came in because something happened,
written by a module, and none for a request. For a dependency update it can hold the dependency
too: its name, its old version, and its new version, also written by a module, and none otherwise.
A model never says either, so the draft reader refuses a draft that holds one, and every version it
builds holds neither.

For work a fact started, `from_a_fact` builds the version, which the orchestrator writes before the
stage runs, by the module that reported the fact: the declared text for the fact's kind of fact and
the work's kind of change, filled with the fact's values by `string.Template`, what it may touch
listed from the values by the declared function, the kind the work's `Happened` names, and the
dependency from the three values the text names for it, when it names them, and the advisory from
the two it names for that, for house rule 7's patch. When the new version's value says no version
is published, nothing is built, and the reason says so. No model is asked and no size check counts
it. Where the record disagrees with itself or the declarations, it gives a
reason by name in fixed words, which repeats no value or filled text. Run on such work with no
version stored, the stage raises an error that says the orchestrator writes it first.

It holds a proposal version, the content that the client approves, and that content's fingerprint;
the stage, its draft call, and the size check's name; the draft reader; the draft station; the
dependency's and the advisory's types; the proposal texts' type and the builder of a fact's
version; the draft's refusals and the check of its tasks; and the size limit's and the draft's
tries' declarations, which the instance's start reads (`sds.instance.the_instances_settings`).
The proposal texts for npm's kinds of fact are Intake's (`npm_texts`).

For a rotation of one of SDS's own secrets, `rotation` builds the version from the work's
`SecretToRotate` alone, by the module that reported it: declared texts, what it may touch the one
secret, the kind, the client, and no member. The orchestrator writes it before the stage runs, and
for an exposed secret Propose's done line tells the client (rule 24).
"""
