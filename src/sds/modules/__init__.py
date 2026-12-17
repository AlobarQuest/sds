"""Modules.

Takes in:
For the GitHub reader: one repository's owner and name, a short-lived token for it as a secret's
value, the outbound guard to send through, and a timeout; and for each read, the commits, the
check's name, the pull request's number, the branch, and the page limit its caller gives.
For the GitHub writer: the same repository, token, outbound guard, and timeout; and for each write,
the candidate commit Verify checked and the default branch's commit Verify saw.
For the alert sender: one alert-hub's host, its token as a secret's value, the outbound guard to
send through, and a timeout; and for each send, one keyed alert, firing or resolved, with its
severity, title, and message.
For the Bitwarden store: the client it serves, the client's Bitwarden organization and project
IDs, a map from each secret's name to its Bitwarden ID, the access token as a secret's value, and
the Bitwarden API and identity servers' addresses; and for each read, a secret's name.
For the Bitwarden writer: the same parts, except that its project is SDS's own project for the
client, and the set of names in its map it may write; and for each write, a secret's name and the
value to write as a secret's value.
For the Bitwarden temporary secrets: the writer's parts; for each create, the work, the main
secret's name, and the value as a secret's value; and for each read, write, or delete, the work,
the main secret's name, and the temporary secret's ID from the work's record, with the value for a
write.
For the Bitwarden ages: the store's parts; for each read, a secret's name.
For the running-commit read: a member's app's host and path, the outbound guard to send through,
and a timeout.
For the health read: a member's app's health host and path, the outbound guard to send through,
and a timeout.
For the npm toolchain: a member's npm manifest's text and a dependency update's `Dependency`; and
for its spec form read, a dependency's name and a commit, as a module call's ask, and a GitHub
reader for the member's repository; and for the commands a model may run, a member's picks, by name,
from those the npm module declares.
For the model station's check: the commands a work allows, and one command a model asked for, as
the model sent it.
For the npm registry read: the outbound guard to send through, and a timeout; and for each read, a
dependency's name in npm's form.

Gives out:
For each GitHub read, the answer, not there, or couldn't check with a reason: how the check runs of
one name concluded at a commit; whether one commit is an ancestor of another; a pull request's
state, head commit, and merge commit; the workflow runs at a commit; the status checks a
branch's protection requires; and every path a candidate commit changed from a base commit that is
its ancestor, a rename's old and new path both, with a list as long as GitHub's limit of files
couldn't check; and, from the same comparison, each file such a candidate changed, sorted by path,
with its status, a rename's old path, and its patch's lines in order, each hunk header as one marker
without its line numbers, with a file GitHub sends without its patch couldn't check; and each
asked path's mode at a commit, or no mode when the commit's tree doesn't hold it, with a tree GitHub
cut short couldn't check; and npm's manifest at the repository's root at a commit, as its text,
read whole.
For two rounds' line-by-line changes and file modes, the same when the changes are equal whole, each
file's status, paths, and lines in order, and each file either round changed has the same mode at
each round's candidate commit; different when they aren't; and couldn't check when either read
isn't the answer, copies a file, or changes no file, or when a round's modes don't cover a changed
file or its tree disagrees with what it changed.
For each GitHub write, done with the commit the default branch now holds; refused, with why (the
default branch moved, the candidate isn't built on the commit Verify saw, or GitHub refused) and
the reason; already there, with the commit; or couldn't check with a reason. The write is sent at
most once, and a write repeated after it took is already there.
For each alert sent, sent with alert-hub's outcome and the alert's id where it gives one, refused
with a reason, or couldn't send with a reason. A send can be repeated without harm.
For each Bitwarden read, the secret's value; not there, when the map doesn't name it or Bitwarden
answers that it has no secret with its ID that the token can read; or couldn't check with a reason.
The store asks Bitwarden only to log in and to read one secret by ID.
For each Bitwarden write, written; refused, when the writer may not write the name or Bitwarden
answers that it has no secret with its ID that the token can read; or couldn't check with a
reason, which is also the answer for any failure once the update is sent. The writer asks
Bitwarden only to log in, to read the secret by ID, and to update that secret's value, sending its
key and note unchanged, in SDS's own project for the client. It never makes or deletes a secret.
For each temporary secret's create, created with its Bitwarden ID; refused, when the main secret's
name isn't one it may write; or couldn't check with a reason, which is also the answer when more
than one temporary secret for the work and name is found, and for any failure once the create or
write is sent. A create repeated after an earlier one ends makes no second secret: it lists the
organization's secrets' IDs, keys, and projects first, and writes into the one it finds in SDS's
own project for the client; after a create it lists again, and anything but the new secret alone
with its key there is couldn't check. Two creates for the same work and name at the same time can
both answer created with one ID, the secret holding whichever value was written last, or can make
a second secret; one create for each work and name at a time is the caller's to ensure. For each
read, write, or delete by ID: the value, written, or deleted; refused, when the name isn't one it
may write, the ID is a main secret's, or the secret read by that ID
isn't in SDS's own project for the client or isn't the temporary secret for that work and name;
not there, for a delete of an ID the token can't read; or couldn't check with a reason. The
temporary secrets' part asks Bitwarden only to log in, to list, to read one secret by ID, to make
one secret, to update one, and to delete one by ID, and makes, updates, and deletes only in SDS's
own project for the client.
For each Bitwarden age read, when the secret's value last changed, as Bitwarden dates it, with a
zone, never its value; not there; or couldn't check with a reason.
For each running-commit read, sending one GET to the app's host and path with no credential, the
commit the app reports it runs, or couldn't check with a reason.
For each health read, sending one GET to the app's health host and path with no credential, passed
for a 200, failed for any other status, or couldn't check with a reason.
For the npm toolchain, with no call: the form of the dependency's spec, exact, `^`, or `~`;
refused, by a named refusal; or couldn't check with a reason; and the install command that updates
the dependency, keeping its spec's form, as an argument list. For its spec form read, through the
GitHub reader's manifest read: the form, the refusal, no manifest, or couldn't check, as a reply
that never holds the manifest's text. For the commands a model may run, the allowed commands the
picks name, in their order, each an exact argument list, or refused, for picks that aren't distinct
names it declares, in words that repeat no pick.
For the model station's check: allowed, with the command as a tuple of text; refused, in fixed
words; or couldn't check, in fixed words, for a command that isn't the landlord contract's shape.
No answer repeats any argument of the command asked for.
For each npm registry read, sending one GET with no credential to the public registry: the
dependency's latest release version, checked to be the one asked for and SemVer's three numbers,
or couldn't check with a reason that never repeats the reply.
"""
