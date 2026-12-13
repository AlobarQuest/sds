"""What Make's stage raises in place of an outcome. Each error names the work and its case in fixed
words, never a reply's text, the dependency, or the member's repository (rule 23).

The conveyor takes any raise from a stage as the stage's raise and adds nothing, so the work stays
at Make, where its time limit raises it (rule 21).
"""

from typing import Final

NO_VERSION: Final = "no approved proposal version is stored"
NO_DEPENDENCY: Final = "the approved proposal version names no dependency"


class CouldntCheckError(Exception):
    """The module couldn't check Make's call in any of its tries."""

    def __init__(self, work: str, case: str, of: str) -> None:
        super().__init__(f"{work}: Make couldn't check {of}'s reply, because {case}")


class NotByTheModuleError(Exception):
    """A person, or anyone but the module itself, replied to Make's call (rule 16)."""

    def __init__(self, work: str, of: str) -> None:
        super().__init__(
            f"{work}: {of}'s reply isn't by its module itself, and SDS doesn't take a person's "
            "word for what it says"
        )


class NotAnUpdateError(Exception):
    """The work isn't a dependency update, so it's Make for a change, which isn't built."""

    def __init__(self, work: str, case: str) -> None:
        super().__init__(f"{work}: Make for a change isn't built, and {case}")


class NoMakePartError(Exception):
    """The stage was given no footprint Make part to name the member's repository in the launch's
    start: the conveyor reads it, and the stage never does."""

    def __init__(self, work: str) -> None:
        super().__init__(f"{work}: Make was given no footprint Make part")


class RestNotBuiltError(Exception):
    """The install finished with exit code 0, and what Make for an update does after it isn't
    built."""

    def __init__(self, work: str) -> None:
        super().__init__(
            f"{work}: the install finished, and the rest of Make for an update isn't built"
        )
