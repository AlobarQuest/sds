"""The landlord's log: one JSON object for each line, on stdout (Code Brain 3). A caller gives only
fields that hold no secret (rule 23): names, statuses, and reasons, never a body or a header. Each
line names the landlord as `part`, so its lines are told from another container's."""

import json
from datetime import UTC, datetime
from typing import Final

PART: Final = "landlord"


def log(event: str, **fields: object) -> None:
    line = {"time": datetime.now(UTC).isoformat(), "event": event, **fields, "part": PART}
    print(json.dumps(line, default=str), flush=True)
