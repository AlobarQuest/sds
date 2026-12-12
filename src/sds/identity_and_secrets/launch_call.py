"""The landlord's launch start and remove as calls: what Make asks the secret store module, and what
it replies.

A launch is started or removed in a module call to `landlord_replies.MODULE`, whose landlord caller
makes the ask. A call's ask and a reply's data are text, so each is a JSON object. A start's ask
holds the nine values the landlord's contract sends (`landlord_launch`), and nothing else; a
remove's holds the launch's name. A start's reply holds the work, round, and number asked, the
answer by its value, for started the launch's name and its expiry, and for refused the refusal's
value as `refused`. A remove's reply holds the launch's name, the answer by its value, and for
refused the refusal's value. The same answer gives the same text.

A reply never holds a couldn't check's reason, which can come from what the landlord said.
`read_start_reply` and `read_remove_reply` are strict (rule 30) and never raise on the reply: text
of any other shape, an unknown answer or refusal, and a launch other than the one asked give
couldn't check, in fixed words that never repeat the reply (rule 23). A couldn't check reply gives
`COULDNT_START` or `COULDNT_REMOVE`, so the caller has one path for every couldn't check.
"""

from datetime import datetime
from enum import Enum
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.identity_and_secrets.landlord_deploy import COMMIT_KEY
from sds.identity_and_secrets.landlord_launch import (
    CPU_KEY,
    IMAGE_KEY,
    LAUNCH_KEY,
    MEMORY_KEY,
    NAME_KEYS,
    NUMBER_KEY,
    REPOSITORY_KEY,
    ROUND_KEY,
    START_KEYS,
    TIME_LIMIT_KEY,
    WORK_KEY,
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
    StartAsk,
    couldnt_remove,
    couldnt_start,
    expiry_fault,
    is_the_launch,
    remove_body,
)
from sds.identity_and_secrets.landlord_replies import (
    ANSWER,
    EXPIRES_AT,
    REFUSED_KEY,
    is_a_name,
    refusal_named,
    zoned_time,
)

START_REPLY_KEYS: Final = frozenset({*NAME_KEYS, ANSWER})
REMOVE_REPLY_KEYS: Final = frozenset({LAUNCH_KEY, ANSWER})

COULDNT_START: Final = "the secret store module couldn't check the launch's start"
COULDNT_REMOVE: Final = "the secret store module couldn't check the launch's remove"
NOT_AN_OBJECT: Final = "the launch's reply isn't one JSON object with each key named once"
NOT_AN_ANSWER: Final = "the launch's reply doesn't hold the ask's answer"
NOT_ITS_KEYS: Final = "the launch's reply's keys aren't the ask's for its answer"
NOT_ASKED: Final = "the launch's reply is about a launch that wasn't asked"
NOT_A_LAUNCH: Final = "the launch's reply's name or expiry isn't of the contract's shape"
NOT_IN_TIME: Final = "the launch's reply's expiry has passed or outlives the time limit asked"
NOT_A_REFUSAL: Final = "the launch's reply's refusal isn't one the landlord gives"
REASONS: Final = frozenset(
    {
        COULDNT_START,
        COULDNT_REMOVE,
        NOT_AN_OBJECT,
        NOT_AN_ANSWER,
        NOT_ITS_KEYS,
        NOT_ASKED,
        NOT_A_LAUNCH,
        NOT_IN_TIME,
        NOT_A_REFUSAL,
    }
)


def start_ask(asked: StartAsk) -> str:
    """The ask to start the launch `asked` names. A repository's name of another shape is refused
    with `ValueError`."""
    if type(asked) is not StartAsk:
        raise ValueError("a start's ask is made from a `StartAsk`")
    _check_repository(asked.repository)
    return compact_text(asked.body())


