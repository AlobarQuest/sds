"""The first entry of a work a reported fact starts, as a module adds it."""

from sds.orchestrator.entries import Happened
from sds.orchestrator.stages import Stage
from sds.record.samples import MODULE, NOON

FIRST = Happened(
    work="work-1",
    stage=Stage.INTAKE,
    round=1,
    by=MODULE,
    at=NOON,
    client="client-1",
    member="member-1",
    fact="dependency update 8",
    kind="test routine update",
)
