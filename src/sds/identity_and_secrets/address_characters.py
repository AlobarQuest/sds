"""What an https address may hold. The `HttpsAddress` setting kind and the login token checker each
judge an address by this, and by nothing else for its characters.

It imports nothing from SDS, so both can import it without a cycle.
"""

import re
from typing import Final

# Printable ASCII, no space: no control character, and nothing a reader shows as something else.
_PRINTABLE: Final = re.compile(r"[!-~]+")
# A control character, percent-encoded.
_ENCODED_CONTROL: Final = re.compile(r"%(?:[01][0-9A-Fa-f]|7[Ff])")
# What starts a query or a fragment: neither is in an address SDS is given.
QUERY_OR_FRAGMENT: Final = frozenset("?#")


def holds_only_address_characters(address: str) -> bool:
    """Whether `address` is printable ASCII, with no space, and no control character, escaped or
    not."""
    return _PRINTABLE.fullmatch(address) is not None and _ENCODED_CONTROL.search(address) is None
