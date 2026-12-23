"""A placed secret value where the landlord places it: a read-only file that only the process's
user can read (D-168). The instance's landlord credential and its Bitwarden token are placed this
way, and so is Change Manager's credential.

The placed source's contract is here: `PlacedCredential` is any source of one placed value, and
`CredentialAnswer` its answer. `PlacedFile` is the source that reads the file; the wiring passes the
path. `placed_answer` gives a source's answer, whatever the source does, and `read_placed` its
value, or the reason it couldn't be read. Both name the value by what it is.

`PlacedFile` reads the file anew at each ask and keeps nothing but the path, so the value can be
rotated in place without a restart. The checks are made on the opened file, not on the path, so
they and the read see the same file. No reason names the value, the file's content, or the path.
"""

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NoReturn, Protocol

from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue

# The largest file read, in bytes: a credential is a few dozen.
LARGEST_FILE: Final = 4096
# O_NONBLOCK: opening a pipe placed at the path doesn't wait for a writer.
_OPEN_FLAGS: Final = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_NOT_FOR_GROUP_OR_OTHERS: Final = stat.S_IRWXG | stat.S_IRWXO
_WRITE_BITS: Final = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH


@dataclass(frozen=True)
class CredentialAnswer:
    """A placed source's answer: the value, not there, or couldn't check. `Read` is the store's;
    `StoreAnswer` isn't used, since a placed value has no secret's name."""

    answer: Read
    value: SecretValue | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Read) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Read`, and its reason is text")
        expected = SecretValue if self.answer is Read.THE_VALUE else type(None)
        if type(self.value) is not expected:
            raise ValueError("only the value holds a secret's value, and it always does")
        if (self.answer is Read.COULDNT_CHECK) is (not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; the other answers give none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a read has three answers; compare its `answer` with `is`")


class PlacedCredential(Protocol):
    """Where one placed secret value is: the landlord credential, the Bitwarden token, or Change
    Manager's credential. `PlacedFile` reads one; the wiring passes the path. Whatever isn't a
    `CredentialAnswer`, or raises, couldn't check."""

    def read(self) -> object: ...


def placed_answer(placed: PlacedCredential, named: str) -> CredentialAnswer:
    """`placed`'s answer. A source that raises, or gives what isn't an answer, couldn't check. A
    reason names the value as `named` and never holds it."""
    try:
        answer = placed.read()
    except Exception as error:
        # Not swallowed: a source that fails is couldn't check, naming only the error's type,
        # since its text can hold where the value is or the value itself.
        reason = f"{named} couldn't be read: {type(error).__name__}"
        return CredentialAnswer(Read.COULDNT_CHECK, reason=reason)
    if not isinstance(answer, CredentialAnswer):
        reason = f"{named}'s source gave what isn't an answer"
        return CredentialAnswer(Read.COULDNT_CHECK, reason=reason)
    if answer.answer is Read.COULDNT_CHECK:
        return CredentialAnswer(Read.COULDNT_CHECK, reason=f"{named} couldn't be read")
    return answer


def read_placed(
    placed: PlacedCredential, named: str, shape: re.Pattern[str] | None = None
) -> SecretValue | str:
    """`placed`'s value, or the reason it couldn't be read, which names the value as `named` and
    never holds it. With `shape`, a value that doesn't fully match it couldn't be read."""
    answer = placed_answer(placed, named)
    if answer.answer is Read.NOT_THERE:
        return f"{named} isn't there"
    if answer.value is None:
        return answer.reason
    if shape is not None and shape.fullmatch(answer.value.reveal()) is None:
        return f"{named} isn't of its shape"
    return answer.value


def _couldnt_check(reason: str) -> CredentialAnswer:
    return CredentialAnswer(Read.COULDNT_CHECK, reason=f"the placed file {reason}")


def _refusal(mode: int, owner: int) -> str | None:
    """Why a file of `mode`, owned by `owner`, isn't one to read; None when it is."""
    if not stat.S_ISREG(mode):
        return "isn't a regular file"
    if owner != os.geteuid():
        return "isn't owned by the process's user"
    if mode & _WRITE_BITS:
        return "has a write bit"
    if mode & _NOT_FOR_GROUP_OR_OTHERS:
        return "grants access to group or others"
    return None


def _contents(descriptor: int) -> bytes:
    """The file's bytes, read up to one past the cap, so a larger file shows as larger."""
    read = b""
    while len(read) <= LARGEST_FILE:
        chunk = os.read(descriptor, LARGEST_FILE + 1 - len(read))
        if not chunk:
            break
        read += chunk
    return read


def _checked(descriptor: int) -> CredentialAnswer:
    try:
        opened = os.fstat(descriptor)
        refusal = _refusal(opened.st_mode, opened.st_uid)
        if refusal is not None:
            return _couldnt_check(refusal)
        content = _contents(descriptor)
    except OSError as error:
        # Not swallowed: a file that can't be read couldn't be checked, naming only the
        # error's type.
        return _couldnt_check(f"couldn't be read: {type(error).__name__}")
    if not content:
        return _couldnt_check("is empty")
    if len(content) > LARGEST_FILE:
        return _couldnt_check(f"is larger than {LARGEST_FILE} bytes")
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        # Not swallowed: bytes not of UTF-8 couldn't be checked; the error's text would
        # quote them.
        return _couldnt_check("isn't UTF-8")
    if text != text.strip():
        # Not trimmed: the file is exactly the value, so one with space around it isn't one.
        return _couldnt_check("has space around its value")
    return CredentialAnswer(Read.THE_VALUE, SecretValue(text))


class PlacedFile:
    """A placed value's source: the file at `path`, read at each ask."""

    __slots__ = ("_path",)

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> CredentialAnswer:
        try:
            if stat.S_ISLNK(os.lstat(self._path).st_mode):
                return _couldnt_check("is a symlink")
            descriptor = os.open(self._path, _OPEN_FLAGS)
        except FileNotFoundError:
            return CredentialAnswer(Read.NOT_THERE)
        except OSError as error:
            # Not swallowed: a file that can't be opened couldn't be checked, naming only the
            # error's type, since its text holds the path. A symlink placed between the look and
            # the open fails the open here.
            return _couldnt_check(f"couldn't be opened: {type(error).__name__}")
        try:
            return _checked(descriptor)
        finally:
            os.close(descriptor)
