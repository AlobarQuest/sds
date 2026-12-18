"""What Make's stage raises in place of an outcome. Each error names the work and its case in fixed
words, never a reply's text, the dependency, the change, or the member's repository (rule 23). Each
says why (`sds.orchestrator.says_why`); a case given from a reply is in its text only.

The conveyor takes any raise from a stage as the stage's raise and adds nothing, so the work stays
at Make, where its time limit raises it (rule 21).
"""

from sds.orchestrator.says_why import WorkSaysWhyError


class CouldntCheckError(WorkSaysWhyError):
    """The module couldn't check Make's call in any of its tries."""

    def __init__(self, work: str, case: str, of: str) -> None:
        super().__init__(work, f"Make couldn't check {of}'s reply", f", because {case}")


class NotByTheModuleError(WorkSaysWhyError):
    """A person, or anyone but the module itself, replied to Make's call (rule 16)."""

    def __init__(self, work: str, of: str) -> None:
        super().__init__(
            work,
            f"{of}'s reply isn't by its module itself, and SDS doesn't take a person's word for "
            "what it says",
        )


class NoVersionError(WorkSaysWhyError):
    """No approved proposal version is stored, so Make has nothing to make."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "no approved proposal version is stored")


class NoMakePartError(WorkSaysWhyError):
    """The stage was given no footprint Make part to name the member's repository in the launch's
    start: the conveyor reads it, and the stage never does."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "Make was given no footprint Make part")
