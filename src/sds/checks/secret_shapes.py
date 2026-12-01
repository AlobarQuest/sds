"""What a secret looks like: the one list of secret shapes, as `(kind, pattern)` pairs.

Copied from security-standards' `src/security_scan/token_shapes.py` (`SECRET_SHAPES`), at commit
568376e77cb411428c1e99b4f24f774346c63013. Each kind's name and pattern are the same as there.
"""

import re

SECRET_SHAPES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("GitHub token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("GitHub token", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("Slack token", re.compile(r"xox[abposr]-[A-Za-z0-9-]{10,}")),
    # Not preceded by a lowercase letter, digit or "-", so a slug like "risk-based-..." isn't
    # read as "sk-...", while a key joined to an uppercase name or a "_" ("MYKEYsk-...") is.
    ("OpenAI or Anthropic API key", re.compile(r"(?<![a-z0-9-])sk-(ant-)?[A-Za-z0-9_-]{20,}")),
    ("BWS access token", re.compile(r"0\.[0-9a-f-]{36}\.[A-Za-z0-9+/=:_-]{20,}")),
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
