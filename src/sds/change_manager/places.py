"""Where Change Manager's placed files are, with nothing else, so a module that names one, such as
the rotation of its credential, imports no part of Change Manager's server."""

from typing import Final

from sds.instance.places import PLACED

# Change Manager's credential, good only at its instance: a read-only file only its user can read.
CREDENTIAL_FILE: Final = PLACED / "change-manager-credential"
