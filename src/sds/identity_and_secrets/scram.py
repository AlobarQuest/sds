"""A password as PostgreSQL keeps it, a SCRAM-SHA-256 verifier (RFC 5802, RFC 7677): what a role's
password is changed with, so the password itself never reaches the landlord, the database's log, or
a command line (rule 23).

A verifier proves a password and doesn't give it. It's still a secret's value here: it's held as a
`SecretValue`, and no answer or log line repeats it. The value has to be printable ASCII with no
space, which PostgreSQL takes as it is, with nothing to prepare (RFC 4013).
"""

import base64
import hashlib
import hmac
import re
import secrets
from typing import Final

from sds.identity_and_secrets.values import SecretValue

ITERATIONS: Final = 4096
SALT_BYTES: Final = 16
PLAIN: Final = re.compile(r"[!-~]+")
_BASE64: Final = "[A-Za-z0-9+/]"
# A 16-byte salt, and two SHA-256 digests, each as base64.
VERIFIER: Final = re.compile(
    rf"SCRAM-SHA-256\${ITERATIONS}:{_BASE64}{{22}}==\${_BASE64}{{43}}=:{_BASE64}{{43}}="
)


def verifier_for(password: SecretValue, salt: bytes | None = None) -> SecretValue:
    """The verifier of `password`, on a new salt; only a test gives one."""
    text = password.reveal()
    if PLAIN.fullmatch(text) is None:
        raise ValueError("a role's password is printable ASCII with no space")
    salt = secrets.token_bytes(SALT_BYTES) if salt is None else salt
    salted = hashlib.pbkdf2_hmac("sha256", text.encode(), salt, ITERATIONS)
    stored = hashlib.sha256(_keyed(salted, b"Client Key")).digest()
    server = _keyed(salted, b"Server Key")
    given = f"{ITERATIONS}:{_encoded(salt)}${_encoded(stored)}:{_encoded(server)}"
    return SecretValue(f"SCRAM-SHA-256${given}")


def is_a_verifier(text: object) -> bool:
    return isinstance(text, str) and VERIFIER.fullmatch(text) is not None


def _keyed(key: bytes, text: bytes) -> bytes:
    return hmac.digest(key, text, "sha256")


def _encoded(given: bytes) -> str:
    return base64.b64encode(given).decode()
