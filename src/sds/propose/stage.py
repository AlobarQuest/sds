"""Propose's stage: it asks a model for a draft of the work's request, and is done once the record
holds a proposal version in this round.

It reads the request, as Intake stored it, and only that a proposal version is there and its
number. It never reads a model's words (rule 22): the conveyor reads the draft from the stored
reply, with `draft.read_draft`. The request's text reaches the model only through the draft call,
which the record's secret screen checks (rule 23).

For work a reported fact started, the conveyor writes the proposal version before the stage runs,
as the module that reported the fact, with no model (`from_a_fact`). So the stage meets such work
only once its version is stored, and is done. Run on such work with none stored, which only a
direct call can do, it raises `NotWrittenByTheConveyorError`, and asks no model. Work with neither
a request nor a reported fact as its first entry has no settled input, and the stage raises
`OtherWorkNotSettledError` in place of an outcome.

While SDS doesn't take change requests (`sds.intake.change_requests`), the conveyor refuses a
request before this stage runs, so no draft is asked for.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import ClassVar, Final

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModelCall
from sds.orchestrator.entries import CaseForTheWarden, Entry, Outcome, Requested
from sds.orchestrator.place import proposed_here
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.propose.draft import DRAFT_PARTS, FLAG
from sds.propose.from_a_fact import happened_of

DRAFT_CALL: Final = "draft a proposal"
ASK: Final = (
    "Write a draft of a proposal for the request that follows, as one JSON object that holds"
    f" these parts: {', '.join(sorted(DRAFT_PARTS))}. If the request is"
    f" {', '.join(case.value for case in CaseForTheWarden)}, give back only {FLAG}, with that"
    " case as its value."
)
# The module's mechanical check that counts a draft's list of what the change may touch (D-116).
SIZE_CHECK: Final = Actor(ActorKind.MODULE, "the size check")


class OtherWorkNotSettledError(WorkSaysWhyError):
    """The work has neither a request nor a reported fact: what Propose takes in for it isn't
    settled."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "what Propose takes in for other work isn't settled")


class NotWrittenByTheConveyorError(WorkSaysWhyError):
    """Work a reported fact started, with no proposal version: the conveyor writes it first."""

    def __init__(self, work: str) -> None:
        super().__init__(
            work,
            "the conveyor writes the proposal version of work a fact started, before Propose's "
            "stage runs; never a model",
        )


def request_of(work: str, entries: Sequence[Entry]) -> Requested:
    """The work's request, where the client and the member come from. Never a model's reply."""
    request = next((entry for entry in entries if type(entry) is Requested), None)
    if request is None:
        raise OtherWorkNotSettledError(work)
    return request


@dataclass(frozen=True)
class ProposeStage:
    stage: ClassVar[Stage] = Stage.PROPOSE

    def run(self, given: Given) -> Returned:
        proposed = proposed_here(given.entries, given.stage, given.round)
        if proposed is not None:
            return Returned(Outcome.DONE, f"proposal version {proposed.number} is in the record")
        if happened_of(given.entries) is not None:
            raise NotWrittenByTheConveyorError(given.work)
        request = request_of(given.work, given.entries)
        call = ModelCall(name=DRAFT_CALL, ask=f"{ASK}\n\n{request.text}")
        return Returned(Outcome.CALL, "a model is asked for a draft", call=call)
