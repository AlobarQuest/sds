"""The Warden's stop. Anything but a clear answer stops."""

from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from sds.orchestrator.stages import Stage


class Switch(Enum):
    CLEAR = "clear"
    STOPPED = "stopped"
    UNREADABLE = "can't be read"


class WardensStop(Protocol):
    def ask(self, stage: Stage) -> Switch:
        """Whether the Warden has stopped all acting, or anything acting at this stage."""
        ...


@dataclass(frozen=True)
class StopReading:
    switch: Switch
    reason: str = ""


def read_stop(stop: WardensStop, stage: Stage) -> StopReading:
    try:
        answer = stop.ask(stage)
    except Exception as error:
        # Not swallowed: it stops the work, and the step's reason names the error. The message is
        # left out, because the reason is shown and a message can hold a secret.
        return StopReading(
            Switch.UNREADABLE, f"the Warden's stop can't be read: {type(error).__name__}"
        )
    if answer is Switch.CLEAR:
        return StopReading(Switch.CLEAR)
    if answer is Switch.STOPPED:
        return StopReading(Switch.STOPPED, f"the Warden stopped acting at {stage.value}")
    return StopReading(Switch.UNREADABLE, "the Warden's stop can't be read")
