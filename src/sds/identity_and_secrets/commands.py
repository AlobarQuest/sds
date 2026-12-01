"""A command's arguments and environment, built so that no secret's value is on its command line.

A secret's value goes in the environment, and is revealed only when the environment is asked for,
at the moment the command starts (rule 23).
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets.values import SecretValue

VARIABLE: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class Command:
    """What to start. Its `repr` shows each secret's value by fingerprint only."""

    arguments: tuple[str, ...]
    variables: tuple[tuple[str, str | SecretValue], ...]

    def environment(self) -> dict[str, str]:
        return {
            name: value.reveal() if isinstance(value, SecretValue) else value
            for name, value in self.variables
        }


def command(arguments: Sequence[object], environment: Mapping[str, str | SecretValue]) -> Command:
    """Refuses a secret's value in the arguments, or the text of one the environment holds."""
    if isinstance(arguments, str | bytes):
        raise ValueError("a command's arguments are a list of text, not one text")
    for name, value in environment.items():
        if not isinstance(name, str) or VARIABLE.fullmatch(name) is None:
            raise ValueError("an environment variable's name is letters, digits, and underscores")
        if not isinstance(value, str | SecretValue):
            raise ValueError(f"{name} is given text or a secret's value")
    held = [value.reveal() for value in environment.values() if isinstance(value, SecretValue)]
    checked: list[str] = []
    for position, argument in enumerate(arguments):
        if isinstance(argument, SecretValue):
            raise ValueError(f"argument {position} is a secret's value; pass it in the environment")
        if not isinstance(argument, str):
            raise ValueError(f"argument {position} isn't text")
        if any(text in argument for text in held):
            raise ValueError(
                f"argument {position} holds a secret's value; pass it in the environment"
            )
        checked.append(argument)
    if not checked:
        raise ValueError("a command has at least the program to start")
    return Command(tuple(checked), tuple(environment.items()))
