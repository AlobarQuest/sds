"""Reads the `take_over` part of an onboarding proposed back from its body, strictly: an unknown
field, a wrong type, or a value past its limit is refused (rule 30). The values are judged by the
types they make (`sds.members_and_directives.take_over_proposed`)."""

from collections.abc import Callable

from sds.checks.result import Answer
from sds.identity_and_secrets.values import Fingerprint
from sds.members_and_directives.onboarding_proposal import COULDNT_CHECK
from sds.members_and_directives.take_over_proposed import (
    BackupProof,
    OtherHost,
    StorageKind,
    TakenApp,
    TakenDatabase,
    TakenSource,
    TakenStorage,
    TakeOver,
    Unchecked,
)
from sds.record.fields import FieldError, Fields, as_text


def take_over_of(value: object) -> TakeOver:
    return _whole(value, _take_over)


def _take_over(held: Fields) -> TakeOver:
    return TakeOver(
        app=_whole(held.anything("app"), _app),
        source=_or_unchecked(held.anything("source"), lambda given: _whole(given, _source)),
        domains=_or_unchecked(held.anything("domains"), _texts),
        settings=_or_unchecked(held.anything("settings"), _texts),
        other_database_hosts=held.each("other_database_hosts", lambda each: _whole(each, _host)),
        settings_whose_host_couldnt_be_checked=held.texts("settings_whose_host_couldnt_be_checked"),
        storage=_or_unchecked(
            held.anything("storage"), lambda given: _each(given, lambda e: _whole(e, _storage))
        ),
        databases=held.each("databases", lambda each: _whole(each, _database)),
        list_fingerprint=Fingerprint(held.text("list_fingerprint")),
    )


def _app(held: Fields) -> TakenApp:
    return TakenApp(uuid=held.text("uuid"), name=_or_unchecked(held.anything("name"), as_text))


def _source(held: Fields) -> TakenSource:
    return TakenSource(repository=held.text("repository"), branch=held.text("branch"))


def _host(held: Fields) -> OtherHost:
    return OtherHost(host=held.text("host"), settings=held.texts("settings"))


def _storage(held: Fields) -> TakenStorage:
    return TakenStorage(
        kind=StorageKind(held.text("kind")),
        name=held.text("name"),
        mount_path=held.text("mount_path"),
        host_path=held.text_or_none("host_path"),
    )


def _database(held: Fields) -> TakenDatabase:
    return TakenDatabase(
        uuid=held.text("uuid"),
        engine=held.text("engine"),
        version=_or_unchecked(held.anything("version"), as_text),
        backup=_whole(held.anything("backup"), _backup),
    )


def _backup(held: Fields) -> BackupProof:
    return BackupProof(answer=Answer(held.text("answer")), reason=held.text("reason"))


def _whole[T](value: object, read: Callable[[Fields], T]) -> T:
    """What `read` makes of an object, with none of its fields left over."""
    held = Fields(value)
    made = read(held)
    held.end()
    return made


def _or_unchecked[T](value: object, read: Callable[[object], T]) -> T | Unchecked:
    """What `read` makes of a part, or why it couldn't be checked."""
    if type(value) is dict and COULDNT_CHECK in value:
        return _whole(value, lambda held: Unchecked(held.text(COULDNT_CHECK)))
    return read(value)


def _texts(value: object) -> tuple[str, ...]:
    return _each(value, as_text)


def _each[T](value: object, read: Callable[[object], T]) -> tuple[T, ...]:
    if type(value) is not list:
        raise FieldError("it holds something that isn't a list")
    return tuple(read(each) for each in value)
