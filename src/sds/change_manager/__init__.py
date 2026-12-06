"""Change Manager.

Takes in:
The record, read through the instance's path for reading it, and a client's answer, with the
client's signed login token. Its caller (`caller`) takes the instance's address, the outbound
guard, and Change Manager's credential, good only at that instance; each call takes the person's
login token. Its settings (`settings`) take the configuration file's path. Its sign-in
(`sign_in`) is built from those settings and the outbound guard (`sign_in_parts`), with the login
service's two sign-in addresses, and keeps its pending sign-ins in memory (`pending_sign_ins`); its
finish takes the login service's callback: the callback's state, the browser's state, and the
one-use code. Its application is given the sign-in's parts, its pending sign-ins, and its
sessions (`sessions`), whose clock gives epoch seconds; its sign-in's routes (`sign_in_routes`)
take the browser's start, the login service's callback with its query and the state cookie, and a
sign-out with the session cookie.

Gives out:
One answer for one proposal version, approve or refuse, with a reason if the client gives one,
written to the record through the instance's path for adding an answer; and a client's acceptance
of work they asked for, or that they don't accept it, with a reason if they give one. Its
caller gives the client's works as the record holds them, each version's fingerprint computed from
its content, and for each call one of three answers: stored (or the works), refused naming the
refusal, or couldn't check. Its settings give each one, checked, or a refusal that names each bad
one; its application (`application`) gives whether the process is live and which build it runs,
and for an exception nothing else answers, a 500 in the one error shape with the request id and
one log line naming the exception's type, with no alert.
Its sign-in's start gives the browser's address at the login service and the sign-in's state, or
couldn't check; its finish gives the person's signed login token and when it expires, refused
naming what was refused, or couldn't check. Its sign-in's routes give the browser a 303 to the
login service with the state cookie, or a 503; for the callback, a 303 to `/` with a new session's
cookie, a 403 refused, or a 503 couldn't check, each in the one error shape and clearing the state
cookie; and for a sign-out, a 303 to `/` clearing the session cookie. A session holds the person's
login token until it ends, and gives it to whatever holds the session's id.

It runs outside the instance, as its own image, and holds nothing but sessions.
"""
