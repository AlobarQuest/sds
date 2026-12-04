"""Reading one secret, and writing one, by name, at the store that serves one client (rule 12);
and making, reading, writing, and deleting a rotation's temporary secret.

The contract has no vendor in it. A store is anything with the client it serves and a `look_up`
that answers for one name; a writer is anything with the client it serves and a `write_value` that
answers for one name and one value. Reading and writing are two contracts, so a part that only
reads is never handed something that writes (rule 26).

A `TemporarySecrets` makes a temporary secret in SDS's own project for the client, for a work and
the name of the secret it rotates, and gives back its ID, which the work's record keeps; then reads,
writes, and deletes it by that ID, with the same work and name.

`read`, `write`, and the four temporary secret functions are the one way in to each: they check
what's asked before the store is asked, and check the store's reply before it's used (rule 30). For
a secret the code names, the name here is the one the code uses and how a vendor identifies it is
its adapter's business; a temporary secret's ID is the vendor's, kept as text the contract doesn't
read.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from functools import partial
from typing import NoReturn, Protocol

from sds.identity_and_secrets.values import SecretValue
from sds.instance.setting_names import is_a_name
from sds.members_and_directives.people import Client


class Read(Enum):
    THE_VALUE = "the value"
    NOT_THERE = "not there"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare it with `is`")


@dataclass(frozen=True)
class StoreAnswer:
    """The store's answer for one name. Only the value holds one; couldn't check says why."""

    name: str
    answer: Read
    value: SecretValue | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not isinstance(self.reason, str):
            raise ValueError("an answer's name and reason are text")
        if not isinstance(self.answer, Read):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        expected = SecretValue if self.answer is Read.THE_VALUE else type(None)
        if type(self.value) is not expected:
            raise ValueError("only the value holds a secret's value, and it always does")
        if (self.answer is Read.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare its `answer` with `is`")


class Write(Enum):
    WRITTEN = "written"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a write has three answers; compare it with `is`")


@dataclass(frozen=True)
class WriteAnswer:
    """The store's answer for one write. Refused and couldn't check say why; written doesn't."""

    name: str
    answer: Write
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not isinstance(self.reason, str):
            raise ValueError("an answer's name and reason are text")
        if not isinstance(self.answer, Write):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        if (self.answer is Write.WRITTEN) is bool(self.reason.strip()):
            raise ValueError("refused and couldn't check gives a reason; written gives none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a write has three answers; compare its `answer` with `is`")


class SecretStore(Protocol):
    client: Client

    def look_up(self, name: str) -> object:
        """The store's answer for `name`. Its reason never holds a secret's value.

        Whatever isn't a `StoreAnswer` for `name`, or raises, couldn't check.
        """
        ...


def read(store: SecretStore, client: Client, name: str) -> StoreAnswer:
    """`client`'s secret `name`: the value, not there, or couldn't check.

    A name of the wrong shape is refused without repeating it, since it may be a value put where a
    name goes. Another client's secret is refused by name. Neither asks the store.
    """
    _check_asked(name, client, store.client)
    couldnt = partial(StoreAnswer, name, Read.COULDNT_CHECK)
    return _answer_for(name, StoreAnswer, lambda: store.look_up(name), couldnt)


class SecretWriter(Protocol):
    client: Client

    def write_value(self, name: str, value: SecretValue) -> object:
        """The store's answer for writing `value` into the secret `name`. Its reason never holds
        a secret's value.

        Whatever isn't a `WriteAnswer` for `name`, or raises, couldn't check.
        """
        ...


def write(store: SecretWriter, client: Client, name: str, value: SecretValue) -> WriteAnswer:
    """Writes `value` into `client`'s secret `name`: written, refused, or couldn't check.

    The name and the client are checked as `read` checks them, and a value that isn't a
    `SecretValue` is refused without repeating it. None of them asks the store.
    """
    _check_asked(name, client, store.client)
    _check_value(value)
    couldnt = partial(WriteAnswer, name, Write.COULDNT_CHECK)
    return _answer_for(name, WriteAnswer, lambda: store.write_value(name, value), couldnt, value)


class Create(Enum):
    CREATED = "created"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a create has three answers; compare it with `is`")


