"""A secret's value: held in memory, never shown, and named only by its fingerprint (rule 23).

Its text leaves only through `reveal()`, at the one call that hands it to what uses it. `scrub`
takes the values to replace, so it replaces only those; nothing is remembered between calls.
"""

import hashlib
import hmac
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final, NoReturn

SHA256: Final = re.compile(r"[0-9a-f]{64}")
SCRUBBED: Final = "[scrubbed]"


@dataclass(frozen=True)
class Fingerprint:
    """A value's SHA-256, in hex: enough to tell two values apart, never to get one back."""

    sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.sha256, str) or SHA256.fullmatch(self.sha256) is None:
            raise ValueError("a fingerprint is a SHA-256 in lowercase hex")

    def __str__(self) -> str:
        return f"sha256:{self.sha256}"


def _as_bytes(text: str) -> bytes:
    # surrogatepass: text that isn't valid Unicode is still compared and fingerprinted, and
    # raises nothing that would repeat it.
    return text.encode(errors="surrogatepass")


def fingerprint_of(text: str) -> Fingerprint:
    return Fingerprint(hashlib.sha256(_as_bytes(text)).hexdigest())


class SecretValue:
    __slots__ = ("_text",)

    def __init__(self, text: str) -> None:
        if not isinstance(text, str) or not text or text != text.strip():
            raise ValueError("a secret's value is text, not empty, with no space around it")
        self._text = text

    def reveal(self) -> str:
        return self._text

    @property
    def fingerprint(self) -> Fingerprint:
        return fingerprint_of(self._text)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SecretValue):
            return NotImplemented
        return hmac.compare_digest(_as_bytes(self._text), _as_bytes(other._text))

    def __hash__(self) -> int:
        return hash(self.fingerprint)

    def __repr__(self) -> str:
        return f"SecretValue({self.fingerprint})"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return format(repr(self), spec)

    def __reduce_ex__(self, _protocol: object) -> NoReturn:
        raise TypeError("a secret's value is never pickled or copied")


def scrub(text: str, held: Iterable[SecretValue]) -> str:
    """`text` with each held value in it replaced. Text that holds none comes back unchanged."""
    values = list(held)
    if not all(isinstance(value, SecretValue) for value in values):
        raise TypeError("scrub takes secrets' values")
    if not values:
        return text
    # One pass, longest first, so a value is never looked for inside a mark already put in.
    texts = sorted({value.reveal() for value in values}, key=len, reverse=True)
    return re.sub("|".join(map(re.escape, texts)), SCRUBBED, text)
