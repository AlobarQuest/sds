"""The small interfaces the asks reach a vendor through: GitHub for a token (`TokenIssuer`, which
`github_app` gives) and for a member's code (`MembersCode`, which `members_code` gives), Coolify for
a deploy, a set, a create, a restart, a read of logs, a database's engine and host, the image an app
runs, an app's source, branch, and settings, what a takeover lists of an app, what a move to the
landlord's build copies and changes of one, and its own version (`Hosting`, which `coolify` gives),
Docker for a launch, a placed secret, a database's dump, and a migration's build and run, an app's
image, and its images by label (`Docker`, which `docker` gives), Docker for a record's restore
(`RestoringDocker`, which `docker_input` gives), and a client's bucket for its backups (`Storage`,
which `r2` gives). Tests give fakes of each.

A vendor that refuses, fails, or answers outside its contract raises `VendorFailed`, which the
server answers as couldn't check, never as a token, started, or set. Its reason names what went
wrong and never holds a secret or the vendor's text.
"""

from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from ipaddress import IPv4Address, IPv4Network
from typing import IO, Protocol

from sds.identity_and_secrets.outbound import Body, FileBody
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.app_copies import AppCopy, Variable
from sds.landlord.clients import Repository
from sds.landlord.setups import AppSetup, DatabaseSetup, Deployments


class VendorFailed(Exception):
    """The vendor gave nothing the ask can use. The message is the reason, which holds no
    secret."""


class NothingMade(VendorFailed):
    """The ask made nothing: it was never sent, or the vendor refused it outright."""


class BuildFailed(VendorFailed):
    """Docker ran an image's build, and says it failed."""


class PastCap(VendorFailed):
    """A command's output ran past the cap it was given, so it was stopped."""


@dataclass(frozen=True)
class IssuedToken:
    token: SecretValue
    expires_at: datetime


class TokenIssuer(Protocol):
    def token_for(self, repository: Repository) -> IssuedToken:
        """A token for `repository` alone, with what a round needs, or `VendorFailed`."""
        ...

    def read_token_for(self, repository: Repository) -> IssuedToken:
        """A token that only reads the code of `repository` alone, or `VendorFailed`."""
        ...


@dataclass(frozen=True)
class NewResource:
    """Where a new resource goes in Coolify, by the uuids of its project, server, and destination
    and its environment's name, with the landlord's name for it and its limits."""

    name: str
    project: str
    environment: str
    server: str
    destination: str
    cpu_millicores: int
    memory_mib: int


@dataclass(frozen=True)
class AppBranch:
    """What an application is deployed from, as the hosting gives it: its repository as
    `owner/name`, and the branch of it the hosting deploys."""

    repository: str
    branch: str


@dataclass(frozen=True)
class AppSource:
    """Where an application is built from, as the hosting gives it in one read: the repository
    and branch it's deployed from, the folder in the repository the build starts from, and its
    Dockerfile's path in that folder, each relative to the repository's root with no leading
    slash; the root is ``."""

    deployed_from: AppBranch
    folder: str
    dockerfile: str


@dataclass(frozen=True, repr=False)
class AppSettings:
    """An application's own variables, each value by its name. A value may be a secret, or empty,
    so none is ever shown: not in a repr, a log line, or a reason (rule 23)."""

    values: Mapping[str, str]

    def __repr__(self) -> str:
        return f"AppSettings({len(self.values)} variables)"


@dataclass(frozen=True)
class AppVariables:
    """An application's own variables, those for its build alone among them: the ones whose value
    the hosting gives, and the names of those whose value it hides."""

    settings: AppSettings
    hidden: frozenset[str]

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(sorted({*self.settings.values, *self.hidden}))


@dataclass(frozen=True)
class AppStorage:
    """One storage of an application's: a `volume`, by its name, or a `file` or a `folder`; where
    the application sees it, and where it is on the server, if the hosting says."""

    kind: str
    name: str
    mount_path: str
    host_path: str | None


