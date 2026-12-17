"""The three onboarding asks (D-126, D-155), each checked against its contract before use (rule
30), the instance's caller's contract being the authority (`landlord_create_reply` and the three
files it names):

- A member's app, from a repository on the client's list, on the client's apps network.
- A member's database, Postgres from the image the client's list pins by its digest (rule 33), on
  the apps network.
- The client's Change Manager, from the image the client's list pins by its digest, on the
  client's instance network.

Each is for the asking client alone, on the landlord's own knowledge (rule 18): a client the list
no longer gives is refused, even a create it asked before. A name the client already holds as the
same kind answers that resource, and nothing second is created (rule 21); an app the list file
gives by hand is held as an app or a Change Manager. A name another client holds, or the client
holds as another kind, a network other than the one the kind goes on, or a repository not on the
client's list, is the one refusal; limits that would take the client past its share (`created`) are
refused as over its share. A client with no share or no hosting listed creates nothing, couldn't
check. Every client's creates take turns, so a free name
is taken once; and one client's creates and launch starts take turns, so two can't each fit the
share alone.

The journal records each create just before Coolify is asked, and again with the uuid Coolify gave
(`created`). A create left unfinished, by a failure or a restart, is couldn't check each time it's
asked again, since Coolify may hold it: the Warden looks in Coolify, removes any resource of that
name, and then removes the record's file, `created/<name>.json`, which frees the name and the
share it held. A body not of its ask's contract is `400`; a list, a record, or a vendor that fails
is `503`, with the reason logged.

An app gets one host entry for each name its client's apps network calls, and a Change Manager one
for each its client's instance network calls, at the proxy's address on that network, read from
Docker (`client_names`); an address Docker doesn't give is couldn't check, before anything is
recorded or created. A database calls no name and gets none.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_create_app import APP_KEYS, CREATE_APP_PATH, AppAsk
from sds.identity_and_secrets.landlord_create_change_manager import (
    CHANGE_MANAGER_KEYS,
    CREATE_CHANGE_MANAGER_PATH,
    ChangeManagerAsk,
)
from sds.identity_and_secrets.landlord_create_database import (
    CREATE_DATABASE_PATH,
    DATABASE_KEYS,
    DatabaseAsk,
)
from sds.identity_and_secrets.landlord_create_reply import CREATED_STATUS, CreateAsk
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Refusal,
    is_a_name,
)
from sds.landlord.answers import MALFORMED, Answer, couldnt_check, refused
from sds.landlord.asks import Landlord
from sds.landlord.client_names import ClientNames, host_entries
from sds.landlord.clients import Client, Hosting, ListError
from sds.landlord.created import (
    APP,
    CHANGE_MANAGER,
    CLIENT,
    DATABASE,
    KIND,
    UUID,
    created_record,
    is_over_share,
    listed_clients,
    read_created,
)
from sds.landlord.journal import JournalError
from sds.landlord.vendors import HostEntry, NewResource, VendorFailed

CREATES_LOCK: Final = "creates"
UNFINISHED: Final = "a create of this name was left unfinished: Coolify may hold it"
type _Hosts = tuple[HostEntry, ...]


@dataclass(frozen=True)
class _Create:
    keys: frozenset[str]
    parse: Callable[..., CreateAsk]
    kind: str
    make: Callable[[Landlord, Client, Hosting, NewResource, Any, _Hosts], str]


def answer_create_ask(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s create ask at `path`, one of `CREATE_ASKS`, with `body`."""
    create = CREATE_ASKS[path]
    given = object_from(body)
    if given is None or set(given) != create.keys:
        return Answer(MALFORMED)
    try:
        ask = create.parse(**given)
    except ValueError:
        # Not swallowed: a value the contract refuses is the caller's mistake, a 400. The error's
        # text can repeat the value, so it isn't kept.
        return Answer(MALFORMED)
    if not all(is_a_name(name) for name in ask.names()):
        return Answer(MALFORMED)
    try:
        # Every client's creates take turns, so two clients can't each take one free name; and one
        # client's creates and starts take turns, as `launch_start`'s do, for its share.
        with landlord.launches.lock(CREATES_LOCK), landlord.launches.lock(f"client {client}"):
            return _create(landlord, client, create, ask)
    except (ListError, JournalError, VendorFailed) as error:
        # Not swallowed: couldn't check is answered 503, and its reason, which holds no secret,
        # goes to the log line.
        return couldnt_check(ask.resource, str(error))


