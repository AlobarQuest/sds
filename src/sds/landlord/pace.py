"""How a takeover's move waits for what another process does, Docker, the hosting, or the landlord:
it looks again every few seconds, until it's so or its time is up (rule 21)."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from sds.landlord.take_over_run import CouldntCheck
from sds.landlord.vendors import VendorFailed

LOOK_EVERY_S: Final = 2.0


@dataclass(frozen=True)
class Pace:
    now: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep

    def until(self, look: Callable[[], str | None], seconds: float) -> None:
        """Returns once `look` gives None. Until then it says what isn't so yet, and that's the
        reason once `seconds` have passed. A vendor that fails is asked again until then."""
        ends = self.now() + seconds
        while (why := _looked(look)) is not None:
            if self.now() >= ends:
                raise CouldntCheck(f"after {seconds:.0f} seconds, {why}")
            self.sleep(LOOK_EVERY_S)


def _looked(look: Callable[[], str | None]) -> str | None:
    try:
        return look()
    except VendorFailed as error:
        # Not swallowed: it's the reason if it's still so when the time is up.
        return str(error)
