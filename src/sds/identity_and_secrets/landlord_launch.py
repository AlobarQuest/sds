"""The landlord's contract for starting and removing a launch, stated here once. What every ask
shares, the name, the one refusal, and how an expiry is read, is in `landlord_replies`.

The landlord runs and removes only launches it created for the asking client, and it removes a
launch when its time limit passes, even if the instance has crashed (D-163). Of its six launch
asks, these are two. Running one command in a launch and closing its network are stated in
`landlord_launch_run`, reading its changed files out in `landlord_launch_read`, and writing files
into it in `landlord_launch_write`.

- Start: one `POST` to `START_PATH` on the landlord's host, with the body `{"work", "round",
  "number", "image", "repository", "commit", "cpu_millicores", "memory_mib", "time_limit_s"}` and
  nothing else (`StartAsk`). The work is a work's id; the round, and the launch's number within
  that round, are whole numbers from 1, and the three together name one launch, since a round may
  need more than one. The image is pinned by its digest (`PINNED_IMAGE`, rule 33). The repository
  is the landlord's name for one of the client's repositories, and the landlord puts a copy of the
  commit's files, 40 lowercase hex characters, in the launch. The limits are whole numbers from 1
  to `MOST_CPU_MILLICORES`, `MOST_MEMORY_MIB`, and `LONGEST_TIME_LIMIT_S`: the contract's bounds; a
  setting narrows them (rule 32). A value of another shape is the caller's mistake and raises
  `ValueError` before anything is sent, in words that don't repeat it; a repository's name of
  another shape is refused, `not_a_name`, as for every ask.
- `200`: started. Exactly `{"launch", "work", "round", "number", "expires_at"}`: the launch is the
  landlord's name for it (`RESOURCE_NAME`); the work, round, and number are the ones asked; the
  expiry is ISO 8601 with a zone, after the time asked and no later than the time limit plus
  `EXPIRY_ALLOWANCE` after the launch is made, which is at most `START_TIMEOUT` after it's asked
  for. Asking again for the same work, round, and number answers the same
  launch, started, while it stands (rule 21).
- `410`: ended. Exactly the work, round, and number asked: that launch was started and has since
  been removed, by a remove or its time limit, and the landlord never starts it again. The caller
  asks for a new number.
- Remove: one `POST` to `REMOVE_PATH`, with the body `{"launch": "<name>"}`, which names the launch
  it removes before it's sent (rule 25). `200`: removed; `410`: already gone, removed earlier or by
  its time limit; each exactly the launch asked. Both are done, so asking again is safe (rule 21).
- `403`, for either: the landlord's one refusal, as for every ask: a repository not on the client's
  list, or a launch the landlord didn't create for this client.
- Anything else couldn't check, and the landlord's text never reaches a reason.

The landlord answers a start only once it has fetched the commit and pulled the image, which takes
far longer than any other launch ask. So a start waits for `START_TIMEOUT`, not the caller's own
timeout. The landlord's area can't be imported here, so its tests hold it above the landlord's
limits. A start that got no answer in it is asked again, which is safe (rule 21).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, NoReturn, Protocol

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_deploy import COMMIT_KEY, is_a_commit
from sds.identity_and_secrets.landlord_replies import (
    EXPIRES_AT,
    REFUSED_STATUS,
    Refusal,
    is_a_name,
    is_the_refusal,
    zoned_time,
)
from sds.identity_and_secrets.outbound import Permit
from sds.propose.what_it_may_touch import check_text

START_PATH: Final = "/v1/launch/start"
REMOVE_PATH: Final = "/v1/launch/remove"
START_STATUS: Final = 200
REMOVE_STATUS: Final = 200
ENDED_STATUS: Final = 410
WORK_KEY: Final = "work"
ROUND_KEY: Final = "round"
NUMBER_KEY: Final = "number"
IMAGE_KEY: Final = "image"
REPOSITORY_KEY: Final = "repository"
CPU_KEY: Final = "cpu_millicores"
MEMORY_KEY: Final = "memory_mib"
TIME_LIMIT_KEY: Final = "time_limit_s"
LAUNCH_KEY: Final = "launch"
NAME_KEYS: Final = (WORK_KEY, ROUND_KEY, NUMBER_KEY)
START_KEYS: Final = frozenset(
    {*NAME_KEYS, IMAGE_KEY, REPOSITORY_KEY, COMMIT_KEY, CPU_KEY, MEMORY_KEY, TIME_LIMIT_KEY}
)
STARTED_KEYS: Final = frozenset({LAUNCH_KEY, *NAME_KEYS, EXPIRES_AT})
MOST_CPU_MILLICORES: Final = 64_000
MOST_MEMORY_MIB: Final = 65_536
LONGEST_TIME_LIMIT_S: Final = 86_400
# Seconds: the landlord's most for the image's pull (600) and for the commit's copy with every
# request tried three times (1440), and the rest for its asks of Docker.
START_TIMEOUT: Final = 2400.0
# The landlord's clock and the instance's may differ; a minute more allows for that.
EXPIRY_ALLOWANCE: Final = timedelta(seconds=60)
_COMPONENT: Final = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
_HOST_PART: Final = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
PINNED_IMAGE: Final = re.compile(
    rf"(?:{_HOST_PART}(?:\.{_HOST_PART})*(?::[0-9]+)?/)?{_COMPONENT}(?:/{_COMPONENT})*"
    r"@sha256:[0-9a-f]{64}"
)


class Start(Enum):
    STARTED = "started"
    ENDED = "ended"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare it with `is`")


class Remove(Enum):
    REMOVED = "removed"
    ALREADY_GONE = "already gone"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare it with `is`")


@dataclass(frozen=True)
class StartAsk:
    """What one start names. Every value but the repository's name is checked here and raises
    `ValueError`; a repository's name of another shape is refused by whoever sends the ask."""

    work: str
    round: int
    number: int
    image: str
    repository: str
    commit: str
    cpu_millicores: int
    memory_mib: int
    time_limit_s: int

    def __post_init__(self) -> None:
        check_text(self.work, "a work's id")
        check_whole(self.round, "a round")
        check_whole(self.number, "a launch's number")
        if not is_a_pinned_image(self.image):
            raise ValueError("an image is a name pinned by its digest, as name@sha256:<64 hex>")
        if not is_a_commit(self.commit):
            raise ValueError("a commit is 40 lowercase hex characters")
        check_whole(self.cpu_millicores, "a launch's CPU millicores", MOST_CPU_MILLICORES)
        check_whole(self.memory_mib, "a launch's memory in MiB", MOST_MEMORY_MIB)
        check_whole(self.time_limit_s, "a launch's time limit in seconds", LONGEST_TIME_LIMIT_S)

    def body(self) -> dict[str, object]:
        """The ask's body: its nine values, under the contract's keys."""
        return {
            WORK_KEY: self.work,
            ROUND_KEY: self.round,
            NUMBER_KEY: self.number,
            IMAGE_KEY: self.image,
            REPOSITORY_KEY: self.repository,
            COMMIT_KEY: self.commit,
            CPU_KEY: self.cpu_millicores,
            MEMORY_KEY: self.memory_mib,
            TIME_LIMIT_KEY: self.time_limit_s,
        }

    def names(self) -> dict[str, object]:
        """The work, round, and number that name the launch, as a reply about it gives them."""
        return launch_names(self.body())


