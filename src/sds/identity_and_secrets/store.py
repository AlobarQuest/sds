"""Reading one secret, and writing one, by name, at the store that serves one client (rule 12).

The contract has no vendor in it. A store is anything with the client it serves and a `look_up`
that answers for one name; a writer is anything with the client it serves and a `write_value` that
answers for one name and one value. Reading and writing are two contracts, so a part that only
reads is never handed something that writes (rule 26).

`read` and `write` are the one way in to each: they check the name and the client before the store
is asked, and check the store's reply before it's used (rule 30). How a vendor identifies a secret
is its adapter's business; the name here is the one the code uses.
"""

from dataclasses import dataclass
from enum import Enum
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
    try:
        reply = store.look_up(name)
    except Exception as error:
        # Not swallowed: a store that fails gives couldn't check, the third answer, naming only
        # the error's type, since an adapter's message can hold a value. Nothing here logs.
        reason = f"the store raised {type(error).__name__}"
        return StoreAnswer(name, Read.COULDNT_CHECK, reason=reason)
    if not isinstance(reply, StoreAnswer):
        return StoreAnswer(name, Read.COULDNT_CHECK, reason="the store's reply wasn't an answer")
    if reply.name != name:
        return StoreAnswer(name, Read.COULDNT_CHECK, reason="the store answered for another name")
    return reply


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
    if not isinstance(value, SecretValue):
        raise ValueError("a write's value isn't a secret's value")
    try:
        reply = store.write_value(name, value)
    except Exception as error:
        # Not swallowed: as for `read`, a store that fails gives couldn't check naming only the
        # error's type, since the write may have landed and the message can hold the value.
        reason = f"the store raised {type(error).__name__}"
        return WriteAnswer(name, Write.COULDNT_CHECK, reason=reason)
    if not isinstance(reply, WriteAnswer):
        return WriteAnswer(name, Write.COULDNT_CHECK, reason="the store's reply wasn't an answer")
    if reply.name != name:
        return WriteAnswer(name, Write.COULDNT_CHECK, reason="the store answered for another name")
    if value.reveal() in reply.reason:
        return WriteAnswer(name, Write.COULDNT_CHECK, reason="the store's reason held the value")
    return reply


def _check_asked(name: str, client: Client, served: Client) -> None:
    """Refuses a name of the wrong shape without repeating it, since it may be a value put where a
    name goes, and another client's secret by name."""
    if not is_a_name(name):
        raise ValueError("not a secret's name: lowercase letters and underscores only")
    if not isinstance(client, Client) or client != served:
        raise PermissionError(f"{name} is another client's secret; this store serves one client")
