"""A secret written into a file as a literal: a key whose name says it holds a secret, assigned a
value that looks random. It finds what the token shapes in `secret_shapes` can't, such as a
provider's key or a password with no prefix of its own.

A value counts only when it's at least `SHORTEST` characters, holds a letter and a digit, has at
least `LEAST_ENTROPY` bits of entropy for each character, holds no placeholder's word, isn't a
UUID, isn't a dotted reference such as `process.env.API_KEY2` (names joined by `.`, the first no
longer than a name), and isn't mostly words: half or more of it in runs of three or more letters
between `-`, `_` or `.`, as a phrase is. A UUID is a secret's id, which is how the estate names a
secret in code, not the secret. A value that refers to something else, such as `${VAR}`,
`{{ var }}`, `<var>`, a lookup, or a call, holds a character no value can, so it's never one. A
finding fails Verify's round (D-110), so the shape lets a short or plain password pass to keep its
findings few.
"""

import math
import re
from collections import Counter
from typing import Final

from sds.checks import secret_shapes

KIND: Final = "a secret-named key assigned a literal"
SHORTEST: Final = 12
LEAST_ENTROPY: Final = 3.0
PLACEHOLDER_WORDS: Final = (
    "changeme",
    "change_me",
    "change-me",
    "example",
    "placeholder",
    "dummy",
    "sample",
    "fake",
    "test",
    "xxxx",
    "your",
    "redacted",
)

# The key's name ends in a secret's word; then an optional closing quote, the assignment, and an
# optional opening quote. The value runs to a quote, a space, a comma, a semicolon, or the line's
# end, so a value cut short by a character it can't hold, such as "(" or "[", isn't one.
_ASSIGNED = re.compile(
    r"(?:password|passwd|secret|token|(?:api|access|auth|private|secret)[_-]?key)[\"']?"
    r"[ \t]*(?::=|=>|=|:)[ \t]*[\"'`]?"
    rf"(?P<value>[A-Za-z0-9!#%&*+./=?@^_~-]{{{SHORTEST},}})(?=[\"'`\s,;]|$)",
    re.IGNORECASE | re.MULTILINE,
)
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
_WORD = re.compile(r"(?<![^-_.])[A-Za-z]{3,}(?![^-_.])")
_REFERENCE = re.compile(r"[A-Za-z_]\w{0,19}(?:\.[A-Za-z_]\w*)+")


def holds_an_assigned_secret(text: str) -> bool:
    return any(_looks_random(found["value"]) for found in _ASSIGNED.finditer(text))


def redacted(text: str) -> str:
    """The text with each secret's shape in it replaced by its kind: `secret_shapes`' token shapes,
    and an assigned literal's value, so that a message can name a path without holding either."""

    def kind(found: re.Match[str]) -> str:
        if not _looks_random(found["value"]):
            return found[0]
        return found[0][: found.start("value") - found.start()] + f"<{KIND}>"

    return _ASSIGNED.sub(kind, secret_shapes.redacted(text))


def _looks_random(value: str) -> bool:
    lowered = value.lower()
    if any(word in lowered for word in PLACEHOLDER_WORDS) or _UUID.fullmatch(value):
        return False
    if _REFERENCE.fullmatch(value):
        return False
    if 2 * sum(len(word) for word in _WORD.findall(value)) >= len(value):
        return False
    if not (any(c.isalpha() for c in value) and any(c.isdigit() for c in value)):
        return False
    counts = Counter(value).values()
    entropy = -sum(n / len(value) * math.log2(n / len(value)) for n in counts)
    return entropy >= LEAST_ENTROPY