def start_asked(text: str) -> StartAsk:
    """The launch an ask names, for the module that's asked. Anything but the shape `start_ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != START_KEYS:
        raise ValueError("the ask isn't one JSON object holding a start's nine values")
    asked = StartAsk(
        work=_text(body[WORK_KEY]),
        round=_whole(body[ROUND_KEY]),
        number=_whole(body[NUMBER_KEY]),
        image=_text(body[IMAGE_KEY]),
        repository=_text(body[REPOSITORY_KEY]),
        commit=_text(body[COMMIT_KEY]),
        cpu_millicores=_whole(body[CPU_KEY]),
        memory_mib=_whole(body[MEMORY_KEY]),
        time_limit_s=_whole(body[TIME_LIMIT_KEY]),
    )
    _check_repository(asked.repository)
    return asked


def start_reply(asked: StartAsk, answer: StartAnswer) -> str:
    """The reply's text for the start `asked` names. Anything but a start's answer is refused with
    `ValueError`."""
    if type(asked) is not StartAsk:
        raise ValueError("a start's reply is about a `StartAsk`")
    if type(answer) is not StartAnswer:
        raise ValueError("a start's reply holds a start's answer")
    written = asked.names() | {ANSWER: answer.answer.value}
    if answer.launch is not None and answer.expires_at is not None:
        written |= {LAUNCH_KEY: answer.launch, EXPIRES_AT: answer.expires_at.isoformat()}
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_start_reply(text: object, asked: StartAsk, now: datetime) -> StartAnswer:
    """The start's answer in a reply's text, which is expected to be about the launch `asked`
    names, read at `now`: a launch that has expired by then, or that outlives the time limit
    asked, isn't started. Anything but a `StartAsk` or a zoned time is the caller's mistake,
    refused with `ValueError`."""
    _check_reading(asked, now)
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_start(NOT_AN_OBJECT)
    answer = _named(Start, body.get(ANSWER))
    if answer is None:
        return couldnt_start(NOT_AN_ANSWER)
    given = {Start.STARTED: {LAUNCH_KEY, EXPIRES_AT}, Start.REFUSED: {REFUSED_KEY}}
    if set(body) != START_REPLY_KEYS | given.get(answer, set()):
        return couldnt_start(NOT_ITS_KEYS)
    if not is_the_launch(body, asked):
        return couldnt_start(NOT_ASKED)
    if answer is Start.STARTED:
        return _started(body[LAUNCH_KEY], body[EXPIRES_AT], asked, now)
    if answer is Start.ENDED:
        return StartAnswer(Start.ENDED)
    if answer is Start.REFUSED:
        refusal = refusal_named(body[REFUSED_KEY])
        if refusal is None:
            return couldnt_start(NOT_A_REFUSAL)
        return StartAnswer(Start.REFUSED, refusal=refusal)
    return couldnt_start(COULDNT_START)


def remove_ask(launch: str) -> str:
    """The ask to remove the launch the landlord names `launch`, which names it before it's sent.
    A name of another shape is refused with `ValueError`."""
    return compact_text(remove_body(_launch_named(launch)))


def remove_asked(text: str) -> str:
    """The launch an ask names, for the module that's asked. Anything but the shape `remove_ask`
    writes is refused with `ValueError`, which doesn't repeat the ask."""
    body = object_from(text) if type(text) is str else None
    if body is None or set(body) != {LAUNCH_KEY}:
        raise ValueError("the ask isn't one JSON object holding a launch's name")
    return _launch_named(body[LAUNCH_KEY])


def remove_reply(launch: str, answer: RemoveAnswer) -> str:
    """The reply's text for the remove of `launch`. Anything but a remove's answer, or a remove of
    another launch, is refused with `ValueError`."""
    written: dict[str, str] = remove_body(_launch_named(launch))
    if type(answer) is not RemoveAnswer:
        raise ValueError("a remove's reply holds a remove's answer")
    if answer.launch is not None and answer.launch != launch:
        raise ValueError("a remove is of the launch asked")
    written[ANSWER] = answer.answer.value
    if answer.refusal is not None:
        written[REFUSED_KEY] = answer.refusal.value
    return compact_text(written)


def read_remove_reply(text: object, launch: str) -> RemoveAnswer:
    """The remove's answer in a reply's text, which is expected to be about `launch`. A name that
    isn't one is the caller's mistake, refused with `ValueError`."""
    asking = remove_body(_launch_named(launch))
    body = object_from(text) if type(text) is str else None
    if body is None:
        return couldnt_remove(NOT_AN_OBJECT)
    answer = _named(Remove, body.get(ANSWER))
    if answer is None:
        return couldnt_remove(NOT_AN_ANSWER)
    if set(body) != (REMOVE_REPLY_KEYS | ({REFUSED_KEY} if answer is Remove.REFUSED else set())):
        return couldnt_remove(NOT_ITS_KEYS)
    if body[LAUNCH_KEY] != asking[LAUNCH_KEY]:
        return couldnt_remove(NOT_ASKED)
    if answer in (Remove.REMOVED, Remove.ALREADY_GONE):
        return RemoveAnswer(answer, launch=launch)
    if answer is Remove.REFUSED:
        refusal = refusal_named(body[REFUSED_KEY])
        if refusal is None:
            return couldnt_remove(NOT_A_REFUSAL)
        return RemoveAnswer(Remove.REFUSED, refusal=refusal)
    return couldnt_remove(COULDNT_REMOVE)


def _named[E: Enum](kinds: type[E], value: object) -> E | None:
    return next((each for each in kinds if each.value == value), None)


def _check_reading(asked: object, now: object) -> None:
    if type(asked) is not StartAsk:
        raise ValueError("a start's reply is read about a `StartAsk`")
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("the time a reply is read is a datetime with a zone")


def _started(launch: object, expires_at: object, asked: StartAsk, now: datetime) -> StartAnswer:
    expiry = zoned_time(expires_at)
    if not isinstance(launch, str) or not is_a_name(launch) or expiry is None:
        return couldnt_start(NOT_A_LAUNCH)
    if expiry_fault(expiry, now, asked) is not None:
        return couldnt_start(NOT_IN_TIME)
    return StartAnswer(Start.STARTED, launch=launch, expires_at=expiry)


def _launch_named(launch: object) -> str:
    if not isinstance(launch, str) or not is_a_name(launch):
        raise ValueError("a remove names the landlord's name for a launch")
    return launch


def _check_repository(repository: str) -> None:
    if not is_a_name(repository):
        raise ValueError("a start names the landlord's name for one of the client's repositories")


def _text(value: object) -> str:
    if type(value) is not str:
        raise ValueError("a start's work, image, repository, and commit are text")
    return value


def _whole(value: object) -> int:
    if type(value) is not int:
        raise ValueError("a start's round, number, and limits are whole numbers")
    return value
