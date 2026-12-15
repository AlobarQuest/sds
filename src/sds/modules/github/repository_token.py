"""A short-lived GitHub token for the member's one repository, asked of the secret store module at
each call (D-130; rules 23, 30).

Only the secret store module's landlord caller holds the landlord credential. The GitHub module and
the toolchain module ask it for a token for the repository the landlord names `resource`, which it
checks is `repository` (rule 30), and get back only the token. A token is asked for at each call,
handed to the reader or writer built for that call, and kept nowhere else, so it can expire between
calls; that reader or writer puts it only in the Authorization header (rule 23). A token refused or
couldn't check gives none, and the call answers couldn't check with `NO_TOKEN`, which names none of
the landlord's words.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol, runtime_checkable

from sds.identity_and_secrets.landlord import GitHubToken, GitHubTokenAnswer
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.repository import Repository

NO_TOKEN: Final = "the secret store module gave no GitHub token for the repository"


@runtime_checkable
class GitHubTokens(Protocol):
    """What a token needs of the landlord caller."""

    def github_token(self, resource: str, expected: str, now: datetime) -> GitHubTokenAnswer: ...


@dataclass(frozen=True)
class RepositoryToken:
    """The member, its repository, the landlord's name for the repository, where its token is asked
    for, and the clock the token's expiry is checked against. A value of another shape is refused
    with `ValueError`."""

    member: str
    repository: Repository
    resource: str
    tokens: GitHubTokens
    clock: Callable[[], datetime]

    def __post_init__(self) -> None:
        if type(self.member) is not str or not self.member.strip():
            raise ValueError("a repository's token is for one member, by name")
        if type(self.repository) is not Repository:
            raise ValueError("a repository's token is for one GitHub repository")
        if not is_a_name(self.resource):
            raise ValueError("a repository's token names the repository by the landlord's name")
        if not isinstance(self.tokens, GitHubTokens) or not callable(self.clock):
            raise ValueError("a repository's token is asked of the landlord caller, with a clock")

    def token(self) -> SecretValue | None:
        """A token for the repository, asked for now, or None when the landlord gave none."""
        expected = f"{self.repository.owner}/{self.repository.name}"
        answer = self.tokens.github_token(self.resource, expected, self.clock())
        return answer.token if answer.answer is GitHubToken.A_TOKEN else None
