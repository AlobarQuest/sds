"""The size limit: the most items a draft's list of what the change may touch can name (D-116).

It has no default: an instance doesn't start without it (rule 20). Its ceiling is the most entries a
proposal version's content can hold, so a value above it couldn't narrow anything (rule 32).
"""

import json
from typing import Final

from sds.instance.kinds import WholeNumber
from sds.propose.proposal_version import CONTENT_BYTES
from sds.propose.what_it_may_touch import ItemKind

# The shortest entry in a proposal version's encoding: the shortest kind, naming a one-character
# item, with the comma after it.
_SHORTEST_ENTRY: Final = 1 + min(
    len(json.dumps([kind.value, "a"], separators=(",", ":")).encode()) for kind in ItemKind
)
MOST_ITEMS: Final = CONTENT_BYTES // _SHORTEST_ENTRY

SIZE_LIMIT: Final = WholeNumber(
    name="proposal_size_limit",
    meaning=(
        "The most items a proposal's list of what the change may touch can name, a folder"
        " counting as one. A draft over it comes to the Warden as too big."
    ),
    lowest=1,
    highest=MOST_ITEMS,
    zero_allowed=False,
)
