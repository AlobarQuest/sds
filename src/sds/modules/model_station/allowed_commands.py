"""The commands a work allows a model to run in a launch, and the check of one command a model
asked for against them (rule 34).

An allowed command is declared, never inferred: an exact argument list, or an exact leading
argument list followed by one or more paths inside the member's copy. A path is text that isn't
empty, doesn't start with `-` (so it can't be a flag, such as one naming a config file), isn't
absolute, has no `..` part, and holds no `\\`. A path is judged by its text alone: whether it names
a link that leads out of the member's copy isn't checked here. Matching is exact: no prefix inside
an argument, no case folding, no shell, no globbing.

The command asked for is a model's reply, from outside SDS (rule 30), so the landlord contract's
`checked_command` checks its shape before it's compared; any other shape is couldn't check. A
model can put anything in a command, so no reason and no `repr` here repeats any argument of it
(rule 23).
"""

from dataclasses import dataclass, field
from typing import Final

from sds.checks.result import Answer, Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.identity_and_secrets.landlord_launch_run import checked_command

CHECK_NAME: Final = "the command is one the work allows"
NOT_A_COMMAND: Final = "the command asked for isn't a list of arguments the landlord can run"
NOT_ALLOWED: Final = "the work doesn't allow the command asked for"
_EXAMINED: Final = "command asked for"


class NotAnAllowedCommandError(ValueError):
    """A declaration of allowed commands that SDS's own code got wrong."""


@dataclass(frozen=True)
class AllowedCommand:
    """One allowed command: `lead` exactly, then, when `paths`, one or more paths. A lead given as
    a list is kept as a tuple."""

    lead: tuple[str, ...]
    paths: bool

    def __post_init__(self) -> None:
        try:
            lead = checked_command(self.lead)
        except ValueError as error:
            # Not swallowed: a lead the landlord couldn't run is a wrong declaration, raised here.
            raise NotAnAllowedCommandError("a lead is a command the landlord can run") from error
        if type(self.paths) is not bool:
            raise NotAnAllowedCommandError("whether paths may follow is True or False")
        object.__setattr__(self, "lead", lead)

    def allows(self, command: tuple[str, ...]) -> bool:
        if not self.paths:
            return command == self.lead
        lead, rest = command[: len(self.lead)], command[len(self.lead) :]
        return lead == self.lead and len(rest) > 0 and all(_is_a_path(path) for path in rest)


@dataclass(frozen=True)
class AllowedCommands:
    """Every command a work allows, each once."""

    entries: tuple[AllowedCommand, ...]

    def __post_init__(self) -> None:
        if type(self.entries) is not tuple or not all(
            type(entry) is AllowedCommand for entry in self.entries
        ):
            raise NotAnAllowedCommandError("the entries are a tuple of allowed commands")
        if len(set(self.entries)) != len(self.entries):
            raise NotAnAllowedCommandError("each allowed command is declared once")


@dataclass(frozen=True)
class Checked:
    """The check's result, and the command as a tuple when the result passed, and only then. The
    command is left out of the `repr`, since a model wrote it."""

    result: Result
    command: tuple[str, ...] | None = field(default=None, repr=False)


def check(allowed: AllowedCommands, asked: object) -> Checked:
    """Whether `asked` is a command `allowed` holds: passed, failed, or couldn't check."""
    try:
        command = checked_command(asked)
    except ValueError:
        # Not swallowed: a command of another shape is couldn't check, in fixed words, since the
        # error's own words describe what the model sent.
        return Checked(run_check(CHECK_NAME, _not_a_command))
    result = run_check(CHECK_NAME, lambda: _compared(allowed, command))
    return Checked(result, command if result.answer is Answer.PASSED else None)


def _not_a_command() -> Found:
    raise CouldntCheckError(NOT_A_COMMAND)


def _compared(allowed: AllowedCommands, command: tuple[str, ...]) -> Found:
    allows = any(entry.allows(command) for entry in allowed.entries)
    return Found(1, _EXAMINED, () if allows else (NOT_ALLOWED,))


def _is_a_path(argument: str) -> bool:
    """Whether `argument` is a relative path inside the member's copy, as the module states."""
    return (
        argument != ""
        and not argument.startswith(("-", "/"))
        and "\\" not in argument
        and ".." not in argument.split("/")
    )