@dataclass(frozen=True)
class AppPlace:
    """One place the hosting runs an application: a network, and its server's uuid."""

    network: str
    server: str


@dataclass(frozen=True)
class HostEntry:
    """A name a container resolves to `address`, as its `/etc/hosts` holds it."""

    name: str
    address: IPv4Address


class Hosting(Protocol):
    def version(self) -> str:
        """The hosting's own version, or `VendorFailed`."""
        ...

    def deploy(self, app: str, commit: str) -> None:
        """Starts a deploy of the application `app`, which the hosting builds, at `commit`, or
        raises `VendorFailed`."""
        ...

    def set_variable(self, app: str, name: str, value: str) -> None:
        """Sets the variable `name` of the application `app` to `value`, or raises
        `VendorFailed`."""
        ...

    def create_app(
        self,
        new: NewResource,
        image: str,
        port: int,
        domains: Sequence[str],
        hosts: Sequence[HostEntry],
    ) -> str:
        """Creates an application that runs the image the landlord builds and names `image`, with no
        tag, serving on `port`, at `domains` over HTTPS alone, with `hosts` as its host entries, not
        yet deployed, and never deployed by a push; its uuid, or `VendorFailed`."""
        ...

    def app_image(self, app: str) -> str:
        """The image, with its tag, that the next start of the application `app` runs, for one that
        runs an image, or `VendorFailed`."""
        ...

    def name_image(self, app: str, commit: str) -> None:
        """Has the next start of the application `app` run its image tagged `commit`, and report
        that commit; starts nothing. Or raises `VendorFailed`."""
        ...

    def start(self, app: str) -> None:
        """Starts a deployment of the application `app` as it's set, or raises `VendorFailed`."""
        ...

    def deploys_on_a_push(self, app: str) -> bool:
        """Whether a push to its branch deploys the application `app`, or `VendorFailed`."""
        ...

    def create_database(self, new: NewResource, image: str) -> str:
        """Creates and starts a Postgres database from `image`; its uuid, or `VendorFailed`."""
        ...

    def app_named(self, project: str, environment: str, name: str) -> str | None:
        """The uuid of the one application named `name` in the project's environment, None when
        there's none, or `VendorFailed`, also when there's more than one."""
        ...

    def database_named(self, project: str, environment: str, name: str) -> str | None:
        """The uuid of the one Postgres database named `name` in the project's environment, as
        `app_named` gives an application's."""
        ...

    def create_image_app(
        self,
        new: NewResource,
        image: str,
        port: int,
        domains: Sequence[str],
        hosts: Sequence[HostEntry],
    ) -> str:
        """Creates and starts an application from `image`, pinned by its digest, serving on
        `port`, at `domains` over HTTPS alone, with `hosts` as its host entries; its uuid, or
        `VendorFailed`."""
        ...

    def restart(self, app: str) -> None:
        """Restarts the application `app`, or raises `VendorFailed`."""
        ...

    def app_logs(self, app: str, lines: int) -> str:
        """The last `lines` of the application `app`'s container's logs, or `VendorFailed`."""
        ...

    def database_logs(self, database: str, lines: int) -> str:
        """The last `lines` of the database `database`'s container's logs, or `VendorFailed`."""
        ...

    def database_engine(self, database: str) -> str:
        """The engine of the database `database`, as Coolify names it, or `VendorFailed`."""
        ...

    def database_host(self, database: str) -> str:
        """The host the database `database` is reached at on its own network, or `VendorFailed`."""
        ...

    def app_source(self, app: str) -> AppSource:
        """Where the application `app` is built from, or `VendorFailed`."""
        ...

    def app_branch(self, app: str) -> AppBranch:
        """The repository and the branch the application `app` is deployed from, or
        `VendorFailed`."""
        ...

    def app_settings(self, app: str) -> AppSettings:
        """The application `app`'s own variables, as its running container has them, or
        `VendorFailed`."""
        ...

    def app_name(self, app: str) -> str:
        """The hosting's own name for the application `app`, or `VendorFailed`."""
        ...

    def has_app(self, app: str) -> bool:
        """Whether the hosting still has the application `app`, or `VendorFailed`."""
        ...

    def app_domains(self, app: str) -> tuple[str, ...]:
        """The addresses the application `app` is served at, none when it has none, or
        `VendorFailed`."""
        ...

    def app_storage(self, app: str) -> tuple[AppStorage, ...]:
        """The application `app`'s storage, never a file's content, or `VendorFailed`."""
        ...

    def app_places(self, app: str) -> tuple[AppPlace, ...]:
        """Each place the application `app` runs, at least one, or `VendorFailed`."""
        ...

    def app_variables(self, app: str) -> AppVariables:
        """Every variable of the application `app`'s but a preview's, or `VendorFailed`."""
        ...

    def app_setup(self, app: str) -> AppSetup:
        """How the application `app` is set to run, or `VendorFailed`."""
        ...

    def app_copy(self, app: str) -> AppCopy:
        """What a new application that replaces `app` is given, and what it would lose, or
        `VendorFailed`."""
        ...

    def copied_variables(self, app: str) -> tuple[Variable, ...]:
        """Every variable of the application `app`'s but a preview's, with its flags, in the
        hosting's order, or `VendorFailed`."""
        ...

    def give_settings(self, app: str, settings: Mapping[str, object]) -> None:
        """Gives the application `app` an `AppCopy`'s settings, which its next start runs with, or
        raises `VendorFailed`."""
        ...

    def give_variables(self, app: str, variables: Sequence[Variable]) -> None:
        """Gives the application `app` the variables, each made or changed, which its next start
        runs with, or raises `VendorFailed`."""
        ...

    def serve_at(self, app: str, domains: Sequence[str], instead_of: str) -> None:
        """Has the next start of the application `app` serve at `domains` and no other, each a whole
        address, though the application `instead_of` holds them too; the containers that run go on
        as they are. Or raises `VendorFailed`, also when anything else holds one."""
        ...

    def stop(self, app: str) -> None:
        """Asks for the application `app`'s containers to be stopped, which they are some time
        after, and keeps its images; or raises `VendorFailed`."""
        ...

    def database_setup(self, database: str) -> DatabaseSetup:
        """How the database `database` is set to run, or `VendorFailed`."""
        ...

    def deployments(self, app: str) -> Deployments:
        """Where the latest deployments of the application `app` stand, or `VendorFailed`."""
        ...

    def pin(self, app: str, commit: str) -> None:
        """Sets the commit the next deploy of the application `app` is of, which may be a name for
        its branch's head, and starts nothing; or raises `VendorFailed`."""
        ...


