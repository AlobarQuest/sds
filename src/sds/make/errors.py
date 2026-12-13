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


class NothingChangedNotBuiltError(Exception):
    """The round's write found nothing to write: the install changed nothing. Ending the work
    quietly when the starting commit's lock file already holds the approved version isn't built."""

    def __init__(self, work: str) -> None:
        super().__init__(
            f"{work}: the install changed nothing, and what Make does then isn't built"
        )


class LaunchLeftNotBuiltError(Exception):
    """The round's commit is written, and the landlord refused the launch's removal, or couldn't
    check it in any of its tries. Letting the work go on with an alert isn't built."""

    def __init__(self, work: str) -> None:
        super().__init__(
            f"{work}: the round's commit is written and the launch wasn't removed, and what Make "
            "does then isn't built"
        )
