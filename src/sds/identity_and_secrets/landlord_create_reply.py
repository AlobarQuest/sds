"""What the landlord's three onboarding asks share, stated here once: create a member's app
(`landlord_create_app`), its database (`landlord_create_database`), and the client's Change Manager
(`landlord_create_change_manager`). What every ask shares, the name and the refusals, is in
`landlord_replies`; the limits' keys and bounds are the launch's, in `landlord_launch`.

- The ask: one `POST` to the ask's path with its body, the keys its file names and nothing else.
  Each names the new resource (`RESOURCE`), the client's network it goes on (`NETWORK_KEY`), each a
  landlord's name, and its CPU and memory limits, each a whole number from 1 to the contract's
  most. A name of another shape is refused, `not_a_name`, before anything is sent; any other value
  of another shape is the caller's mistake and raises `ValueError` before anything is sent.
- An app and a Change Manager also name their public domains (`DOMAINS_KEY`): a list of at least
  one host, each once, each a lowercase DNS name with no scheme and no port. The landlord serves
  each over HTTPS alone, plain HTTP redirected to it; a scheme, `http://` or `https://`, is the
  caller's mistake.
- `200`: created. Exactly `{"resource": "<name>"}`, the name asked, which the landlord now has on
  the client's list for its later asks. Asking again with the same name answers the same, and
  creates nothing second (rule 21).
- `403`: refused, exactly `{"refused": <refusal>}`: `not_on_the_list` for a network, a repository,
  or a domain not the client's, or a name the client can't have; `over_share` for limits that
  would take the client past its share of the server (D-155).
- Anything else couldn't check, and the landlord's text never reaches a reason.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn, Protocol

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import (
    CPU_KEY,
    MEMORY_KEY,
    MOST_CPU_MILLICORES,
    MOST_MEMORY_MIB,
    check_rest,
    check_whole,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
    is_a_name,
)
from sds.identity_and_secrets.outbound import HOST

CREATED_STATUS: Final = 200
NETWORK_KEY: Final = "network"
PORT_KEY: Final = "port"
DOMAINS_KEY: Final = "domains"
LARGEST_PORT: Final = 65535
LIMITS_KEYS: Final = frozenset({NETWORK_KEY, CPU_KEY, MEMORY_KEY})
# The refusals a create's 403 may give; `not_a_name` is the caller's alone.
LANDLORDS_REFUSALS: Final = frozenset({Refusal.NOT_ON_THE_LIST, Refusal.OVER_SHARE})


class Create(Enum):
    CREATED = "created"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class CreateAnswer:
    """Created gives the resource's name; refused gives the refusal; couldn't check gives a
    reason. Each gives nothing else."""

    answer: Create
    resource: str | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Create) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Create`, and its reason is text")
        created = self.answer is Create.CREATED
        if is_a_name(self.resource) is not created or (not created and self.resource is not None):
            raise ValueError("created gives the resource's name; the others give none")
        check_rest(self.answer is Create.REFUSED, self.answer is Create.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


class CreateAsk(Protocol):
    """What each create's ask gives its caller and the landlord."""

    @property
    def resource(self) -> str: ...

    def names(self) -> tuple[str, ...]:
        """Every landlord's name the ask holds, the resource's first."""
        ...

    def body(self) -> dict[str, object]: ...


def limits_body(network: str, cpu_millicores: int, memory_mib: int) -> dict[str, object]:
    """The body's network and limits, under the contract's keys."""
    return {NETWORK_KEY: network, CPU_KEY: cpu_millicores, MEMORY_KEY: memory_mib}


def check_limits(cpu_millicores: object, memory_mib: object) -> None:
    check_whole(cpu_millicores, "a resource's CPU millicores", MOST_CPU_MILLICORES)
    check_whole(memory_mib, "a resource's memory in MiB", MOST_MEMORY_MIB)


def check_port(port: object) -> None:
    check_whole(port, "a port", LARGEST_PORT)


def checked_domains(domains: object) -> tuple[str, ...]:
    """`domains` as a tuple, given as a list or a tuple of at least one host, each once, each a
    lowercase DNS name with no scheme and no port; else `ValueError`, which repeats none."""
    if not isinstance(domains, list | tuple) or not domains:
        raise ValueError("a resource's domains are a list of at least one host")
    given = tuple(domains)
    if not all(type(each) is str and HOST.fullmatch(each) is not None for each in given):
        raise ValueError("a domain is a lowercase DNS name, with no scheme and no port")
    if len(set(given)) != len(given):
        raise ValueError("a resource names each of its domains once")
    return given


def check_texts(*given: object) -> None:
    """Raises `ValueError` unless each of `given` is text; a name's shape is checked by whoever
    sends the ask."""
    if not all(isinstance(each, str) for each in given):
        raise ValueError("a name is text")


def create_answer_from(status: int, body: bytes, resource: str) -> CreateAnswer:
    """The answer the landlord's reply gives to the ask to create `resource`."""
    if status == CREATED_STATUS:
        if object_from(body) != {RESOURCE: resource}:
            return couldnt_create("the landlord's created isn't exactly the name asked")
        return CreateAnswer(Create.CREATED, resource=resource)
    if status == REFUSED_STATUS:
        refusal = _refusal(object_from(body))
        if refusal is None:
            return couldnt_create("the landlord's 403 reply isn't one of the contract's refusals")
        return CreateAnswer(Create.REFUSED, refusal=refusal)
    return couldnt_create(f"the landlord answered {status}, which its contract doesn't name")


def _refusal(given: Mapping[str, object] | None) -> Refusal | None:
    if given is None or set(given) != {REFUSED_KEY}:
        return None
    for refusal in LANDLORDS_REFUSALS:
        if given[REFUSED_KEY] == refusal.value:
            return refusal
    return None


def couldnt_create(reason: str) -> CreateAnswer:
    return CreateAnswer(Create.COULDNT_CHECK, reason=reason)