@dataclass(frozen=True)
class CreateAnswer:
    """The store's answer for making a temporary secret. Created gives the temporary secret's ID;
    refused and couldn't check say why, and give none."""

    name: str
    answer: Create
    secret_id: str = ""
    reason: str = ""

    def __post_init__(self) -> None:
        _check_text(self.name, self.secret_id, self.reason)
        if not isinstance(self.answer, Create):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        created = self.answer is Create.CREATED
        if created is not bool(self.secret_id.strip()) or created is bool(self.reason.strip()):
            raise ValueError("created gives an ID and no reason; the other answers, the reverse")

    def __bool__(self) -> NoReturn:
        raise TypeError("a create has three answers; compare its `answer` with `is`")


class TemporaryRead(Enum):
    THE_VALUE = "the value"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a read by ID has three answers; compare it with `is`")


@dataclass(frozen=True)
class TemporaryReadAnswer:
    """The store's answer for reading a temporary secret by its ID. Only the value holds one;
    refused and couldn't check say why."""

    name: str
    answer: TemporaryRead
    value: SecretValue | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        _check_text(self.name, self.reason)
        if not isinstance(self.answer, TemporaryRead):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        the_value = self.answer is TemporaryRead.THE_VALUE
        if type(self.value) is not (SecretValue if the_value else type(None)):
            raise ValueError("only the value holds a secret's value, and it always does")
        if the_value is bool(self.reason.strip()):
            raise ValueError("refused and couldn't check give a reason; the value gives none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read by ID has three answers; compare its `answer` with `is`")


class Delete(Enum):
    DELETED = "deleted"
    REFUSED = "refused"
    # The token can't read the ID: it's already deleted, wrong, or out of the token's reach, which
    # look the same. Never deleted: the caller, which holds the record, decides.
    NOT_THERE = "not there"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a delete has four answers; compare it with `is`")


@dataclass(frozen=True)
class DeleteAnswer:
    """The store's answer for deleting a temporary secret. Refused and couldn't check say why;
    deleted and not there don't."""

    name: str
    answer: Delete
    reason: str = ""

    def __post_init__(self) -> None:
        _check_text(self.name, self.reason)
        if not isinstance(self.answer, Delete):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        says_why = self.answer in (Delete.REFUSED, Delete.COULDNT_CHECK)
        if says_why is not bool(self.reason.strip()):
            raise ValueError(
                "refused and couldn't check give a reason; the other answers give none"
            )

    def __bool__(self) -> NoReturn:
        raise TypeError("a delete has four answers; compare its `answer` with `is`")


class TemporarySecrets(Protocol):
    """A rotation's temporary secret, in SDS's own project for the client, named by the work and
    the main secret's name, and by its ID once it's made. Each answer's reason never holds a
    secret's value; whatever isn't the operation's answer for `name`, or raises, couldn't check."""

    client: Client

    def create_temporary(self, work: str, name: str, value: SecretValue) -> object:
        """Makes the temporary secret for `work` and the main secret `name`, holding `value`, or
        writes `value` into it when it's already made. Created gives its ID."""
        ...

    def read_temporary(self, work: str, name: str, secret_id: str) -> object:
        """The temporary secret `secret_id`'s value, refused when it isn't the temporary secret
        for `work` and `name`."""
        ...

    def write_temporary(self, work: str, name: str, secret_id: str, value: SecretValue) -> object:
        """Writes `value` into the temporary secret `secret_id`, refused as a read by ID is."""
        ...

    def delete_temporary(self, work: str, name: str, secret_id: str) -> object:
        """Deletes the temporary secret `secret_id`, refused as a read by ID is. The caller writes
        what it will delete in the record first (rule 25)."""
        ...


def create_temporary(
    store: TemporarySecrets, client: Client, work: str, name: str, value: SecretValue
) -> CreateAnswer:
    """Makes `client`'s temporary secret for `work` and its secret `name`, holding `value`:
    created with its ID, refused, or couldn't check. Repeated after an earlier create ends, it makes
    no second one. One create for each work and name at a time is the caller's to ensure.

    The work, the name, the client, and the value are checked before the store is asked.
    """
    _check_temporary(work, name, client, store.client)
    _check_value(value)
    couldnt = partial(CreateAnswer, name, Create.COULDNT_CHECK)
    ask = partial(store.create_temporary, work, name, value)
    return _answer_for(name, CreateAnswer, ask, couldnt, value)


