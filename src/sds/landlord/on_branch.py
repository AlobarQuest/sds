"""Whether a commit is on the branch the hosting deploys an app from, which the deploy and migrate
asks check before they deploy, fetch, build, or run anything. The landlord checks on its own
knowledge (D-126), never on what an instance sends: the branch and the repository are the
hosting's for the app, the repository must be on the asking client's list, and GitHub's compare,
with the landlord's own GitHub App token for that one repository, says whether the commit is the
branch's head or behind it. A commit behind the head is on the branch, since the landlord can't
know a retry's order; Release keeps its own check of the head (D-147).

The caller reads the branch from the hosting: a migration in the same read that gives what it
builds, so the commit checked is built from the branch checked. A read that fails raises
`VendorFailed`, couldn't check, and is never taken as on the branch.
"""

from sds.landlord.answers import Answer, off_branch, refused
from sds.landlord.clients import Client, Repository
from sds.landlord.vendors import AppBranch, MembersCode


def on_branch(
    code: MembersCode, client: Client, deployed_from: AppBranch, resource: str, commit: str
) -> Repository | Answer:
    """The `client`'s repository an app is deployed from, when `commit` is on the branch the
    hosting deploys it from, `deployed_from` as the hosting gives it. Otherwise the refusal for
    `resource`: the one refusal for a repository not on `client`'s list, or
    `commit_not_on_branch`."""
    repository = client.repository_named(deployed_from.repository)
    if repository is None:
        return refused(resource)
    if not code.is_on_branch(repository, deployed_from.branch, commit):
        return off_branch(resource)
    return repository
