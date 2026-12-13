"""One value of each secret shape, in `SECRET_SHAPES` order, to check that the record refuses it.

Each is joined from pieces when it's read, so that no file holds a secret's shape.
"""

SECRET_SAMPLES: tuple[tuple[str, str], ...] = (
    ("private key", "-----BEGIN " + "EC PRIVATE" + " KEY-----"),
    ("AWS access key", "AK" + "IA" + "QRSTUVWXYZ234567"),
    ("GitHub token", "gh" + "s_" + "b2" * 18),
    ("GitHub token", "github" + "_pat_" + "b2" * 11),
    ("Slack token", "xo" + "xp-" + "0987654321cd"),
    ("OpenAI or Anthropic API key", "s" + "k-ant-" + "b2" * 12),
    ("BWS access token", "0" + "." + "abcdef12-3456-7890-abcd-ef1234567890" + "." + "b2" * 12),
    ("SDS landlord credential", "sds" + "l_" + "b2" * 21 + "A"),
)
