"""The landlord's log: one JSON object for each line, on stdout (Code Brain 3). A caller gives only
fields that hold no secret (rule 23): names, statuses, and reasons, never a body or a header."""

import json
from datetime import UTC, datetime


def log(event: str, **fields: object) -> None:
    line = {"time": datetime.now(UTC).isoformat(), "event": event, **fields}
    print(json.dumps(line, default=str), flush=True)
