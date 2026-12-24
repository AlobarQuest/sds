"""A file's whole text, from GitHub's replies.

GitHub's REST reference (https://docs.github.com/en/rest/repos/contents#get-repository-content): a
file of 1 MB or less comes base64-encoded in `content`. For a larger one, `encoding` is `none` and
`content` is empty, and the file is read as its git blob, by the sha the contents reply names
(https://docs.github.com/en/rest/git/blobs#get-a-blob), which comes in base64. Both are read up to
`LARGEST_FILE`. A blob that size, in base64, is well within the sender's own cap on a reply.

A file over the cap, or one that isn't UTF-8 text, is `Unusable`: only a change to the file helps.
Anything else that isn't the file whole is couldn't check. Reasons name what was read, never its
content.
"""

import base64
from collections.abc import Callable
from typing import Final

from sds.modules.github import replies
from sds.modules.github.answers import CouldntCheck, Unusable

MIB: Final = 1024 * 1024
LARGEST_FILE_MIB: Final = 4
# The most bytes a file SDS reads whole may hold. A launch's changed file is read out up to the
# same size, so a lock file that's read here can be written back.
LARGEST_FILE: Final = LARGEST_FILE_MIB * MIB
FILE: Final = frozenset({"file"})
BASE64: Final = "base64"
# The `encoding` of a file GitHub's contents reply names but doesn't send.
NOT_SENT: Final = "none"


def file_text(
    contents: dict[str, object],
    path: str,
    what: str,
    blob: Callable[[str], dict[str, object]],
) -> str:
    """The UTF-8 text of the file at `path` in GitHub's contents reply. `blob` reads the git blob
    of a sha, for a file the contents reply doesn't send."""
    replies.one_of(contents, "type", FILE)
    if replies.text(contents, "path") != path:
        raise CouldntCheck(f"GitHub answered for something other than {what}")
    size = replies.whole_number(contents, "size")
    refuse_too_large(size, what)
    sent = contents
    if replies.text(contents, "encoding") == NOT_SENT:
        sha = replies.commit(contents, "sha")
        sent = blob(sha)
        if replies.commit(sent, "sha") != sha:
            raise CouldntCheck(f"GitHub answered for a blob other than {what}'s")
    raw = _decoded(sent, what)
    if len(raw) != size:
        raise CouldntCheck(f"{what} GitHub sent isn't the size GitHub gives for it")
    return utf8_text(raw, what)


def refuse_too_large(size: int, what: str) -> None:
    if size > LARGEST_FILE:
        raise Unusable(f"{what} is over {LARGEST_FILE_MIB} MiB, the most SDS reads")


def utf8_text(raw: bytes, what: str) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        # Not swallowed: a file that isn't UTF-8 can't be used, with this reason.
        raise Unusable(f"{what} isn't UTF-8 text") from None


def _decoded(sent: dict[str, object], what: str) -> bytes:
    if replies.text(sent, "encoding") != BASE64:
        raise CouldntCheck(f"GitHub didn't send {what} whole, in base64")
    encoded = replies.field(sent, "content")
    if not isinstance(encoded, str):
        raise CouldntCheck("GitHub's content isn't text")
    try:
        return base64.b64decode(encoded.replace("\n", ""), validate=True)
    except ValueError:
        # Not swallowed: content that isn't base64, or isn't ASCII, is couldn't check, with this
        # reason. `binascii.Error` is a `ValueError`.
        raise CouldntCheck("GitHub's content isn't base64") from None
