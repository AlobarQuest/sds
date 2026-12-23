"""Where the landlord places what the instance reads from a file (D-168): fixed paths in the
instance's container, one home for each."""

from pathlib import Path
from typing import Final

PLACED: Final = Path("/run/sds")
# The instance's Bitwarden access token, a read-only file only the process's user can read.
BITWARDEN_TOKEN_FILE: Final = PLACED / "bitwarden-token"
# The instance's landlord credential, placed the same way; only the landlord caller reads it.
LANDLORD_CREDENTIAL_FILE: Final = PLACED / "landlord-credential"
# The heartbeat's ping address, a secret, placed the same way by a person; only the heartbeat reads
# it. The instance starts without it.
HEARTBEAT_ADDRESS_FILE: Final = PLACED / "heartbeat-address"
# The Warden's stop (rule 35): `sds.instance.wardens_stop` says what it holds.
WARDENS_STOP_FILE: Final = PLACED / "wardens-stop"
