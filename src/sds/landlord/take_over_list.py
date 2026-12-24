"""The list of what a takeover would take: the app as the hosting and Docker give it, with reads
alone. It holds no setting's value: only names, and the hosts of databases (`database_hosts`).

Each part that couldn't be read says so in its place, `{"couldnt_check": <reason>}`, and is named in
`unread`, so none is left out. The fingerprint is the SHA-256 of the whole content, each part in one
order, so the same content has the same one, whenever it's read.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, Final

from sds.landlord.asks import Landlord
from sds.landlord.database_hosts import database_hosts
from sds.landlord.docker_proof import ProofDocker
from sds.landlord.source_database import SourceDatabase, source_database
from sds.landlord.take_over_refusals import Asked, Standing, check_one_server
from sds.landlord.vendors import Container, Hosting, VendorFailed

COULDNT_CHECK: Final = "couldnt_check"


@dataclass(frozen=True)
class TakeOverList:
    """The list's `content`, the parts that couldn't be read, each with why, and what each database
    says of itself, None for one that couldn't."""

    content: dict[str, Any]
    unread: tuple[str, ...]
    sources: dict[str, SourceDatabase | None]

    @property
    def fingerprint(self) -> str:
        whole = json.dumps(self.content, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(whole.encode()).hexdigest()


class _Reading:
    """Reads one part at a time, keeping what couldn't be."""

    def __init__(self) -> None:
        self.unread: list[str] = []

    def part(self, named: str, read: Callable[[], Any]) -> Any:
        try:
            return read()
        except VendorFailed as error:
            # Not swallowed: the list says it in the part's place, and the answer names it.
            self.unread.append(f"{named}: {error}")
            return {COULDNT_CHECK: str(error)}


def take_over_list(
    landlord: Landlord, docker: ProofDocker, asked: Asked, standing: Standing
) -> TakeOverList:
    hosting, reading = landlord.hosting, _Reading()
    sources: dict[str, SourceDatabase | None] = {}
    content = {
        "client": asked.client,
        "app": {
            "uuid": asked.app,
            "name": reading.part("the app's name", lambda: hosting.app_name(asked.app)),
        },
        "source": reading.part("its source", lambda: asdict(hosting.app_branch(asked.app))),
        "domains": reading.part("its domains", lambda: list(hosting.app_domains(asked.app))),
        **_settings(reading, hosting, asked),
        "storage": reading.part(
            "its storage", lambda: [asdict(each) for each in hosting.app_storage(asked.app)]
        ),
        "networks": {
            "joined": _networks(*standing.app),
            "hosting": reading.part("its networks", lambda: _hostings(hosting, asked.app)),
        },
        "databases": [
            _database(reading, docker, standing.databases[each], sources)
            for each in sorted(asked.databases)
        ],
    }
    return TakeOverList(content, tuple(reading.unread), sources)


def _settings(reading: _Reading, hosting: Hosting, asked: Asked) -> dict[str, Any]:
    """The names of the app's settings, and the database hosts they point to that aren't given."""

    def read() -> dict[str, Any]:
        variables = hosting.app_variables(asked.app)
        hosts = database_hosts(variables)
        others = {
            host: list(names) for host, names in hosts.named.items() if host not in asked.databases
        }
        if hosts.unread:
            named = ", ".join(hosts.unread)
            reading.unread.append(f"the database hosts its settings point to: {named}")
        return {
            "settings": list(variables.names),
            "other_database_hosts": others,
            "settings_whose_host_couldnt_be_checked": list(hosts.unread),
        }

    found = reading.part("its settings", read)
    return {"settings": found} if COULDNT_CHECK in found else found


def _hostings(hosting: Hosting, app: str) -> list[str]:
    places = hosting.app_places(app)
    check_one_server([each.server for each in places])
    return sorted(each.network for each in places)


def _networks(*containers: Container) -> list[str]:
    return sorted({network for each in containers for network in each.networks})


def _database(
    reading: _Reading,
    docker: ProofDocker,
    container: Container,
    sources: dict[str, SourceDatabase | None],
) -> dict[str, Any]:
    uuid = container.name
    sources[uuid] = None

    def read() -> SourceDatabase:
        sources[uuid] = found = source_database(docker, uuid, docker.pinned_image(uuid))
        return found

    found = reading.part(f"the version of the database {uuid}", read)
    known = isinstance(found, SourceDatabase)
    return {
        "uuid": uuid,
        "engine": "PostgreSQL",
        "version": found.version if known else found,
        "image": found.image if known else found,
        "networks": _networks(container),
    }