class PathKind(Enum):
    FILE = "a regular file"
    FOLDER = "a folder"
    SYMLINK = "a symlink"
    OTHER = "another kind of path"


@dataclass(frozen=True)
class Container:
    """A container as Docker gives it: its name, its labels, the networks it's on, whether it
    runs, the image it was created from, as it was named then, Docker's id for it, the id of that
    image, and its health in Docker's word, empty when nothing checks it. Only an inspect gives the
    image's name and the health."""

    name: str
    labels: Mapping[str, str]
    networks: tuple[str, ...] = ()
    running: bool = False
    image: str = ""
    id: str = ""
    image_id: str = ""
    health: str = ""


@dataclass(frozen=True)
class NewContainer:
    """What a container is created with. Its environment is the image's alone: the landlord adds
    nothing to it, so no secret is ever in it (D-155)."""

    image: str
    command: tuple[str, ...]
    labels: Mapping[str, str]
    network: str
    cpu_millicores: int
    memory_mib: int
    folder: str
    # The DNS servers it asks, by address; Docker's own choice when none is given.
    dns: tuple[str, ...] = ()


@dataclass(frozen=True)
class NewRun:
    """What a migration's container is created with: the image built for it, the command, the app's
    own settings as its environment, which may hold secrets (D-172), its labels, the network, and
    its limits."""

    image: str
    command: tuple[str, ...]
    environment: AppSettings
    labels: Mapping[str, str]
    network: str
    cpu_millicores: int
    memory_mib: int

    def __repr__(self) -> str:
        return f"NewRun({self.image}, {self.command})"


