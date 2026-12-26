"""A database a takeover would take, as its own server describes it, with reads alone: what the list
says of it (`take_over_list`), and what its backup's proof needs (`backup_proof`)."""

import io
from dataclasses import dataclass
from ipaddress import AddressValueError, IPv4Address
from typing import Final

from sds.checks.json_object import list_from, object_from
from sds.landlord.postgres_commands import count_command, failed_reason
from sds.landlord.proof_commands import connected_command, others_command, source_command
from sds.landlord.vendors import DumpingDocker, PastCap, VendorFailed

SECONDS: Final = 60
# The most bytes one of the database's answers may be.
MOST_ANSWER: Final = 64 * 1024
# The database every Postgres server is made with, which holds nothing unless somebody put it there.
ALWAYS_THERE: Final = "postgres"


@dataclass(frozen=True)
class SourceDatabase:
    """One database's container, by its uuid, and its image, pinned; its server's version, the
    default database's bytes, and every role's name; and the server's other databases that may hold
    something, which a backup of the default one doesn't."""

    uuid: str
    image: str
    version: str
    size: int
    roles: tuple[str, ...]
    others: tuple[str, ...]


def source_database(docker: DumpingDocker, uuid: str, image: str) -> SourceDatabase:
    """What the running database `uuid` says of itself, or `VendorFailed`."""
    given = object_from(asked_of(docker, uuid, source_command(SECONDS), SECONDS)) or {}
    version, size, roles = given.get("version"), given.get("bytes"), given.get("roles")
    if not isinstance(version, str) or not version.strip() or type(size) is not int:
        raise VendorFailed("the database doesn't say its version and size")
    others = _names(list_from(asked_of(docker, uuid, others_command(SECONDS), SECONDS)))
    if ALWAYS_THERE in others and _is_empty(docker, uuid):
        others = tuple(each for each in others if each != ALWAYS_THERE)
    # What a system adds after the number, such as its own build's name, isn't the version.
    return SourceDatabase(uuid, image, version.split()[0], size, _names(roles), others)


def connected_to(docker: DumpingDocker, uuid: str) -> frozenset[IPv4Address]:
    """The address of each client connected now to the server of the running database `uuid`, but
    one inside its own container."""
    given = list_from(asked_of(docker, uuid, connected_command(SECONDS), SECONDS))
    try:
        found = {IPv4Address(each) for each in _names(given)}
    except AddressValueError:
        raise VendorFailed("the database gives a client's address that can't be read") from None
    return frozenset(each for each in found if not each.is_loopback)


def _names(given: object) -> tuple[str, ...]:
    names = given if isinstance(given, list) else [None]
    checked = tuple(each for each in names if isinstance(each, str) and each)
    if len(checked) != len(names):
        raise VendorFailed("the database's list of names can't be read")
    return checked


def _is_empty(docker: DumpingDocker, uuid: str) -> bool:
    held = asked_of(docker, uuid, count_command(ALWAYS_THERE, SECONDS), SECONDS).strip()
    if not held.isdigit():
        raise VendorFailed("the database didn't say what its server's own database holds")
    return int(held) == 0


def asked_of(
    docker: DumpingDocker,
    container: str,
    command: tuple[str, ...],
    seconds: int,
    most: int = MOST_ANSWER,
) -> bytes:
    """What a database answers to one of the landlord's own queries, or `VendorFailed`."""
    into = io.BytesIO()
    try:
        ran = docker.execute_into(container, command, into, seconds, most)
    except PastCap:
        raise VendorFailed("the database's answer ran past its cap") from None
    if ran.exit_code != 0:
        raise VendorFailed(failed_reason("psql", ran.exit_code, ran.output))
    return into.getvalue()
