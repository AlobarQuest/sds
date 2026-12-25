"""Reads the list of what a takeover would take, from the file the landlord keeps it in, and makes
the part of the onboarding proposed that the client approves (`take_over_proposed`; rules 23, 30,
31).

The landlord's command writes the file (`docs/operations/take-over.md`), and a person gives it to
`sds-onboard` beside the member's own. It's one JSON object: the client, the app's id, the time, the
answer and its reason, the list, the list's fingerprint, and the proof of each database's backup.

It's checked whole before any of it is used, and refused when:

- it isn't just that shape, or its fingerprint isn't its list's;
- it's another client's;
- its ids aren't the ones the member's file gives, for the app and for each database, or it lists
  another repository than the member's;
- the repository, a domain, or a database's host isn't a plain address, or any text holds an address
  with a login or a password in it;
- a value is blank, or past what the record takes. Nothing is cut short.

A part the landlord couldn't read is kept as that, for the client to see. The fingerprint doesn't
cover the proofs, which the landlord keeps beside the list. What isn't in the part, such as the
networks, is read no further than its name.

`OnboardingFileError` says what's wrong, and never repeats a value.
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import replace
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.values import fingerprint_of
from sds.members_and_directives.onboarding_file import TAKES_OVER, OnboardingFileError, TakesOver
from sds.members_and_directives.onboarding_proposal import is_unchecked
from sds.members_and_directives.take_over_proposed import (
    TakenSource,
    TakeOver,
    TakeOverError,
    Unchecked,
)
from sds.record.fields import FieldError, Fields
from sds.record.member_parts import Onboarded
from sds.record.take_over_body import take_over_of

HOSTS: Final = "other_database_hosts"
HOSTS_UNREAD: Final = "settings_whose_host_couldnt_be_checked"
NOT_EACH_PROOF: Final = "its proofs aren't one for each database it lists"
# Addresses with no place for a login, a password, a query, or an escape.
PLAIN_REPOSITORY: Final = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")
PLAIN_DOMAIN: Final = re.compile(
    r"https?://[A-Za-z0-9._-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~/-]*)?", re.IGNORECASE
)
PLAIN_HOST: Final = re.compile(r"[A-Za-z0-9._-]+")
HOLDS_A_LOGIN: Final = re.compile(r"://\S*@")


def take_over_from(
    kept: str | None, takes_over: TakesOver | None, footprint: Onboarded
) -> TakeOver | None:
    """What the run takes over: `kept` is the text of the landlord's file, and `takes_over` the ids
    the member's file gives for `footprint`. None when it's given neither."""
    if kept is None and takes_over is None:
        return None
    if kept is None:
        raise OnboardingFileError(f"the file has {TAKES_OVER}, and the landlord's list isn't given")
    if takes_over is None:
        raise OnboardingFileError(f"the landlord's list is given, and the file has no {TAKES_OVER}")
    given = object_from(kept)
    if given is None:
        raise _refused("it isn't one JSON object that names each key once")
    try:
        part = as_proposed(given, footprint.member.client)
        read = take_over_of(part)
    except (FieldError, TakeOverError) as error:
        # Not swallowed: refused with the reader's own words, which never repeat a value.
        raise _refused(str(error)) from None
    except ValueError:
        # Not swallowed: refused in fixed words, since this error's own can repeat a value.
        raise _refused("it holds a value that isn't one of those it can be") from None
    _check_addresses(part, read)
    if given["app"] != read.app.uuid:
        raise _refused("it's named for another app than the one it lists")
    _check_the_same_app(read, takes_over, footprint)
    by_id = {each.uuid: each for each in read.databases}
    return replace(read, databases=tuple(by_id[each] for each in takes_over.databases))


def as_proposed(kept: Mapping[str, object], client: str) -> dict[str, object]:
    """The part, as stored content, from what the landlord keeps for `client`. Raises `ValueError`
    when that isn't of its shape, isn't `client`'s, or its fingerprint isn't its list's."""
    held = Fields(kept)
    whose = held.text("client")
    for name in ("app", "time", "answer", "reason"):
        held.text(name)
    listed = held.take("list", dict)
    fingerprint = held.text("fingerprint")
    proofs = held.each("proofs", _proof)
    held.end()
    if fingerprint_of(compact_text(listed)).sha256 != fingerprint:
        raise FieldError("its fingerprint isn't its list's")
    if whose != client or listed.get("client") != client:
        raise FieldError("it's another client's")
    by_database = dict(proofs)
    if len(by_database) != len(proofs):
        raise FieldError(NOT_EACH_PROOF)
    return _listed(Fields(listed), by_database) | {"list_fingerprint": fingerprint}


