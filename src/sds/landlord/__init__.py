"""The landlord.

Takes in:
An instance's ask, over HTTP behind the shared proxy, which ends TLS: `POST` to one of the asks'
paths with the instance's landlord credential as a bearer token and a JSON body of the ask's
contract, as the instance's landlord caller states it (`sds.identity_and_secrets.landlord*`): a
short-lived GitHub token for one repository, a deploy of one app at one commit, a set of one
variable on one app, a secret value to place in one app's container, one of the six launch asks
(start, write, run, close its network, read out, and remove), or one of the three onboarding asks
(create a member's app, its database, or the client's Change Manager, `create_asks`). Its settings
(`settings`) come from its environment at start. At each ask it reads its list of each client's
resources and share (`clients`), the SHA-256 of each client's credential (`credentials`), its record
of each launch and each resource it created (`journal`, `created`), and, through its vendor
adapters, the GitHub App's key (`github_app`), a member's code (`members_code`), Coolify's token
(`coolify`), each where it's placed, and Docker over its socket (`docker`). Its tool
(`issue_credential`) takes a client's name, the hashes file, and the path to write a new credential
to.

Gives out:
For an ask, the contract's reply: a token for the one repository, started (202, the ask echoed),
set or placed (200, the value never echoed), a launch's answer (`launch_asks`), or created (200,
the name); the one refusal (403) for a name not on the asking client's own list or a launch it
didn't create for that client, and a create's refusal for limits past the client's share;
401 with no detail for a credential it doesn't know; 400 for a body not of its contract; 413 past
its cap on a body; and 503 with no detail when a vendor, its list, its record, its hashes, the
client's share, or the firewall's probe couldn't check. `/health` gives 200, and `/version` the
commit it was built from. Each request writes one JSON log line to stdout that holds no secret. Its
reaper (`reaper`) removes each launch past its time limit. Its tool writes a new credential to the
file given, for the owner alone, and stores only its SHA-256, which rotates one client's credential
alone.

It runs outside every instance, as its own image (`python -m sds.landlord`), and no other area
imports it: its code never ships in an instance.
"""
