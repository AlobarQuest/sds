"""Change Manager.

Takes in: The record, read through the instance's path for reading it, and a client's answer, with
the client's signed login token. Its caller (`caller`) takes the instance's address, the outbound
guard, and where Change Manager's credential, good only at that instance, is placed, which it reads
once at each call; each call takes the person's login token. Its settings (`settings`) take the
configuration file's path. Its entry point (`run`), the console script `sds-change-manager`, takes
`--settings`, the build's commit where the image writes it, and Change Manager's credential where
the landlord places it. Its sign-in (`sign_in`) is built from those settings and the outbound guard
(`sign_in_parts`), with the login service's two sign-in addresses, and seals each pending sign-in
for the browser (`pending_sign_ins`); its finish takes the login service's callback: the state, the
browser's sealed sign-in, and the one-use code. Its application is given the sign-in's parts, its
pending sign-ins, and its sessions (`sessions`), whose clock gives epoch seconds, and its caller;
its sign-in's routes (`sign_in_routes`) take the browser's start, with the page to return to
(`own_pages`), the login service's callback with its query and the state cookie, and a sign-out with
the session cookies and its `Origin`. Its pages (`page_routes`) take the session cookie, a work's
name and a version's number in the path, and an answer form (`answer_form`): a fingerprint, approve
or refuse, and a reason or none, with its `Origin`; a work's name and a round in the path, and an
acceptance form (`acceptance_form`): accept or don't accept, and a reason or none, with its
`Origin`; and a member's name in the path, and an answer form to its onboarding, with its `Origin`
(`onboarding_pages`, D-174); a change's form (`directive_pages`): a member, a directive or a version
limit, set or remove, the version to stay below, and how many changes the page showed, with its
`Origin`; and the mark's form, an exposed credential's notice by name, with its `Origin`
(`exposure_pages`). The Warden's sign-in and pages (`wardens_view`) take the same of the Warden: a
sign-in as the Warden's view, with its own pending sign-ins and sessions, and the Warden's session
cookie. An act on a work takes the work's name in the path, how many entries the page showed too for
the Warden's, and a form with one box, ticked (`act_forms`), with its `Origin`: the client's cancel,
and the Warden's close, retry, and lift. The Warden's switch of a house rule takes a member, house
rule 4 or 5, on or off, a reason, and how many switches the page showed, with its `Origin`
(`house_rule_pages`). Each form with typed text has a way back, which takes that text and what names
the form, with its `Origin`, and no choice (`typed_text`).

Gives out: Each work by its member, or, for the client's instance's own work, which names no member,
such as a rotation, as the client's instance (`page_text.THE_CLIENTS_INSTANCE`). One answer for one
proposal version, approve or refuse, with a reason if the client gives one, written to the record
through the instance's path for adding an answer; and a client's acceptance of work they asked for,
or that they don't accept it, with a reason if they give one; the client's change to a directive or
a version limit; the client's cancel of a work; the Warden's close or retry of a work, or lift of
its hold; and the Warden's switch of a house rule for a member. Its caller gives a page of the
client's works, one work as the record holds it, one onboarding, or what's in force for each member,
each version's fingerprint computed from its content, and for each call one of three answers: stored
(or what was read), refused naming the refusal, or couldn't check. Its settings give each one,
checked, or a refusal that names each bad one; its application (`application`) gives whether the
process is live and which build it runs, and the build's commit at `/version`, and for an exception
nothing else answers, a 500 page and one log line naming the exception's type, with no alert. An
address it doesn't have, a method it doesn't take, a request it can't read, and that 500 are each a
page in fixed text with the request id behind a closed control (`error_pages`); only the health
paths' own answers are JSON. Its sign-in's start gives the browser's address at the login
service and the sign-in, sealed; its finish gives the person's signed login token and when it
expires, refused naming what was refused, or couldn't check. Its sign-in's routes give the browser a
303 to the login service with the state cookie; for the callback, a 303 with a new session's cookie
to the page the person was on, or home, or a 403 page refused, or a 503 page couldn't check, each
clearing the state cookie; and for a sign-out, a page that says so and clears the session cookies,
which goes on to the login service's own sign-out where the settings name it, or says that the login
service may still be signed in; or a 403 page from another origin. A session holds the person's
login token until it ends, and gives it to whatever holds the session's id. Its pages (`pages`) give
HTML: signed out, a link to sign in, or a 401; signed in, every work waiting for the client's
answer, the client's works newest first, a page at a time, and the unread ones, and one work's page
with each proposal version's parts in words (`version_shown`), what happened, a sentence for each
entry (`entry_text`), and the answer form only where the client may answer; and, where the client
may accept the round the work stands in, a form to accept it and one not to accept it with a reason;
each onboarding proposed, listed on the client's home, and its page with the footprint in plain
words, what's missing, each feature's readiness, and the client's answer, or the answer form while
it has none; each member's directives, version limits, and switched-off house rules, with the forms
that change them (`directive_routes`); and each exposed credential SDS can't rotate, listed on the
client's home with how many times it was raised, and the form to mark it rotated while no one has,
or who marked it. An answer, an acceptance, or a mark gives a 303 to the page it was given on when
it's stored, or a page in fixed text (`page_text`): refused, the version changed or the work moved
on, the form refused, or it can't tell whether it was recorded. A page that says a form wasn't taken
holds the text the person typed in it, once that was read, with a button back to the form, which
opens its page read afresh with the text in its boxes and sends nothing to record. A login the
instance refuses ends the session and clears its cookie. Signed in as the Warden, the Warden's pages
give the client's works the same way, with whom each waits for, one work with its record, one
onboarding proposed with the client's answer, and what's in force for each member, read through the
instance's Warden's reads. A work's page has the form of each act its reader may do to it now, and
no other; the Warden's has none that answers, approves, accepts, or changes a directive or a version
limit. The page of what's in force has the form that switches each house rule off or on again, with
the last switch's reason, which the client's page doesn't show.

Its entry point refuses to start, in one JSON log line and exit code 2, on a bad setting, naming
it, or with no commit; otherwise it serves the application with uvicorn.

It runs outside the instance, as its own image, and holds nothing but sessions and the keys,
made in memory as it starts, that seal the pending sign-ins. It keeps nothing a person typed: only
the page in their browser holds that.
"""
