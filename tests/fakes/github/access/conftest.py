"""What an installation token of the fake GitHub allows: the repositories and the permissions it was
issued for, each request needing the one GitHub's REST and GraphQL references give for it. Write
holds read. A request with no permission stated here is one the fake doesn't know."""

import json
from dataclasses import dataclass

from sds.identity_and_secrets.outbound import Reply

# What a person gives the GitHub App when they create it (`docs/operations/server-run.md`). A token
# holds no more.
THE_APPS = {
    "contents": "write",
    "pull_requests": "write",
    "checks": "read",
    "statuses": "read",
    "administration": "read",
    "metadata": "read",
}
LEVELS = ("read", "write")
BAD_CREDENTIALS = Reply(401, b'{"message": "Bad credentials"}')
NOT_FOUND = Reply(404, b'{"message": "Not Found"}')
FORBIDDEN = Reply(403, b'{"message": "Resource not accessible by integration"}')
NOT_GRANTED = Reply(
    422,
    b'{"message": "The permissions requested are not granted to this installation."}',
)
READS_CODE, WRITES_CODE = ("contents", "read"), ("contents", "write")
READS_THE_RULE = ("administration", "read")


@dataclass(frozen=True)
class Access:
    """One token's: its repositories, each as `owner/name`, and its permissions."""

    repositories: frozenset[str]
    permissions: dict[str, str]

    def allows(self, needed):
        name, level = needed
        held = self.permissions.get(name)
        return held is not None and LEVELS.index(held) >= LEVELS.index(level)


def the_apps_own(*repositories):
    """The access of a token with all the App has, for the repositories."""
    return Access(frozenset(each.full_name for each in repositories), dict(THE_APPS))


def is_granted(permissions):
    """Whether the App has each of the permissions a token is asked for with."""
    whole = Access(frozenset(), THE_APPS)
    return all(whole.allows(each) for each in permissions.items())


def needed_for(method, asked):
    """The permission a request on a repository needs, by its path after the repository's, or None
    for a request with none stated."""
    if method == "GET":
        return _to_read(asked)
    if asked.startswith("git/"):
        return WRITES_CODE
    if (method, asked) == ("POST", "pulls"):
        return ("pull_requests", "write")
    if method == "PUT" and asked.startswith("pulls/") and asked.endswith("/merge"):
        return WRITES_CODE
    return None


def _to_read(asked):
    kind, _, rest = asked.partition("/")
    if kind == "":
        return ("metadata", "read")
    if kind == "commits" and rest.endswith("/check-runs"):
        return ("checks", "read")
    if kind == "branches" and "/protection" in rest:
        return READS_THE_RULE
    if kind in ("git", "contents", "compare", "commits", "branches", "tarball"):
        return READS_CODE
    return {"pulls": ("pull_requests", "read"), "actions": ("actions", "read")}.get(kind)


def refusal(access, repository, method, asked):
    """GitHub's refusal of a request on `repository`, a full name, by a token with `access`, or
    None: the one answer for a repository that isn't there covers one the token isn't for."""
    if access is None:
        return BAD_CREDENTIALS
    if repository not in access.repositories:
        return NOT_FOUND
    needed = needed_for(method, asked)
    return None if needed is None or access.allows(needed) else FORBIDDEN


def graphql_refusal(access, repository, *, writes):
    """GitHub's refusal of a GraphQL request on `repository`, which it gives in a 200, or None."""
    if access is None:
        return BAD_CREDENTIALS
    if repository not in access.repositories:
        return _graphql_error("NOT_FOUND", "Could not resolve to a Repository.")
    if access.allows(WRITES_CODE if writes else READS_CODE):
        return None
    return _graphql_error("FORBIDDEN", "Resource not accessible by integration")


def _graphql_error(kind, message):
    body = {"data": None, "errors": [{"type": kind, "message": message}]}
    return Reply(200, json.dumps(body).encode())
