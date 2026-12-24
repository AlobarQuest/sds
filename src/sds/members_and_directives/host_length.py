"""How long a host's name can be. The outbound guard's shape for a host says nothing of its length,
so the footprint file's hosts and the readiness report's address are judged by this too."""

from typing import Final

# The most characters DNS takes in a name (RFC 1035, section 2.3.4), and in each part between dots.
LONGEST_HOST: Final = 253
LONGEST_LABEL: Final = 63
TOO_LONG: Final = (
    f"too long to be a host's: it can have {LONGEST_HOST} characters, and {LONGEST_LABEL} in each"
    " part between dots"
)


def is_too_long(host: str) -> bool:
    return len(host) > LONGEST_HOST or any(len(part) > LONGEST_LABEL for part in host.split("."))
