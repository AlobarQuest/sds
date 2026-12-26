"""What the client approved, as the Warden gives it to the command that moves an app (`move_app`):
one JSON object with exactly these keys, checked whole before any of it is used (rule 30).

- `client`, the landlord's name for the client;
- `list_fingerprint`, the takeover's list's, and `proposal_fingerprint`, that of the onboarding the
  client approved, each a SHA-256;
- `app`, and each of `databases`: its `uuid` in the hosting, and the `name` the landlord gives it.

`ApprovalError` says what's wrong, and never repeats a value.
"""

from dataclasses import dataclass
from typing import Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.landlord.moves import is_a_sha256
from sds.landlord.take_over_refusals import Asked

KEYS: Final = frozenset({"client", "list_fingerprint", "proposal_fingerprint", "app", "databases"})
NAMED_KEYS: Final = frozenset({"name", "uuid"})
# More than any approval takes.
LARGEST: Final = 256 * 1024


class ApprovalError(Exception):
    """The approval file isn't one to act on."""


@dataclass(frozen=True)
class Named:
    """An app or a database, by the landlord's name for it and its uuid."""

    name: str
    uuid: str


@dataclass(frozen=True)
class Approval:
    client: str
    list_fingerprint: str
    proposal_fingerprint: str
    app: Named
    databases: tuple[Named, ...]

    @property
    def each(self) -> tuple[Named, ...]:
        return (self.app, *self.databases)

    @property
    def asked(self) -> Asked:
        """What the takeover's list is made for."""
        return Asked(self.client, self.app.uuid, tuple(each.uuid for each in self.databases))


def approval_from(given: bytes) -> Approval:
    held = object_from(given) if len(given) <= LARGEST else None
    if held is None:
        raise ApprovalError("the approval isn't one JSON object that names each key once")
    if set(held) != KEYS:
        raise ApprovalError(f"the approval's keys aren't just {', '.join(sorted(KEYS))}")
    client, databases = held["client"], held["databases"]
    if not isinstance(client, str) or not is_a_name(client):
        raise ApprovalError("client: it isn't a lowercase name")
    if not isinstance(databases, list):
        raise ApprovalError("databases: it isn't a list")
    approval = Approval(
        client=client,
        list_fingerprint=_fingerprint(held, "list_fingerprint"),
        proposal_fingerprint=_fingerprint(held, "proposal_fingerprint"),
        app=_named(held["app"], "app"),
        databases=tuple(_named(each, "databases") for each in databases),
    )
    for key in ("name", "uuid"):
        values = [getattr(each, key) for each in approval.each]
        if len(set(values)) != len(values):
            raise ApprovalError(f"the approval gives a {key} twice")
    return approval


def _fingerprint(held: dict[str, object], key: str) -> str:
    given = held[key]
    if not isinstance(given, str) or not is_a_sha256(given):
        raise ApprovalError(f"{key}: it isn't a SHA-256 in lowercase hex")
    return given


def _named(given: object, at: str) -> Named:
    if not isinstance(given, dict) or set(given) != NAMED_KEYS:
        raise ApprovalError(f"{at}: one doesn't give just a name and a uuid")
    name, uuid = given["name"], given["uuid"]
    if not is_a_name(name) or not is_a_name(uuid):
        raise ApprovalError(f"{at}: a name or a uuid isn't a lowercase name")
    return Named(name, uuid)
