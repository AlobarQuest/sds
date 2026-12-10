"""The JSON text a call's ask or reply is written in: compact, the same for the same body, and its
keys in the order given. A constant JSON doesn't have (`NaN`, `Infinity`) is refused with
`ValueError`.

It imports nothing from SDS, so any part can import it and stay light.
"""

import json
from collections.abc import Mapping


def compact_text(body: Mapping[str, object]) -> str:
    """The text of `body`, the same for the same body."""
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