def _create(landlord: Landlord, name: str, create: _Create, ask: Any) -> Answer:
    journal, resource = landlord.launches.journal, ask.resource
    created = Answer(CREATED_STATUS, {RESOURCE: resource}, resource)
    clients = listed_clients(landlord.clients, journal)
    if name not in clients:
        return refused(resource)
    client = clients[name]
    record = read_created(journal).get(resource)
    if record is not None and record[CLIENT] == name:
        if record[UUID] is None:
            return couldnt_check(resource, UNFINISHED)
        return created if record[KIND] == create.kind else refused(resource)
    if create.kind != DATABASE and resource in client.apps:
        # An app listed by hand, which the list doesn't give a kind: an app or a Change Manager.
        return created
    if record is not None or any(resource in each.names() for each in clients.values()):
        return refused(resource)
    hosting = client.hosting
    if client.share is None or hosting is None:
        return couldnt_check(resource, "the client's list gives it no share or no hosting")
    network, destination = _network(hosting, create.kind)
    if ask.network != network:
        return refused(resource)
    if isinstance(ask, AppAsk) and ask.repository not in client.repositories:
        return refused(resource)
    if is_over_share(landlord.launches, name, client.share, ask.cpu_millicores, ask.memory_mib):
        return Answer(REFUSED_STATUS, {REFUSED_KEY: Refusal.OVER_SHARE.value}, resource)
    new = NewResource(
        name=resource,
        project=hosting.project,
        environment=hosting.environment,
        server=hosting.server,
        destination=destination,
        cpu_millicores=ask.cpu_millicores,
        memory_mib=ask.memory_mib,
    )
    # Read before the record, so an address Docker doesn't give creates nothing.
    called = _called(landlord.client_names, name, create.kind)
    hosts = host_entries(landlord.launches.docker, landlord.proxy, called, network)
    limits = (ask.cpu_millicores, ask.memory_mib)
    journal.write_created(resource, created_record(name, create.kind, None, *limits))
    uuid = create.make(landlord, client, hosting, new, ask, hosts)
    journal.write_created(resource, created_record(name, create.kind, uuid, *limits))
    return created


def _network(hosting: Hosting, kind: str) -> tuple[str, str]:
    """The network the kind goes on, by name, and its Coolify destination's uuid."""
    if kind == CHANGE_MANAGER:
        return hosting.instance_network, hosting.instance_destination
    return hosting.apps_network, hosting.apps_destination


def _called(names: ClientNames, client: str, kind: str) -> tuple[str, ...]:
    """The names a container of the kind calls, by the network it goes on; a database none."""
    if kind == DATABASE:
        return ()
    if kind == CHANGE_MANAGER:
        return names.on_instance_network(client)
    return names.on_apps_network(client)


def _app(
    landlord: Landlord,
    client: Client,
    hosting: Hosting,
    new: NewResource,
    ask: AppAsk,
    hosts: _Hosts,
) -> str:
    repository = client.repositories[ask.repository].full_name
    return landlord.hosting.create_app(
        new, hosting.github_app, repository, ask.branch, ask.port, hosts
    )


def _database(
    landlord: Landlord,
    client: Client,
    hosting: Hosting,
    new: NewResource,
    ask: DatabaseAsk,
    hosts: _Hosts,
) -> str:
    return landlord.hosting.create_database(new, hosting.database_image)


def _change_manager(
    landlord: Landlord,
    client: Client,
    hosting: Hosting,
    new: NewResource,
    ask: ChangeManagerAsk,
    hosts: _Hosts,
) -> str:
    return landlord.hosting.create_image_app(new, hosting.change_manager_image, ask.port, hosts)


CREATE_ASKS: Final = {
    CREATE_APP_PATH: _Create(APP_KEYS, AppAsk, APP, _app),
    CREATE_DATABASE_PATH: _Create(DATABASE_KEYS, DatabaseAsk, DATABASE, _database),
    CREATE_CHANGE_MANAGER_PATH: _Create(
        CHANGE_MANAGER_KEYS, ChangeManagerAsk, CHANGE_MANAGER, _change_manager
    ),
}
