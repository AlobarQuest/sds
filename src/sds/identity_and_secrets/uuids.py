"""The shape of a UUID, held once: lowercase hex in groups of 8, 4, 4, 4, and 12. The
`BitwardenId` setting kind, the Bitwarden store, and alert-hub's alert IDs each judge an ID by it.

It imports nothing from SDS, so each of them can import it without a cycle.
"""

import re
from typing import Final

UUID_HEX: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
