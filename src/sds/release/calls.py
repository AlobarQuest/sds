"""What Release's calls share: the errors a reply to one of them raises.

Every call Release makes in a round takes the same suffix after the Warden's retries at Release in
that round (`this_round.after_retries`), so a retry asks each call afresh, with `this_round.TRIES`
tries of its own, and never reads a reply to a call made before it. Each error names the work and
whose reply it is, never the reply's text (rule 23).
"""

from typing import Final

WRITE: Final = "the write"


class NotByTheModuleError(Exception):
    """A person, or anyone but the module itself, replied to Release's call (rule 16)."""

    def __init__(self, work: str, of: str = WRITE) -> None:
        super().__init__(
            f"{work}: {of}'s reply isn't by its module itself, and SDS doesn't take a person's "
            "word for what it says"
        )


class CouldntCheckError(Exception):
    """A reply to Release's call can't be read, or is about something it didn't ask, or the module
    couldn't check the call in any of its tries."""

    def __init__(self, work: str, case: str, of: str = WRITE) -> None:
        super().__init__(f"{work}: Release couldn't check {of}'s reply, because {case}")


class ActedOnError(Exception):
    """A reply to Release's call acted on something other than what its answer acts on (rule 25)."""

    def __init__(self, work: str, of: str = WRITE) -> None:
        super().__init__(
            f"{work}: {of}'s reply acted on something other than what its answer acts on"
        )
