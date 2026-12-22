"""Whether SDS takes a client's request for a change: the one home of that fact.

How a model may read a client's code isn't settled, so SDS refuses every such request, with a plain
reason in the work's record, and calls no model for it (the Warden, 2026-12-22). The conveyor acts
on this fact (`sds.orchestrator.conveyor`).

Only a release of SDS that changes `CHANGE_REQUESTS` lifts the refusal: no setting, environment
variable, or path reads or changes it (rule 32). A test gives the conveyor another value as an
argument.
"""

from enum import Enum
from typing import Final


class ChangeRequests(Enum):
    REFUSED = "refused"
    TAKEN = "taken"


CHANGE_REQUESTS: Final = ChangeRequests.REFUSED

# The reason, in words for the client: the record's lines say it, and Change Manager shows them.
WHY_REFUSED: Final = "SDS doesn't take change requests yet"
# The refusing line at Intake, and at a later stage for a request that was past Intake already.
REFUSED_AT_INTAKE: Final = f"SDS refused this request, because {WHY_REFUSED}; nothing was changed"
REFUSED_PAST_INTAKE: Final = f"SDS refused this request, because {WHY_REFUSED}; it goes no further"