def read_temporary(
    store: TemporarySecrets, client: Client, work: str, name: str, secret_id: str
) -> TemporaryReadAnswer:
    """The value of `client`'s temporary secret `secret_id`, for `work` and its secret `name`:
    the value, refused, or couldn't check."""
    _check_temporary(work, name, client, store.client, secret_id)
    couldnt = partial(TemporaryReadAnswer, name, TemporaryRead.COULDNT_CHECK)
    ask = partial(store.read_temporary, work, name, secret_id)
    return _answer_for(name, TemporaryReadAnswer, ask, couldnt)


def write_temporary(
    store: TemporarySecrets,
    client: Client,
    work: str,
    name: str,
    secret_id: str,
    value: SecretValue,
) -> WriteAnswer:
    """Writes `value` into `client`'s temporary secret `secret_id`, for `work` and its secret
    `name`: written, refused, or couldn't check."""
    _check_temporary(work, name, client, store.client, secret_id)
    _check_value(value)
    couldnt = partial(WriteAnswer, name, Write.COULDNT_CHECK)
    ask = partial(store.write_temporary, work, name, secret_id, value)
    return _answer_for(name, WriteAnswer, ask, couldnt, value)


def delete_temporary(
    store: TemporarySecrets, client: Client, work: str, name: str, secret_id: str
) -> DeleteAnswer:
    """Deletes `client`'s temporary secret `secret_id`, for `work` and its secret `name`:
    deleted, refused, not there, or couldn't check."""
    _check_temporary(work, name, client, store.client, secret_id)
    couldnt = partial(DeleteAnswer, name, Delete.COULDNT_CHECK)
    ask = partial(store.delete_temporary, work, name, secret_id)
    return _answer_for(name, DeleteAnswer, ask, couldnt)


class _Answer(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def reason(self) -> str: ...


def _answer_for[A: _Answer](
    name: str,
    kind: type[A],
    ask: Callable[[], object],
    couldnt: Callable[..., A],
    value: SecretValue | None = None,
) -> A:
    """The store's reply to `ask`, when it's a `kind` for `name` whose reason doesn't hold
    `value`; otherwise couldn't check, from `couldnt`, with why."""
    try:
        reply = ask()
    except Exception as error:
        # Not swallowed: a store that fails gives couldn't check, the third answer, naming only
        # the error's type, since an adapter's message can hold a value, and a write may have
        # landed. Nothing here logs.
        return couldnt(reason=f"the store raised {type(error).__name__}")
    if not isinstance(reply, kind):
        return couldnt(reason="the store's reply wasn't an answer")
    if reply.name != name:
        return couldnt(reason="the store answered for another name")
    if value is not None and value.reveal() in reply.reason:
        return couldnt(reason="the store's reason held the value")
    return reply


def _check_text(*parts: object) -> None:
    if not all(isinstance(part, str) for part in parts):
        raise ValueError("an answer's name, ID, and reason are text")


def _check_value(value: object) -> None:
    if not isinstance(value, SecretValue):
        raise ValueError("a write's value isn't a secret's value")


def _check_temporary(
    work: object, name: str, client: Client, served: Client, secret_id: object = "an ID"
) -> None:
    """Checks a temporary secret's work and ID, then the name and client as `_check_asked` does.
    Neither the work nor the ID is repeated: they're the caller's, from the record."""
    if not isinstance(work, str) or not work.strip():
        raise ValueError("a temporary secret names its work")
    if not isinstance(secret_id, str) or not secret_id.strip():
        raise ValueError("the temporary secret's ID isn't text")
    _check_asked(name, client, served)


def _check_asked(name: str, client: Client, served: Client) -> None:
    """Refuses a name of the wrong shape without repeating it, since it may be a value put where a
    name goes, and another client's secret by name."""
    if not is_a_name(name):
        raise ValueError("not a secret's name: lowercase letters and underscores only")
    if not isinstance(client, Client) or client != served:
        raise PermissionError(f"{name} is another client's secret; this store serves one client")
