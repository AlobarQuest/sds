"""The landlord.

Takes in:
An instance's ask, over HTTP behind the shared proxy, which ends TLS: `POST` to one of the asks'
paths with the instance's landlord credential as a bearer token and a JSON body of the ask's
contract, as the instance's landlord caller states it (`sds.identity_and_secrets.landlord*`): a
short-lived GitHub token for one repository, a deploy of one app at one commit, or a set of one
variable on one app. Its settings (`settings`) come from its environment at start. At each ask it
reads its list of each client's resources (`clients`), the SHA-256 of each client's credential
(`credentials`), and, through its two vendor adapters, the GitHub App's key (`github_app`) and
Coolify's token (`coolify`), each where it's placed. Its tool (`issue_credential`) takes a client's
name, the hashes file, and the path to write a new credential to.

Gives out:
For an ask, the contract's reply: a token for the one repository, started (202, the ask echoed), or
set (200, the value never echoed); the one refusal (403) for a name not on the asking client's own
list; 401 with no detail for a credential it doesn't know; 400 for a body not of its contract; 413
past its cap on a body; and 503 with no detail when a vendor, its list, or its hashes couldn't
check. `/health` gives 200, and `/version` the commit it was built from. Each request writes one
JSON log line to stdout that holds no secret. Its tool writes a new credential to the file given,
for the owner alone, and stores only its SHA-256, which rotates one client's credential alone.

It runs outside every instance, as its own image (`python -m sds.landlord`), and no other area
imports it: its code never ships in an instance.
"""
