"""The landlord's contract for running one command in a launch and closing its network, stated here
once. Starting and removing a launch are stated in `landlord_launch`, and what every ask shares,
the name and the one refusal, in `landlord_replies`.

The landlord runs a command only in a launch it created for the asking client, and runs it with no
shell (D-163). A launch has the internet for its install step only: the landlord then closes its
network for good, before any code from the install, the member, or a model runs in it, and once
closed a launch's network reaches nothing for the rest of its life (D-164). Close is one way: no ask
opens a launch's network again. Of the landlord's six launch asks, reading a launch's changed
files out is stated in `landlord_launch_read`, and writing files into it in `landlord_launch_write`.

- Run: one `POST` to `RUN_PATH` on the landlord's host, with the body `{"launch", "step",
  "command", "time_limit_s"}` and nothing else (`RunAsk`). The launch is the landlord's name for it
  (`RESOURCE_NAME`); a name of another shape is refused, `not_a_name`, before anything is sent. The
  step is the command's number within that launch, a whole number from 1, from one sequence that a
  run's steps share with a write's; the launch and step name one act, here a run. The command is an
  argument list, never a shell line: 1 to `MOST_ARGUMENTS` strings, the first not empty, none
  holding a NUL, each at most `LONGEST_ARGUMENT` characters. The time limit is a whole number from 1
  to `LONGEST_TIME_LIMIT_S`, and the landlord stops the command when it passes. Any other value of
  another shape is the caller's mistake and raises `ValueError` before anything is sent, in words
  that don't repeat it.
- The landlord runs a launch's step once. Asking again for the same launch and step answers that
  one run, running or finished, and never runs it a second time (rule 21).
- `200`: finished. Exactly `{"launch", "step", "command", "exit_code", "output", "output_cut",
  "network"}`: the launch, step, and command are the ones asked, so a reply whose command differs is
  couldn't check, since the landlord ran something else under that step (rule 30). The exit code is
  a whole number from 0 to `MOST_EXIT_CODE`, or `null` when the command's time limit passed and the
  landlord stopped it: timed out. The output is what the command wrote to its output and error
  streams together, at most `MOST_OUTPUT_BYTES` bytes as UTF-8; when there was more, the landlord
  keeps the end and `output_cut` is `true`. The network is `"open"` or `"closed"`: the launch's
  network while the command ran.
- `202`: still running. Exactly the launch and step asked; the caller asks again later.
- Close: one `POST` to `CLOSE_PATH`, with the body `{"launch": "<name>"}`. `200`: closed, exactly
  the launch asked; asking again on a closed launch answers closed again (rule 21).
- `410`, for either: the launch is gone, removed or past its time limit. Exactly the launch asked.
- `403`, for either: the landlord's one refusal, as for every ask: a launch the landlord didn't
  create for this client.
- Anything else couldn't check, and the landlord's text never reaches a reason.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn, Protocol, TypeGuard

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import (
    ENDED_STATUS,
    LAUNCH_KEY,
    LONGEST_TIME_LIMIT_S,
    TIME_LIMIT_KEY,
    check_rest,
    check_whole,
)
from sds.identity_and_secrets.landlord_replies import REFUSED_STATUS, Refusal, is_the_refusal
from sds.identity_and_secrets.named import named
from sds.identity_and_secrets.outbound import Permit

RUN_PATH: Final = "/v1/launch/run"
CLOSE_PATH: Final = "/v1/launch/close-network"
FINISHED_STATUS: Final = 200
RUNNING_STATUS: Final = 202
CLOSED_STATUS: Final = 200
STEP_KEY: Final = "step"
COMMAND_KEY: Final = "command"
EXIT_CODE_KEY: Final = "exit_code"
OUTPUT_KEY: Final = "output"
OUTPUT_CUT_KEY: Final = "output_cut"
NETWORK_KEY: Final = "network"
RUN_NAME_KEYS: Final = (LAUNCH_KEY, STEP_KEY)
RUN_KEYS: Final = frozenset({*RUN_NAME_KEYS, COMMAND_KEY, TIME_LIMIT_KEY})
FINISHED_KEYS: Final = frozenset(
    {*RUN_NAME_KEYS, COMMAND_KEY, EXIT_CODE_KEY, OUTPUT_KEY, OUTPUT_CUT_KEY, NETWORK_KEY}
)
MOST_ARGUMENTS: Final = 256
LONGEST_ARGUMENT: Final = 4_096
MOST_OUTPUT_BYTES: Final = 65_536
MOST_EXIT_CODE: Final = 255


class Network(Enum):
    OPEN = "open"
    CLOSED = "closed"

    def __bool__(self) -> NoReturn:
        raise TypeError("a launch's network is open or closed; compare it with `is`")


class Run(Enum):
    FINISHED = "finished"
    RUNNING = "running"
    GONE = "gone"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare it with `is`")


class Close(Enum):
    CLOSED = "closed"
    GONE = "gone"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare it with `is`")


@dataclass(frozen=True)
class RunAsk:
    """What one run names. Every value but the launch's name is checked here and raises
    `ValueError`; a launch's name of another shape is refused by whoever sends the ask. A command
    given as a list is kept as a tuple."""

    launch: str
    step: int
    command: tuple[str, ...]
    time_limit_s: int

    def __post_init__(self) -> None:
        check_whole(self.step, "a command's step")
        object.__setattr__(self, "command", checked_command(self.command))
        check_whole(self.time_limit_s, "a command's time limit in seconds", LONGEST_TIME_LIMIT_S)

    def body(self) -> dict[str, object]:
        """The ask's body: its four values, under the contract's keys, the command as a list."""
        return {
            LAUNCH_KEY: self.launch,
            STEP_KEY: self.step,
            COMMAND_KEY: list(self.command),
            TIME_LIMIT_KEY: self.time_limit_s,
        }


@dataclass(frozen=True)
class RunAnswer:
    """Finished gives the exit code, or none when the command timed out, whether it timed out, the
    output, whether it was cut, and the network while it ran; running and gone give nothing more,
    since the caller asked; refused gives the refusal; couldn't check gives a reason. Each gives
    nothing else."""

    answer: Run
    exit_code: int | None = None
    timed_out: bool | None = None
    output: str | None = None
    output_cut: bool | None = None
    network: Network | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Run) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Run`, and its reason is text")
        given = (self.exit_code, self.timed_out, self.output, self.output_cut, self.network)
        if self.answer is Run.FINISHED:
            _check_finished(self)
        elif given != (None,) * len(given):
            raise ValueError("only finished gives an exit code, the output, and the network")
        check_rest(self.answer is Run.REFUSED, self.answer is Run.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare its `answer` with `is`")


@dataclass(frozen=True)
class CloseAnswer:
    """Closed and gone give nothing more, since the caller asked; refused gives the refusal;
    couldn't check gives a reason. Each gives nothing else."""

    answer: Close
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Close) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Close`, and its reason is text")
        check_rest(self.answer is Close.REFUSED, self.answer is Close.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask's answer is one of several; compare its `answer` with `is`")


def checked_command(command: object) -> tuple[str, ...]:
    """`command` as a tuple, when it's a list or tuple the contract allows; otherwise raises
    `ValueError`, in words that never repeat it."""
    if not isinstance(command, list | tuple) or not 1 <= len(command) <= MOST_ARGUMENTS:
        raise ValueError(f"a command is a list of 1 to {MOST_ARGUMENTS} arguments")
    for argument in command:
        if type(argument) is not str or "\x00" in argument or len(argument) > LONGEST_ARGUMENT:
            raise ValueError(
                f"each argument is text with no NUL, at most {LONGEST_ARGUMENT} characters"
            )
        if utf8_size(argument) is None:
            raise ValueError("each argument is text that UTF-8 can encode")
    if not command[0]:
        raise ValueError("a command's first argument isn't empty")
    return tuple(command)


def utf8_size(text: str) -> int | None:
    """The bytes `text` takes as UTF-8, or None when UTF-8 can't encode it."""
    try:
        return len(text.encode())
    except UnicodeEncodeError:
        # Not swallowed: text UTF-8 can't encode is the contract's mistake, which the caller gives.
        # The error's text holds the whole text, so it isn't kept.
        return None


def is_an_exit_code(exit_code: object) -> TypeGuard[int | None]:
    """Whether `exit_code` is the contract's: a whole number from 0 to 255, or None, timed out."""
    return exit_code is None or (type(exit_code) is int and 0 <= exit_code <= MOST_EXIT_CODE)


def is_an_output(output: object) -> bool:
    """Whether `output` is text of at most `MOST_OUTPUT_BYTES` bytes as UTF-8."""
    if not isinstance(output, str):
        return False
    size = utf8_size(output)
    return size is not None and size <= MOST_OUTPUT_BYTES


class Stepped(Protocol):
    """What names one step of a launch, a run's or a write's: the launch, and the step within it."""

    @property
    def launch(self) -> str: ...

    @property
    def step(self) -> int: ...


def the_same(given: Mapping[str, object], expected: Mapping[str, object]) -> bool:
    """Whether `given` holds each of `expected`'s keys with a value equal to it and of the same
    kind, so a step given as `true` or `1.0` isn't step 1."""
    return all(
        key in given and type(given[key]) is type(value) and given[key] == value
        for key, value in expected.items()
    )


def is_the_run(given: Mapping[str, object], asked: Stepped) -> bool:
    """Whether `given` names the step `asked` names, a run's or a write's: its launch and step each
    equal, and of the same kind."""
    return the_same(given, {LAUNCH_KEY: asked.launch, STEP_KEY: asked.step})


def is_the_command(given: object, asked: RunAsk) -> bool:
    """Whether `given` is the command `asked` names, as the list JSON gives."""
    return type(given) is list and given == list(asked.command)


def run_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == RUN_PATH

    return permit


def close_permit_for(host: str) -> Permit:
    def permit(method: str, asked_host: str, path: str) -> bool:
        return method == "POST" and asked_host == host and path == CLOSE_PATH

    return permit


def launch_body(launch: str) -> dict[str, str]:
    """A close's body, which names the launch it closes; closed and gone, for a run or a close, echo
    it."""
    return {LAUNCH_KEY: launch}


def run_answer_from(status: int, body: bytes, asked: RunAsk) -> RunAnswer:
    """The answer the landlord's reply gives to the run `asked`."""
    parsed = object_from(body)
    if status == FINISHED_STATUS:
        return _finished(parsed, asked)
    if status == RUNNING_STATUS:
        if parsed is None or set(parsed) != set(RUN_NAME_KEYS) or not is_the_run(parsed, asked):
            return couldnt_run("the landlord's running reply isn't exactly the run asked")
        return RunAnswer(Run.RUNNING)
    if status == ENDED_STATUS:
        if parsed != launch_body(asked.launch):
            return couldnt_run("the landlord's gone reply isn't exactly the launch asked")
        return RunAnswer(Run.GONE)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_run("the landlord's 403 reply isn't the contract's one refusal")
        return RunAnswer(Run.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_run(f"the landlord answered {status}, which its contract doesn't name")


def close_answer_from(status: int, body: bytes, launch: str) -> CloseAnswer:
    """The answer the landlord's reply gives to the close of `launch`."""
    if status in (CLOSED_STATUS, ENDED_STATUS):
        if object_from(body) != launch_body(launch):
            return couldnt_close("the landlord's reply isn't exactly the launch asked to close")
        return CloseAnswer(Close.CLOSED if status == CLOSED_STATUS else Close.GONE)
    if status == REFUSED_STATUS:
        if not is_the_refusal(body):
            return couldnt_close("the landlord's 403 reply isn't the contract's one refusal")
        return CloseAnswer(Close.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
    return couldnt_close(f"the landlord answered {status}, which its contract doesn't name")


def couldnt_run(reason: str) -> RunAnswer:
    return RunAnswer(Run.COULDNT_CHECK, reason=reason)


def couldnt_close(reason: str) -> CloseAnswer:
    return CloseAnswer(Close.COULDNT_CHECK, reason=reason)


def finished_from(
    exit_code: object, output: object, output_cut: object, network: object
) -> RunAnswer | None:
    """The finished answer these four values give, or None when any isn't the contract's."""
    given = named(Network, network)
    if not is_an_exit_code(exit_code):
        return None
    if not isinstance(output, str) or not is_an_output(output):
        return None
    if not isinstance(output_cut, bool) or given is None:
        return None
    return RunAnswer(
        Run.FINISHED,
        exit_code=exit_code,
        timed_out=exit_code is None,
        output=output,
        output_cut=output_cut,
        network=given,
    )


def _check_finished(answer: RunAnswer) -> None:
    timed_out = answer.exit_code is None
    if not is_an_exit_code(answer.exit_code) or answer.timed_out is not timed_out:
        raise ValueError("finished gives an exit code, or none when it timed out")
    if not is_an_output(answer.output) or type(answer.output_cut) is not bool:
        raise ValueError("finished gives the output, and whether it was cut")
    if not isinstance(answer.network, Network):
        raise ValueError("finished gives the launch's network while the command ran")


def _finished(parsed: dict[str, object] | None, asked: RunAsk) -> RunAnswer:
    if parsed is None or set(parsed) != FINISHED_KEYS:
        return couldnt_run("the landlord's finished reply doesn't have exactly the contract's keys")
    if not is_the_run(parsed, asked):
        return couldnt_run("the landlord's finished reply is about a run that wasn't asked")
    if not is_the_command(parsed[COMMAND_KEY], asked):
        return couldnt_run("the landlord ran another command under the step asked")
    answer = finished_from(
        parsed[EXIT_CODE_KEY], parsed[OUTPUT_KEY], parsed[OUTPUT_CUT_KEY], parsed[NETWORK_KEY]
    )
    if answer is None:
        return couldnt_run(
            "the landlord's exit code, output, cut, or network isn't of the contract's shape"
        )
    return answer
