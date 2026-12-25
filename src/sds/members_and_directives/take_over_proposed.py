"""What a takeover would take of an app that already runs, as an onboarding proposed gives it to the
client to approve: the `take_over` part of its content (rules 1 and 31).

The landlord makes the list and proves the backups (`docs/operations/take-over.md`). This is the
contract for what the client is shown of them. No area imports the landlord's code, so its shapes
are stated here, and a test holds that a list the landlord makes fits them. `take_over_file` reads
the list, and makes this part of it.

- A part the landlord couldn't read is `Unchecked`, with why, in its place, so it's never left out.
  The settings whose database host couldn't be read are named too.
- A setting is given by its name alone, never its value (rule 23).
- `list_fingerprint` is the fingerprint the landlord keeps with the whole list, which holds more
  than this, such as the networks. So the client's approval is tied to that list too.
- `databases` are in the order of the footprint's, so each one's place gives the landlord's name it
  would have. The proposal's fingerprint covers that order, so the client's approval does too.

Each value is judged as it's made, by its type, its characters, and its length, and no refusal
repeats one (rule 30): `TakeOverError` says what's wrong in fixed words. `take_over_content` gives
the part as stored content, whose keys `onboarding_proposal` states.
"""

import re
from dataclasses import dataclass, fields
from enum import Enum
from typing import Final

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.landlord_set import is_a_variable_name
from sds.identity_and_secrets.values import Fingerprint
from sds.members_and_directives.host_length import LONGEST_HOST
from sds.members_and_directives.onboarding_proposal import COULDNT_CHECK

LONGEST_NAME: Final = 255
LONGEST_DOMAIN: Final = 2048
LONGEST_PATH: Final = 4096
# A backup that failed gives one line for each table that differs.
LONGEST_REASON: Final = 65536
# The most items any one list here may hold.
MOST_ITEMS: Final = 1000
# No control character, and nothing UTF-8 can't encode.
PLAIN: Final = re.compile(r"[^\x00-\x1f\x7f\ud800-\udfff]+")


class TakeOverError(ValueError):
    """A part of a takeover isn't as it should be. The message names it, and never its value."""


class StorageKind(Enum):
    VOLUME = "volume"
    FILE = "file"
    FOLDER = "folder"


@dataclass(frozen=True)
class Unchecked:
    """A part the landlord couldn't read, and why."""

    reason: str

    def __post_init__(self) -> None:
        _check_text(self.reason, LONGEST_REASON, "why a part couldn't be checked")


@dataclass(frozen=True, kw_only=True)
class TakenApp:
    """The app, by its uuid and its name at the hosting."""

    uuid: str
    name: str | Unchecked

    def __post_init__(self) -> None:
        _check(is_a_name(self.uuid), "the app's uuid")
        _check_text_or_unchecked(self.name, "the app's name")


@dataclass(frozen=True, kw_only=True)
class TakenSource:
    """The repository, as `owner/name`, and the branch the hosting deploys the app from."""

    repository: str
    branch: str

    def __post_init__(self) -> None:
        _check_text(self.repository, LONGEST_NAME, "the app's repository")
        _check_text(self.branch, LONGEST_NAME, "the app's branch")


@dataclass(frozen=True, kw_only=True)
class TakenStorage:
    """One storage of the app's. `name` is a volume's, and empty for a file or a folder.
    `host_path` is where it is on the server, or None when the hosting doesn't say."""

    kind: StorageKind
    name: str
    mount_path: str
    host_path: str | None

    def __post_init__(self) -> None:
        _check(type(self.kind) is StorageKind, "a storage's kind")
        if self.kind is StorageKind.VOLUME or self.name != "":
            _check_text(self.name, LONGEST_NAME, "a storage's name")
        _check_text(self.mount_path, LONGEST_PATH, "where the app sees a storage")
        if self.host_path is not None:
            _check_text(self.host_path, LONGEST_PATH, "where a storage is on the server")


@dataclass(frozen=True, kw_only=True)
class OtherHost:
    """A database host the app's settings point to that isn't one of the databases taken over, and
    the names of those settings."""

    host: str
    settings: tuple[str, ...]

    def __post_init__(self) -> None:
        _check_text(self.host, LONGEST_HOST, "a database's host")
        _check_setting_names(self.settings)
        _check(self.settings != (), "a database's host, which no setting points to,")


@dataclass(frozen=True)
class BackupProof:
    """Whether the database's backup was restored in a test, whole: passed, failed, or couldn't
    check. `reason` says why for the last two, and is empty for a pass."""

    answer: Answer
    reason: str

    def __post_init__(self) -> None:
        _check(type(self.answer) is Answer, "a backup's answer")
        if self.answer is Answer.PASSED:
            _check(self.reason == "", "a passed backup's reason")
        else:
            _check_text(self.reason, LONGEST_REASON, "why a backup isn't proven")


