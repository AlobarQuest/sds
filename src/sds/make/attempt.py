"""One attempt of Make for a change: what the model loop is asked, how it says the attempt ended,
and the module's read of that (D-163, D-169; rules 22, 30, 37).

An attempt is one whole run of the model loop in a round, in a launch of its own started at the
round's base (D-170). Make asks it as one model call, whose ask is `AttemptAsk`'s text: the launch,
what the approved proposal version restates and says would change, Propose's tasks for it as the
record keeps them (`BrokenDown`), or none, the file paths it may touch, the names of the commands
the member's footprint picks (D-166), and each command's time limit. Nothing in it is a secret
(rule 13). The tasks change only what the model is told, never the checks Verify runs (rule 34).
The loop reads the ask strictly before it acts (`attempt_asked`).

The loop replies with how the attempt ended (`Ended`), as `{"ended": "<value>"}` and nothing else. A
stage never reads a model's reply, so Make asks this module to read it (`READ_ASK`, passing the
model call's reply), and the module replies with the same words, read strictly (`read_ended`):
anything else is couldn't check. `Ended.STOPPED` is the Warden's stop (rule 35): the attempt and
what it spent count, as any attempt's do, but its round isn't failed, so once the stop is lifted
Make goes on to the next attempt the budget allows. Only `Ended.DONE` lets Make ask for the round's
commit; whether the change is right is Verify's (rule 22).
"""

import json
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import check_whole
from sds.identity_and_secrets.landlord_launch_read import is_a_writers_path
from sds.identity_and_secrets.landlord_replies import is_a_name
from sds.identity_and_secrets.named import named
from sds.modules.toolchain.npm_commands import NotDeclaredCommandsError, allowed_commands

MODULE: Final = "Make's model loop"
READ_ASK: Final = "how the model's attempt ended, read from its reply"
ENDED_KEY: Final = "ended"
ASK_KEYS: Final = frozenset(
    {"launch", "restatement", "what_would_change", "tasks", "may_touch", "commands", "time_limit_s"}
)
NOT_AN_ASK: Final = "the model loop's ask isn't of its contract's shape"
# An ask placed before Propose's tasks reached Make holds no tasks, and reads as having none.
_TASKS: Final = "tasks"


class Ended(Enum):
    DONE = "the model said it's done"
    MALFORMED = "the model's reply isn't one action SDS can use"
    MODEL_COULDNT_CHECK = "the model station couldn't check the model's reply"
    NO_COST_LEFT = "the model's cost was used before the attempt ended"
    NO_TURNS_LEFT = "the model took every turn an attempt has"
    LAUNCH_ENDED = "the landlord's launch couldn't go on"
    OVERSPENT = "a send cost more than the most it was allowed"
    STOPPED = "the Warden's stop ended the attempt"
    CUT_SHORT = "the attempt was cut short after a send, and how it ended isn't known"

    def __bool__(self) -> NoReturn:
        raise TypeError("an attempt ends one of several ways; compare it with `is`")


@dataclass(frozen=True)
class AttemptAsk:
    launch: str
    restatement: str
    what_would_change: str
    tasks: tuple[str, ...]
    may_touch: tuple[str, ...]
    commands: tuple[str, ...]
    time_limit_s: int

    def __post_init__(self) -> None:
        if not is_a_name(self.launch):
            raise ValueError("a launch is the landlord's name for it")
        if not all(type(text) is str for text in (self.restatement, self.what_would_change)):
            raise ValueError("what the version says is text")
        if type(self.tasks) is not tuple or not all(type(task) is str for task in self.tasks):
            raise ValueError("Propose's tasks are texts")
        if type(self.may_touch) is not tuple or not all(map(is_a_writers_path, self.may_touch)):
            raise ValueError("what it may touch is file paths the round writer takes")
        try:
            allowed_commands(self.commands)
        except NotDeclaredCommandsError as error:
            raise ValueError("the commands are names the toolchain module declares") from error
        check_whole(self.time_limit_s, "a command's time limit")

    def text(self) -> str:
        return json.dumps(
            {
                "launch": self.launch,
                "restatement": self.restatement,
                "what_would_change": self.what_would_change,
                "tasks": list(self.tasks),
                "may_touch": list(self.may_touch),
                "commands": list(self.commands),
                "time_limit_s": self.time_limit_s,
            }
        )


def attempt_asked(text: object) -> AttemptAsk:
    """The ask in `text`, or `ValueError` in fixed words for any other shape."""
    body = object_from(text) if type(text) is str else None
    if body is not None and set(body) == ASK_KEYS - {_TASKS}:
        body = body | {_TASKS: []}
    if body is None or set(body) != ASK_KEYS:
        raise ValueError(NOT_AN_ASK)
    launch, restatement, change = body["launch"], body["restatement"], body["what_would_change"]
    tasks = _texts(body[_TASKS])
    may_touch, commands = _texts(body["may_touch"]), _texts(body["commands"])
    limit = body["time_limit_s"]
    if not (isinstance(launch, str) and isinstance(restatement, str) and isinstance(change, str)):
        raise ValueError(NOT_AN_ASK)
    if tasks is None or may_touch is None or commands is None or type(limit) is not int:
        raise ValueError(NOT_AN_ASK)
    try:
        return AttemptAsk(launch, restatement, change, tasks, may_touch, commands, limit)
    except ValueError as error:
        raise ValueError(NOT_AN_ASK) from error


def _texts(value: object) -> tuple[str, ...] | None:
    if type(value) is not list:
        return None
    texts = tuple(each for each in value if isinstance(each, str))
    return texts if len(texts) == len(value) else None


def ended_reply(ended: Ended) -> str:
    return json.dumps({ENDED_KEY: ended.value})


def read_ended(data: object) -> Ended | None:
    """How the attempt ended, from the loop's reply or the module's, or None for anything else."""
    body = object_from(data) if type(data) is str else None
    if body is None or set(body) != {ENDED_KEY}:
        return None
    return named(Ended, body[ENDED_KEY])
