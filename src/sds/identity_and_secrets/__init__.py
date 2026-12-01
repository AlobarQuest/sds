"""Identity and secrets.

Takes in:
A secret's value as text; a client's name for one of its secrets, with the store that serves that
client; the credential a machine caller presents, with the instance's list of known machine
credentials, each a fingerprint and the instance or module it stands for; and a command's arguments
and environment.

Gives out:
A secret's value that never shows as text, its fingerprint, and text with held values scrubbed; a
read of one secret: the value, not there, or couldn't check; the instance or module a machine
caller is, or a refusal; and a command whose arguments hold no secret's value.

The outbound guard takes a request with the caller's permit, and gives out the reply or a refusal:
it sends only what the permit allows, puts a secret's value only in the Authorization header, and
follows no redirect.
"""
