"""Identity and secrets.

Takes in:
A secret's value as text; a client's name for one of its secrets, with the store that serves that
client; for a write, a client's name for one of its secrets and a secret's value, with the writer
that serves that client; for a rotation's temporary secret, the work, the name of the client's
secret it rotates, the temporary secret's ID once it's made, and, for a create or a write, a
secret's value, with the temporary secrets' part that serves that client; the credential a machine
caller presents, with the instance's list of known machine credentials, each a fingerprint and the
instance or module it stands for; the credential Change Manager presents, with the fingerprints of
the one or two credentials that open the instance's paths; and a command's arguments and
environment.

Gives out:
A secret's value that never shows as text, its fingerprint, and text with held values scrubbed; a
read of one secret: the value, not there, or couldn't check; a write of one secret: written, refused
with a reason, or couldn't check with a reason, no reason holding the value; for a temporary secret,
created with its ID, its value, written, or deleted; refused with a reason; not there, for a delete
of an ID the store can't read; or couldn't check with a reason, no reason holding the value sent;
the instance or module a machine caller is, or a refusal; whether Change Manager's credential opens
the instance's paths, yes or no, never who acted; and a command whose arguments hold no secret's
value.

The outbound guard takes a request with the caller's permit, and gives out the reply or a refusal:
it sends only what the permit allows, puts a credential only in the Authorization header and a
second secret only in the header its caller names, and follows no redirect.

The login token checker takes, for one instance, the login service's issuer, the address of the
keys it publishes, the one audience its tokens are made for, the one login it accepts, and the kind
of person it checks for, a person at the client or the Warden; then, for each check, a signed login
token as a secret's value. It gives out who it is (that kind of person, named by that login), a
refusal naming which of D-106's checks failed, or couldn't check with a reason. The login is the
token's `sub` claim, which the login service gives as a user's stable identifier.

The secret store module calls the landlord, and is the only part that has the instance's landlord
credential: given the landlord's name for one of the client's repositories and the repository it's
expected to stand for, it gives out a short-lived GitHub token for that repository, refused with a
reason, or couldn't check with a reason. The store module also asks the landlord to deploy one of
the client's apps at a commit, given the landlord's name for the app and the commit, and gives out
started, refused, or couldn't check. The store module also asks the landlord to set one named
variable of one of the client's apps, given the landlord's name for the app, the variable's name,
and its value, and gives out set, refused, or couldn't check, never the value. The store module
also asks the landlord to start a launch for one of the client's repositories, given the work,
round, and number that name it, a pinned image, a commit, and its limits, giving out started with
the launch's name and expiry, ended, refused, or couldn't check; to remove one of the client's own
launches, given its name, giving out removed, already gone, refused, or couldn't check; to run one
command, an argument list, as a numbered step in one of the client's own launches, within a time
limit, giving out finished with its exit code or timed out, its output, whether that was cut, and
whether the launch's network was open or closed, still running, gone, refused, or couldn't check;
to close a launch's network for good, giving out closed, gone, refused, or couldn't check; to read
a launch's changed files out, giving out read with each file written or removed and each path it
can't write, still running, gone, refused, or couldn't check; and to write the round writer's
changes, each a regular file written or a path removed, as a numbered step in one of the client's
own launches, giving out written, still running, path refused with the path, gone, refused, or
couldn't check, never a file's content.

The placed file (`placed_file`) takes the path where the landlord placed one secret value (the
instance's landlord credential, its Bitwarden token, or Change Manager's credential) and, at each
ask, reads it anew, keeping nothing but the path; it gives out the value, not there, or couldn't
check with a reason that never names the value or the path. The landlord caller reads its
credential from it at each call, the Bitwarden module reads its token at each login, and Change
Manager reads its credential at each call.

The heartbeat (`heartbeat`) takes the placed file that holds its address, the outbound guard, and,
at each beat, the health of the part that sends it, the landlord or the instance. It sends success,
the failure signal, or nothing, and gives out whether an address is set up, never the address.

The login token check's four settings, which the instance reads: the login service, its published
keys, the client's Change Manager, and the login. The Warden's login token check reads the same
login service and published keys, with the Warden's system-wide view and the Warden's login. From
the read settings and the outbound guard, it gives out the client's checker or the Warden's, or a
refusal that names the setting the checker refuses and never its value. Given the six read
together, it gives out nothing when the Warden's view and login differ from the client's Change
Manager and login, or a refusal that names both settings of each equal pair and never a value.

The rotation (`rotation`) of a secret SDS makes for itself, first Change Manager's credential, takes
the client's store, writer, and temporary secrets' part, the landlord's place ask for Change
Manager's container, the instance's listing of Change Manager's credential
(`ChangeManagerCredential` gives `relist`, so the paths take both values during the switch, then the
new one alone), a probe of whether a value opens the instance's paths, and Change Manager's health
read. Its five steps, asked by the secret store module as calls (`rotation_call`), make the new
value in a temporary secret, check the switch can go ahead, switch with rule 16's checks at once and
put the old value back when one doesn't pass, confirm Change Manager stayed healthy, and delete the
temporary secret. Each gives done, failed, refused, the old value isn't back, or couldn't check,
with why in fixed words and never a value. `rotation_steps` is how a stage asks a step and reads its
reply, and `rotation_record` where the temporary secret's ID is read from the work's record.
`rotation_listing` lists what the instance takes: from its start, both values the record names while
a rotation hasn't ended, and otherwise the secret's value alone.
`secret_ages` takes a client's name for one of its secrets and gives when its value last changed,
not there, or couldn't check.

A put-back (`put_back`) of Change Manager's credential, when the instance refuses what Change
Manager holds, takes the client's store, the record's works, the landlord's place ask, Change
Manager's own check, and the Warden's stop. It places the store's value again and gives what the
fresh check then came to, or why it didn't, in fixed words and never a value. `placing_turn` keeps
it and a rotation's switch apart: a switch gets no reply yet while a put-back is under way, for
three minutes after a place that got no answer, and for three from a process's first switch.

The secret inventory (`inventory`) is the one list of the instance's secrets: each one's name, its
kind, whether the store reads it by name or the landlord places it, the modules that use it, and
where its value is placed, never a value. Code that asks the store for a secret takes its name from
there. `secret_ids` takes the instance's settings' map of secret names to Bitwarden IDs and gives
passed; failed, naming each name missing, not listed, or whose ID isn't a UUID; or couldn't check
when the map can't be read."""
