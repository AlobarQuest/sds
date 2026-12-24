"""When a secret SDS makes for itself last changed, read from the store that serves one client
(house rule 2; rules 12 and 30).

A store's `changed_at` answers for one name: when its value last changed, with a zone; not there;
or couldn't check with a reason that never holds a value. `changed_at` here is the one way in: it
checks the name and client before the store is asked, and the store's reply before it's used. A
rotation's swap writes the secret's value, so the time it gives is the last rotation's, or the
secret's making.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, NoReturn, Protocol

from sds.instance.setting_names import is_a_name
from sds.members_and_directives.people import Client

# The age at which a secret is due a new value (house rule 2). A setting may only shorten it.
ROTATION_AGE: Final = timedelta(days=90)


class Changed(Enum):
    AT = "changed at"
    NOT_THERE = "not there"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a secret's age has three answers; compare it with `is`")


@dataclass(frozen=True)
class ChangedAnswer:
    """`at` is given only with `Changed.AT`, with a zone; couldn't check gives a reason."""

    name: str
    answer: Changed
    at: datetime | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Changed) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Changed`, and its reason is text")
        at_given = type(self.at) is datetime and self.at.utcoffset() is not None
        if (self.answer is Changed.AT) is not at_given:
            raise ValueError("changed at gives a time with a zone; the other answers give none")
        if (self.answer is Changed.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a secret's age has three answers; compare its `answer` with `is`")


class ReadsAges(Protocol):
    client: Client

    def changed_at(self, name: str) -> object:
        """When the secret `name` last changed. Whatever isn't a `ChangedAnswer` for `name`, or
        raises, couldn't check."""
        ...


def changed_at(store: ReadsAges, client: Client, name: str) -> ChangedAnswer:
    """When `client`'s secret `name` last changed: at a time, not there, or couldn't check."""
    if not is_a_name(name):
        raise ValueError("not a secret's name: lowercase letters and underscores only")
    if not isinstance(client, Client) or client != store.client:
        raise PermissionError(f"{name} is another client's secret; this store serves one client")
    try:
        reply = store.changed_at(name)
    except Exception as error:
        # Not swallowed: a store that fails gives couldn't check, naming only the error's type,
        # since an adapter's message can hold a value. Nothing here logs.
        return ChangedAnswer(
            name, Changed.COULDNT_CHECK, reason=f"the store raised {type(error).__name__}"
        )
    if not isinstance(reply, ChangedAnswer) or reply.name != name:
        return ChangedAnswer(
            name, Changed.COULDNT_CHECK, reason="the store's reply wasn't an answer"
        )
    return reply