@dataclass(frozen=True)
class Executed:
    """A command's exit code and the end of what it wrote, at most the cap asked, and whether
    there was more."""

    exit_code: int
    output: bytes
    cut: bool


class DumpingDocker(Protocol):
    """The one call a dump, or a question to a database, needs of Docker."""

    def execute_into(
        self, name: str, command: Sequence[str], into: IO[bytes], timeout: float, cap: int
    ) -> Executed:
        """Runs `command`, an argument list with no shell, in the container, writing its standard
        output into `into`; its exit code, with the end of its standard error as its output, at
        most the adapter's own cap. Output past `cap` bytes raises `PastCap`, and a run past
        `timeout` seconds `VendorFailed`; a frame of a stream not asked for fails."""
        ...


class RestoringDocker(DumpingDocker, Protocol):
    """What a restore, and a change of a role's password, need of Docker (`docker_input`)."""

    def execute_from(
        self, name: str, command: Sequence[str], given: FileBody, timeout: float
    ) -> Executed:
        """Runs `command`, an argument list with no shell, in the container, with `given` as its
        whole standard input, sent a piece at a time; its exit code, and the end of its two
        streams, at most the adapter's own cap. A run past `timeout` seconds raises
        `VendorFailed`."""
        ...


class Docker(RestoringDocker, Protocol):
    """Docker's Engine API, as the launch asks need it. Each method raises `VendorFailed` when
    Docker fails or answers outside what it states; a name that isn't there is stated per method."""

    def ensure_image(self, image: str) -> None:
        """Pulls `image`, pinned by its digest, unless Docker has it."""
        ...

    def create_network(self, name: str, subnet: str, labels: Mapping[str, str]) -> None: ...

    def remove_network(self, name: str) -> None:
        """Removes the network; one that isn't there is already removed."""
        ...

    def subnets(self) -> frozenset[str]:
        """Every subnet any of Docker's networks uses."""
        ...

    def networks(self, label: str) -> list[Container]:
        """Each network that has the label `label`, as a name and its labels."""
        ...

    def create_container(self, name: str, new: NewContainer) -> None: ...

    def build_image(
        self,
        image: str,
        context: bytes,
        dockerfile: str,
        *,
        cpu_millicores: int,
        memory_mib: int,
        timeout: float,
        labels: Mapping[str, str],
        network: str,
    ) -> None:
        """Builds `image` from the tar `context` with the Dockerfile at `dockerfile` in it, its
        `RUN` steps on `network`, within the limits and `timeout` seconds, the image labelled with
        `labels`. A build Docker ran and says failed raises `BuildFailed`; one it didn't start, one
        past `timeout`, or one whose end was never seen, `VendorFailed`. Nothing else goes into the
        build: no build argument, no secret."""
        ...

    def labelled_images(self, label: str) -> list[Container]:
        """Each tag of each image that has the label `label`, as the tag and the image's labels."""
        ...

    def image_id(self, image: str) -> str | None:
        """Docker's id for the image named `image`, or None when there's none."""
        ...

    def is_image_used(self, image: str) -> bool:
        """Whether any container, running or not, was created from `image` or what's built on it."""
        ...

    def remove_image(self, image: str, *, used: bool = True) -> None:
        """Removes the image, one a container uses too unless `used` is false, which fails then; one
        that isn't there is already removed."""
        ...

    def create_run(self, name: str, new: NewRun) -> None: ...

    def start(self, name: str) -> None: ...

    def wait(self, name: str, timeout: float) -> int:
        """The exit code of the container once it stops, or `VendorFailed` past `timeout`."""
        ...

    def inspect(self, name: str) -> Container | None:
        """The container named `name`, or whose id that is, or None when there's none."""
        ...

    def address_on(self, name: str, network: str) -> IPv4Address | None:
        """The IPv4 address of the container `name` on `network`, or None when Docker gives none:
        no such container, not on that network, or no address there."""
        ...

    def containers(self, label: str) -> list[Container]:
        """Each container, running or not, that has the label `label`, a name or `name=value`."""
        ...

    def running_named(self, prefix: str) -> list[Container]:
        """Each running container whose name starts with `prefix`."""
        ...

    def remove_container(self, name: str) -> None:
        """Removes the container and its volumes; one that isn't there is already removed."""
        ...

    def subnet_of(self, network: str) -> IPv4Network:
        """The one IPv4 subnet of `network`."""
        ...

    def connect(self, name: str, network: str, address: IPv4Address | None = None) -> None:
        """Puts the container on `network`, at `address`, or at one Docker picks."""
        ...

    def disconnect(self, name: str, network: str) -> None: ...

    def put_archive(
        self, name: str, folder: str, archive: bytes, *, keep_owners: bool = False
    ) -> None:
        """Unpacks the tar `archive` into `folder` in the container, its files owned by the
        container's user, or by the uid and gid each entry gives when `keep_owners`."""
        ...

    def archive(self, name: str, folder: str) -> AbstractContextManager[IO[bytes]]:
        """A tar stream of `folder` in the container, its entries under the folder's own name."""
        ...

    def kind(self, name: str, path: str) -> PathKind | None:
        """What `path` is in the container, not following a symlink at its end, or None when
        nothing is there."""
        ...

    def execute(
        self, name: str, command: Sequence[str], folder: str, timeout: float, cap: int
    ) -> Executed:
        """Runs `command`, an argument list with no shell, in `folder` in the container."""
        ...


