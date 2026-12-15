"""The list of areas. This is its one home."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Area:
    """An area. One whose code never ships in an instance, such as the landlord's, is `apart`: no
    other area may import it."""

    name: str
    apart: bool = False

    @property
    def directory(self) -> str:
        return self.name.lower().removeprefix("the ").replace(" ", "_")


AREAS = (
    Area("Intake"),
    Area("Propose"),
    Area("Decide"),
    Area("Make"),
    Area("Verify"),
    Area("Release"),
    Area("Watch and report"),
    Area("Modules"),
    Area("Members and directives"),
    Area("Identity and secrets"),
    Area("The instance"),
    Area("Checks"),
    Area("The record"),
    Area("The orchestrator"),
    Area("Change Manager"),
    Area("The landlord", apart=True),
)