@dataclass(frozen=True)
class StartAnswer:
    """Started gives the launch's name and its expiry; ended gives nothing more, since the caller
    asked for it; refused gives the refusal; couldn't check gives a reason. Each gives nothing
    else."""

    answer: Start
    launch: str | None = None
    expires_at: datetime | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Start) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Start`, and its reason is text")
        started = self.answer is Start.STARTED
        zoned = isinstance(self.expires_at, datetime) and self.expires_at.utcoffset() is not None
        if started and not (is_a_name(self.launch) and zoned):
            raise ValueError("started gives a launch's name and a zoned expiry")
        if not started and (self.launch, self.expires_at) != (None, None):
            raise ValueError("only started gives a launch's name and an expiry")
        check_rest(self.answer is Start.REFUSED, self.answer is Start.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare its `answer` with `is`")


@dataclass(frozen=True)
class RemoveAnswer:
    """Removed and already gone give the launch's name; refused gives the refusal; couldn't check
    gives a reason. Each gives nothing else."""

    answer: Remove
    launch: str | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Remove) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Remove`, and its reason is text")
        done = self.answer in (Remove.REMOVED, Remove.ALREADY_GONE)
        if is_a_name(self.launch) is not done or (not done and self.launch is not None):
            raise ValueError("removed and already gone give a launch's name; the others give none")
        check_rest(self.answer is Remove.REFUSED, self.answer is Remove.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare its `answer` with `is`")


def is_a_pinned_image(image: object) -> bool:
    return isinstance(image, str) and PINNED_IMAGE.fullmatch(image) is not None


def launch_names(body: Mapping[str, object]) -> dict[str, object]:
    """The work, round, and number in a start's body or a reply about it."""
    return {key: body[key] for key in NAME_KEYS}


def is_the_launch(given: Mapping[str, object], asked: StartAsk) -> bool:
    """Whether `given` names the launch `asked` names: each value equal, and of the same kind, so a
    round given as `true` or `2.0` isn't round 2."""
    expected = asked.names()
    return all(
        key in given and type(given[key]) is type(value) and given[key] == value
        for key, value in expected.items()
    )


def expiry_fault(
    expiry: datetime, now: datetime, asked: StartAsk, *, start_took: float = 0.0
) -> str | None:
    """Why a launch that expires at `expiry` isn't one `asked` could have started by `now`, or None:
    it has expired, or it outlives the time limit asked plus the allowance. `start_took` is the
    most seconds after `now` the launch can have been made: none, for a `now` after the reply."""
    if expiry <= now:
        return "the launch expires at or before the time asked"
    if expiry - now > timedelta(seconds=asked.time_limit_s + start_took) + EXPIRY_ALLOWANCE:
        return "the launch outlives the time limit asked, plus the allowance"
    return None


def start_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == START_PATH

    return permit


def remove_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == REMOVE_PATH

    return permit


def remove_body(launch: str) -> dict[str, str]:
    """The remove's body, which names the launch it removes; removed and already gone echo it."""
    return {LAUNCH_KEY: launch}


def start_answer_from(status: int, body: bytes, asked: StartAsk, now: datetime) -> StartAnswer:
    """The answer the landlord's reply gives to the start `asked`, asked at `now`."""
    parsed = object_from(body)
    if status == START_STATUS:
        return _started(parsed, asked, now)
    if status == ENDED_STATUS:
        if parsed is None or set(parsed) != set(NAME_KEYS) or not is_the_launch(parsed, asked):
            return couldnt_start("the landlord's ended reply isn't exactly the launch asked")
        return StartAnswer(Start.ENDED)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_start("the landlord's 403 reply isn't the contract's one refusal")
        return StartAnswer(Start.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_start(f"the landlord answered {status}, which its contract doesn't name")


def remove_answer_from(status: int, body: bytes, launch: str) -> RemoveAnswer:
    """The answer the landlord's reply gives to the remove of `launch`."""
    if status in (REMOVE_STATUS, ENDED_STATUS):
        if object_from(body) != remove_body(launch):
            return couldnt_remove("the landlord's reply isn't exactly the launch asked to remove")
        done = Remove.REMOVED if status == REMOVE_STATUS else Remove.ALREADY_GONE
        return RemoveAnswer(done, launch=launch)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_remove("the landlord's 403 reply isn't the contract's one refusal")
        return RemoveAnswer(Remove.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_remove(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_start(reason: str) -> StartAnswer:
    return StartAnswer(Start.COULDNT_CHECK, reason=reason)


def couldnt_remove(reason: str) -> RemoveAnswer:
    return RemoveAnswer(Remove.COULDNT_CHECK, reason=reason)


def _started(parsed: dict[str, object] | None, asked: StartAsk, now: datetime) -> StartAnswer:
    if parsed is None or set(parsed) != STARTED_KEYS:
        return couldnt_start(
            "the landlord's started reply doesn't have exactly the contract's keys"
        )
    if not is_the_launch(parsed, asked):
        return couldnt_start("the landlord's started reply is about a launch that wasn't asked")
    launch = parsed[LAUNCH_KEY]
    if not isinstance(launch, str) or not is_a_name(launch):
        return couldnt_start("the landlord's name for the launch isn't of the contract's shape")
    expiry = zoned_time(parsed[EXPIRES_AT])
    if expiry is None:
        return couldnt_start("the landlord's expiry isn't an ISO 8601 time with a zone")
    fault = expiry_fault(expiry, now, asked, start_took=START_TIMEOUT)
    if fault is not None:
        return couldnt_start(fault)
    return StartAnswer(Start.STARTED, launch=launch, expires_at=expiry)


def check_whole(value: object, what: str, most: int | None = None) -> None:
    """Raises `ValueError`, naming `what` and never `value`, unless `value` is a whole number from
    1 to `most`."""
    if type(value) is not int or value < 1:
        raise ValueError(f"{what} is a whole number, at least 1")
    if most is not None and value > most:
        raise ValueError(f"{what} is at most {most}")


class Answered(Protocol):
    """What every launch ask's answer gives besides its own: a refusal and a reason."""

    @property
    def refusal(self) -> Refusal | None: ...

    @property
    def reason(self) -> str: ...


def check_rest(refused: bool, couldnt: bool, answer: Answered) -> None:
    """Raises `ValueError` unless only refused gives a refusal and only couldn't check a reason."""
    if refused is not isinstance(answer.refusal, Refusal):
        raise ValueError("refused gives a refusal; the other answers give none")
    if couldnt is (not answer.reason.strip()):
        raise ValueError("couldn't check gives a reason; the other answers give none")
