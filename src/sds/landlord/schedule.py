"""What the landlord does on a schedule, each on a thread of its own: the time limit's reaper
(`reaper`), the firewall's probe (`launch_network`), the proxy's place on each client's networks
(`proxy_networks`), and off its landlord network (`proxy_off`), the hold of the networks a
takeover's move names (`hold_moves`), the read of Coolify's version (`coolify_version`), the asks of
whether Docker and Coolify reply (`health_checks`), the copy of its own state (`state_copy`), the
check of the running release (`running_release`), and the heartbeat (`heartbeat`). A pass that fails
is logged, and the next tries again (rule 21).
"""

import threading
from collections.abc import Callable

from sds.landlord.clients import ListError
from sds.landlord.dumps import DumpFailed
from sds.landlord.journal import JournalError
from sds.landlord.logs import log
from sds.landlord.state_files import StateFailed
from sds.landlord.vendors import VendorFailed


def every(
    seconds: float,
    stop: threading.Event,
    failed: str,
    *passes: Callable[[], object],
    finished: Callable[[], object] = lambda: None,
) -> None:
    """Runs each of `passes` now, and again every `seconds`, until `stop` is set; `failed` is the
    log line of one that raises, and `finished` is called after a round in which none did."""
    while True:
        raised = False
        for each in passes:
            try:
                each()
            except Exception as error:
                # Not swallowed: logged, and the next pass tries again, so no error ends the
                # schedule.
                raised = True
                log(failed, **why(error))
        if not raised:
            finished()
        if stop.wait(seconds):
            return


def why(error: Exception) -> dict[str, str]:
    """What a log line says of `error`: the reason of one of the landlord's own, which holds no
    secret, and the type alone of any other, since its text can quote Docker's reply."""
    if isinstance(error, VendorFailed | JournalError | ListError | DumpFailed | StateFailed):
        return {"reason": str(error)}
    return {"error": type(error).__name__}
