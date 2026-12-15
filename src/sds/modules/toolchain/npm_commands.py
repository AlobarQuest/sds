"""The commands a model may run for a member whose toolchain is npm, declared here once, and the
allowed commands a member's picks give (D-166, rule 34).

Each command is exact: no path or other argument may follow it. A member's footprint picks which of
these the member uses, by name; a member can't add a command of its own, and nothing a model
returns adds one (rule 22). A new command is a change to this module, in a release of SDS. Pure:
no call, no launch, no network. Called by: the footprint's Make part, which checks its picks here;
and not yet, Make for Change's model loop.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from sds.modules.model_station.allowed_commands import AllowedCommand, AllowedCommands

DECLARED: Final[Mapping[str, AllowedCommand]] = MappingProxyType(
    {
        "test": AllowedCommand(("npm", "test"), paths=False),
        "build": AllowedCommand(("npm", "run", "build"), paths=False),
        "lint": AllowedCommand(("npm", "run", "lint"), paths=False),
    }
)


class NotDeclaredCommandsError(ValueError):
    """A member's picks that aren't a tuple of distinct names this module declares. Its words never
    repeat a pick, which came from outside this code."""


def allowed_commands(picks: object) -> AllowedCommands:
    """The commands `picks` names, in their order. No pick gives no command."""
    if type(picks) is not tuple or not all(type(pick) is str for pick in picks):
        raise NotDeclaredCommandsError("a member's commands are a tuple of names")
    if not all(pick in DECLARED for pick in picks):
        raise NotDeclaredCommandsError("a member's command isn't one the npm module declares")
    if len(set(picks)) != len(picks):
        raise NotDeclaredCommandsError("a member picks each command once")
    return AllowedCommands(tuple(DECLARED[pick] for pick in picks))
