"""The shape of a UUID that the modules check, held once: lowercase hex in groups of 8, 4, 4, 4,
and 12. Bitwarden's IDs and alert-hub's alert IDs both have it."""

import re
from typing import Final

UUID_HEX: Final = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