@dataclass(frozen=True)
class TreeEntry:
    """One path a commit holds, with git's mode and blob id."""

    mode: str
    blob: str


class MembersCode(Protocol):
    """A member's code at one commit, from GitHub with a token for the one repository."""

    def tree(self, repository: Repository, commit: str) -> dict[str, TreeEntry]:
        """Each file and symlink the commit holds, by its path."""
        ...

    def contents(
        self,
        repository: Repository,
        commit: str,
        tree: Mapping[str, TreeEntry],
        *,
        under: str = "",
    ) -> dict[str, bytes]:
        """The content of each path in the folder `under`, the whole commit for ``, by its path; a
        symlink's is its target. `tree` is the whole tree of `commit`. Each content is the blob
        the tree names, or `VendorFailed`."""
        ...

    def is_on_branch(self, repository: Repository, branch: str, commit: str) -> bool:
        """Whether `commit` is `branch`'s head or behind it, or `VendorFailed`."""
        ...


@dataclass(frozen=True)
class StorageCredential:
    """One client's credential at its bucket: an access key's id and its secret."""

    key_id: str
    secret: SecretValue

    def __repr__(self) -> str:
        return "StorageCredential(...)"


class Storage(Protocol):
    """A client's bucket, reached with that client's own credential. Each method raises
    `VendorFailed` when the bucket fails or answers outside what it states."""

    def put(self, bucket: str, credential: StorageCredential, key: str, body: Body) -> None:
        """Stores `body` under `key`, a file's a piece at a time."""
        ...

    def get(self, bucket: str, credential: StorageCredential, key: str, most: int) -> bytes:
        """The object under `key`, which is at most `most` bytes."""
        ...

    def get_into(
        self, bucket: str, credential: StorageCredential, key: str, size: int, into: IO[bytes]
    ) -> None:
        """Writes the first `size` bytes of the object under `key` into `into`, a piece at a time.
        The caller checks them."""
        ...

    def keys(self, bucket: str, credential: StorageCredential, prefix: str) -> list[str]:
        """Every key that starts with `prefix`, through every page of the bucket's list."""
        ...

    def delete(self, bucket: str, credential: StorageCredential, key: str) -> None:
        """Deletes the object under `key`; one that isn't there is already deleted."""
        ...