@dataclass(frozen=True, kw_only=True)
class TakenDatabase:
    """A database, by its uuid at the hosting."""

    uuid: str
    engine: str
    version: str | Unchecked
    backup: BackupProof

    def __post_init__(self) -> None:
        _check(is_a_name(self.uuid), "a database's uuid")
        _check_text(self.engine, LONGEST_NAME, "a database's engine")
        _check_text_or_unchecked(self.version, "a database's version")
        _check(type(self.backup) is BackupProof, "a database's backup")


@dataclass(frozen=True, kw_only=True)
class TakeOver:
    """What a takeover would take. When `settings` is `Unchecked`, so are the hosts they point to,
    and neither `other_database_hosts` nor `settings_whose_host_couldnt_be_checked` names one."""

    app: TakenApp
    source: TakenSource | Unchecked
    domains: tuple[str, ...] | Unchecked
    settings: tuple[str, ...] | Unchecked
    other_database_hosts: tuple[OtherHost, ...]
    settings_whose_host_couldnt_be_checked: tuple[str, ...]
    storage: tuple[TakenStorage, ...] | Unchecked
    databases: tuple[TakenDatabase, ...]
    list_fingerprint: Fingerprint

    def __post_init__(self) -> None:
        _check(type(self.app) is TakenApp, "the app")
        _check(type(self.source) in (TakenSource, Unchecked), "the app's source")
        if not isinstance(self.domains, Unchecked):
            _check_items(self.domains, str, "the app's domains")
            for each in self.domains:
                _check_text(each, LONGEST_DOMAIN, "a domain")
        if type(self.settings) is not Unchecked:
            _check_setting_names(self.settings)
        if type(self.storage) is not Unchecked:
            _check_items(self.storage, TakenStorage, "the app's storage")
        _check_items(self.other_database_hosts, OtherHost, "the other database hosts")
        _check_setting_names(self.settings_whose_host_couldnt_be_checked)
        _check_items(self.databases, TakenDatabase, "the databases")
        _check_once([each.host for each in self.other_database_hosts], "a database's host")
        _check_once([each.uuid for each in self.databases], "a database")
        _check(type(self.list_fingerprint) is Fingerprint, "the landlord's list's fingerprint")
        pointed = self.other_database_hosts or self.settings_whose_host_couldnt_be_checked
        if type(self.settings) is Unchecked and pointed:
            raise TakeOverError("a takeover names no database host of settings that weren't read")


def take_over_content(given: TakeOver) -> dict[str, object]:
    """The part as stored content."""
    return {each.name: _content(getattr(given, each.name)) for each in fields(given)}


def _content(value: object) -> object:
    match value:
        case Unchecked():
            return {COULDNT_CHECK: value.reason}
        case Fingerprint():
            return value.sha256
        case Enum():
            return value.value
        case tuple():
            return [_content(each) for each in value]
        case str() | None:
            return value
        case (
            TakenApp()
            | TakenSource()
            | TakenStorage()
            | OtherHost()
            | BackupProof()
            | TakenDatabase()
        ):
            return {each.name: _content(getattr(value, each.name)) for each in fields(value)}
        case _:
            raise TypeError(f"a takeover holds no {type(value).__name__}")


def _wrong(what: str) -> TakeOverError:
    """The refusal, which names what's wrong and never its value."""
    return TakeOverError(f"a takeover doesn't give {what} as it should")


def _check(is_right: bool, what: str) -> None:
    if not is_right:
        raise _wrong(what)


def _check_text(value: object, longest: int, what: str) -> None:
    if type(value) is str and value.strip() == "":
        raise TakeOverError(f"a takeover gives {what} blank")
    if type(value) is not str or PLAIN.fullmatch(value) is None:
        raise _wrong(what)
    if len(value) > longest:
        raise TakeOverError(f"a takeover gives {what} in more than {longest} characters")


def _check_text_or_unchecked(value: object, what: str) -> None:
    if type(value) is not Unchecked:
        _check_text(value, LONGEST_NAME, what)


def _check_items(value: object, kind: type, what: str) -> None:
    if type(value) is not tuple or not all(type(each) is kind for each in value):
        raise _wrong(what)
    if len(value) > MOST_ITEMS:
        raise TakeOverError(f"a takeover gives {what} as more than {MOST_ITEMS} items")


def _check_setting_names(value: object) -> None:
    _check_items(value, str, "the settings' names")
    _check(type(value) is tuple and all(is_a_variable_name(e) for e in value), "a setting's name")


def _check_once(names: list[str], what: str) -> None:
    _check(len(set(names)) == len(names), f"{what} once")
