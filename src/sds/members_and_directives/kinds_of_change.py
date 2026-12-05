"""SDS's real kinds of change, declared once (D-122). Both are in the Update service.

Each kind has its own check at Verify, which code declares there. Every other part imports these
kinds from here and never writes their names again.
"""

from typing import Final

from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange

WITHIN_ITS_MAJOR_VERSION: Final = KindOfChange("a dependency update within its major version")
TO_A_NEW_MAJOR_VERSION: Final = KindOfChange("a dependency update to a new major version")

KINDS_OF_CHANGE: Final = Declared(
    "kind of change", [WITHIN_ITS_MAJOR_VERSION, TO_A_NEW_MAJOR_VERSION]
)
