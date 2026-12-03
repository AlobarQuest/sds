"""What an https address may hold, and how it starts. The `HttpsAddress` setting kind and the login
token checker each judge an address by this, and by nothing else for its characters or its scheme.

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
# How an https address starts, as written: a reader lowercases a scheme, so a test after reading
# would let `HTTPS://` through.
HTTPS_SCHEME: Final = "https://"


def holds_only_address_characters(address: str) -> bool:
    """Whether `address` is printable ASCII, with no space, and no control character, escaped or
    not."""
    return _PRINTABLE.fullmatch(address) is not None and _ENCODED_CONTROL.search(address) is None


def starts_with_https_scheme(address: str) -> bool:
    """Whether `address` starts with `https://`, written in lowercase."""
    return address.startswith(HTTPS_SCHEME)
