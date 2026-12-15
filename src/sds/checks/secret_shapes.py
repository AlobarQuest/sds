"""What a secret looks like: the one list of secret shapes, as `(kind, pattern)` pairs.

The kinds up to the BWS access token are copied from security-standards'
`src/security_scan/token_shapes.py` (`SECRET_SHAPES`), at commit
568376e77cb411428c1e99b4f24f774346c63013, and each one's name and pattern are the same as there.
The kinds SDS declares for its own credentials follow them: the landlord credential, whose shape
`LANDLORD_CREDENTIAL` is the landlord contract's (`sds.identity_and_secrets.landlord_replies`).
"""

import re
from typing import Final

# The BWS access token: "0.", the access token's UUID, ".", and its client secret and key. The
# Bitwarden account checks a placed token against it before it logs in.
BWS_ACCESS_TOKEN: Final = re.compile(r"0\.[0-9a-f-]{36}\.[A-Za-z0-9+/=:_-]{20,}")

# The landlord credential: `sdsl_` and 43 characters of base64url, 32 random bytes without padding.
# As for the API key below, not preceded by a lowercase letter, digit or "-"; and not followed by
# a character of base64url, so a longer run isn't read as one.
LANDLORD_CREDENTIAL: Final = re.compile(r"(?<![a-z0-9-])sdsl_[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])")

SECRET_SHAPES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("GitHub token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("GitHub token", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("Slack token", re.compile(r"xox[abposr]-[A-Za-z0-9-]{10,}")),
    # Not preceded by a lowercase letter, digit or "-", so a slug like "risk-based-..." isn't
    # read as "sk-...", while a key joined to an uppercase name or a "_" ("MYKEYsk-...") is.
    ("OpenAI or Anthropic API key", re.compile(r"(?<![a-z0-9-])sk-(ant-)?[A-Za-z0-9_-]{20,}")),
    ("BWS access token", BWS_ACCESS_TOKEN),
    ("SDS landlord credential", LANDLORD_CREDENTIAL),
)


def kinds_in(text: str) -> list[str]:
    """The kind of each shape the text holds, once each, in the list's order. Never the text."""
    return list(dict.fromkeys(kind for kind, pattern in SECRET_SHAPES if pattern.search(text)))


def redacted(text: str) -> str:
    """The text with each secret's shape in it replaced by its kind, so that a message can name a
    path or repeat an error without holding the secret."""
    for kind, pattern in SECRET_SHAPES:
        text = pattern.sub(f"<{kind}>", text)
    return text
