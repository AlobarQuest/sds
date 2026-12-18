"""The landlord's contract for creating a member's app, stated here once. What the three creates
share, the answer, the network, and the limits, is in `landlord_create_reply`.

- The ask: one `POST` to `CREATE_APP_PATH` with the body `{"resource", "repository", "branch",
  "network", "port", "cpu_millicores", "memory_mib", "domains"}` and nothing else. The app is built
  from the repository the landlord names `repository`, one on the client's list, at `branch`, a
  branch's name (`BRANCH`, at most `LONGEST_BRANCH` characters, with no `..`, `//`, or `@{`), and
  serves on `port`, from 1 to 65535, at its public `domains`, each one of its client's apps'
  hosts. The network is the client's apps network.
"""

import re
from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.landlord_create_reply import (
    DOMAINS_KEY,
    LIMITS_KEYS,
    PORT_KEY,
    check_limits,
    check_port,
    check_texts,
    checked_domains,
    limits_body,
)
from sds.identity_and_secrets.landlord_launch import REPOSITORY_KEY
from sds.identity_and_secrets.landlord_replies import RESOURCE

CREATE_APP_PATH: Final = "/v1/create-app"
BRANCH_KEY: Final = "branch"
BRANCH: Final = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*")
LONGEST_BRANCH: Final = 255
APP_KEYS: Final = frozenset(
    {RESOURCE, REPOSITORY_KEY, BRANCH_KEY, PORT_KEY, DOMAINS_KEY, *LIMITS_KEYS}
)


@dataclass(frozen=True)
class AppAsk:
    """What one ask to create a member's app names. Every value but a name is checked here and
    raises `ValueError`."""

    resource: str
    repository: str
    branch: str
    network: str
    port: int
    cpu_millicores: int
    memory_mib: int
    domains: tuple[str, ...]

    def __post_init__(self) -> None:
        check_texts(self.resource, self.repository, self.network)
        if not is_a_branch(self.branch):
            raise ValueError("a branch is a branch's name, as git allows one")
        check_port(self.port)
        check_limits(self.cpu_millicores, self.memory_mib)
        # The body gives a list; the ask holds a tuple, so two asks alike compare equal.
        object.__setattr__(self, "domains", checked_domains(self.domains))

    def names(self) -> tuple[str, ...]:
        return (self.resource, self.repository, self.network)

    def body(self) -> dict[str, object]:
        return {
            RESOURCE: self.resource,
            REPOSITORY_KEY: self.repository,
            BRANCH_KEY: self.branch,
            PORT_KEY: self.port,
            DOMAINS_KEY: list(self.domains),
            **limits_body(self.network, self.cpu_millicores, self.memory_mib),
        }


def is_a_branch(branch: object) -> bool:
    return (
        isinstance(branch, str)
        and len(branch) <= LONGEST_BRANCH
        and BRANCH.fullmatch(branch) is not None
        and not any(part in branch for part in ("..", "//", "@{"))
        and not branch.endswith(("/", ".", ".lock"))
    )