def _listed(held: Fields, proofs: dict[str, dict[str, object]]) -> dict[str, object]:
    held.text("client")
    held.anything("networks")
    names = ("app", "source", "domains", "settings", "storage")
    part: dict[str, object] = {name: held.anything(name) for name in names}
    # With its settings unread, the list says nothing of the hosts they point to.
    hosts: dict[str, object] = {}
    unread: list[object] = []
    if not is_unchecked(part["settings"]):
        hosts, unread = held.take(HOSTS, dict), held.take(HOSTS_UNREAD, list)
    databases = held.each("databases", lambda each: _database(each, proofs))
    held.end()
    if proofs:
        raise FieldError(NOT_EACH_PROOF)
    return part | {
        HOSTS: [{"host": host, "settings": names} for host, names in hosts.items()],
        HOSTS_UNREAD: unread,
        "databases": list(databases),
    }


def _database(value: object, proofs: dict[str, dict[str, object]]) -> dict[str, object]:
    """One database with its proof, which is taken out of `proofs`."""
    held = Fields(value)
    held.anything("image")
    held.anything("networks")
    uuid = held.text("uuid")
    if uuid not in proofs:
        raise FieldError(NOT_EACH_PROOF)
    engine, version = held.text("engine"), held.anything("version")
    held.end()
    return {"uuid": uuid, "engine": engine, "version": version, "backup": proofs.pop(uuid)}


def _proof(value: object) -> tuple[str, dict[str, object]]:
    """The database a proof is of, and what the part gives of it."""
    held = Fields(value)
    held.anything("backup")
    held.anything("tables")
    database = held.text("database")
    proof: dict[str, object] = {"answer": held.text("answer"), "reason": held.text("reason")}
    held.end()
    return database, proof


def _check_addresses(part: object, read: TakeOver) -> None:
    source, domains = read.source, read.domains
    repositories = () if isinstance(source, Unchecked) else (source.repository,)
    for what, shape, addresses in (
        ("the app's repository", PLAIN_REPOSITORY, repositories),
        ("a domain", PLAIN_DOMAIN, () if isinstance(domains, Unchecked) else domains),
        ("a database's host", PLAIN_HOST, [each.host for each in read.other_database_hosts]),
    ):
        if not all(shape.fullmatch(address) for address in addresses):
            raise _refused(
                f"{what} isn't a plain address, which holds no login, password, or query"
            )
    if any(HOLDS_A_LOGIN.search(text) for text in _texts(part)):
        raise _refused("it holds an address with a login or a password in it")


def _texts(value: object) -> Iterator[str]:
    """Each text in `value`, at any depth."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for each in value.values():
            yield from _texts(each)
    elif isinstance(value, list):
        for each in value:
            yield from _texts(each)


def _check_the_same_app(read: TakeOver, takes_over: TakesOver, footprint: Onboarded) -> None:
    if read.app.uuid != takes_over.app:
        raise _refused(f"its app isn't the one the file's {TAKES_OVER} gives")
    listed, given = {each.uuid for each in read.databases}, {*takes_over.databases}
    if listed - given:
        raise _refused(f"it has a database the file's {TAKES_OVER} doesn't")
    if given - listed:
        raise _refused(f"it lacks a database the file's {TAKES_OVER} has")
    members = f"{footprint.owner}/{footprint.repository}".casefold()
    if isinstance(read.source, TakenSource) and read.source.repository.casefold() != members:
        raise _refused("its app comes from another repository than the file's")


def _refused(why: str) -> OnboardingFileError:
    return OnboardingFileError(f"the landlord's list is refused: {why}")
