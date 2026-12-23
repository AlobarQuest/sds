"""The shape of the list of approved releases, `deploy/releases.toml`, stated once: the release list
check (`release_list_check`) and the landlord, which reads it from outside, both read it here.

It's TOML that holds nothing but `[[release]]` entries, oldest first, so the last is the newest.
Each has the `commit` its images were built from, the `date` it was approved, no earlier than the
entry's before it, and `images`: the registry digest of each of `IMAGES` and of no other. A commit
may be on the list twice, since going back to an earlier release is a new entry.

A list not of this shape raises `ReleaseListError`, which names each problem by its entry's number
and its key, and never gives a value.
"""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

from sds.checks.word_list import COMMIT

RELEASE_LIST: Final = Path("deploy/releases.toml")
LANDLORD: Final = "sds-landlord"
INSTANCE: Final = "sds-instance"
CHANGE_MANAGER: Final = "sds-change-manager"
IMAGES: Final = (LANDLORD, INSTANCE, CHANGE_MANAGER)
DIGEST: Final = re.compile(r"sha256:[0-9a-f]{64}")
ENTRIES: Final = "release"
# The largest list the landlord reads, in bytes: room for more than two thousand releases.
LARGEST_LIST: Final = 1024 * 1024
KEYS: Final = frozenset({"commit", "date", "images"})


class ReleaseListError(Exception):
    """The list isn't of its shape. `problems` says each thing wrong with it, and gives no value."""

    def __init__(self, *problems: str) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Release:
    """One approved release. `images` holds each image's digest, by the image's name."""

    commit: str
    approved: date
    images: Mapping[str, str]


def releases_from(given: bytes) -> tuple[Release, ...]:
    """Each approved release on the list `given`, oldest first, or `ReleaseListError`."""
    if len(given) > LARGEST_LIST:
        raise ReleaseListError(f"it's larger than {LARGEST_LIST} bytes")
    try:
        listed = tomllib.loads(given.decode())
    except (ValueError, RecursionError) as error:
        # A `ValueError` is text that isn't UTF-8 or TOML, or a number too long to read.
        # The error's text can quote the list, so only its type is said.
        raise ReleaseListError(f"it isn't TOML: {type(error).__name__}") from None
    if set(listed) - {ENTRIES}:
        raise ReleaseListError(f"it holds something besides [[{ENTRIES}]]")
    entries = listed.get(ENTRIES, [])
    if not isinstance(entries, list):
        raise ReleaseListError(f"{ENTRIES} isn't a list of entries")
    problems = [
        f"entry {number}: {problem}"
        for number, entry in enumerate(entries, start=1)
        for problem in _problems(entry)
    ]
    if problems:
        raise ReleaseListError(*problems)
    releases = tuple(Release(each["commit"], each["date"], each["images"]) for each in entries)
    early = [
        f"entry {number}: its date is before the one before it"
        for number in range(2, len(releases) + 1)
        if releases[number - 1].approved < releases[number - 2].approved
    ]
    if early:
        raise ReleaseListError(*early)
    return releases


def _problems(entry: Any) -> list[str]:
    if not isinstance(entry, dict) or set(entry) != KEYS:
        return [f"it isn't exactly {', '.join(sorted(KEYS))}"]
    problems = []
    if not _is(COMMIT, entry["commit"]):
        problems.append("commit isn't a full commit id")
    # A TOML date with a time is a `datetime`, which is a `date` too.
    if type(entry["date"]) is not date:
        problems.append("date isn't a date alone")
    images = entry["images"]
    if not isinstance(images, dict) or set(images) != set(IMAGES):
        return [*problems, f"images isn't exactly {', '.join(IMAGES)}"]
    return problems + [
        f"images.{name} isn't a registry digest" for name in IMAGES if not _is(DIGEST, images[name])
    ]


def _is(pattern: re.Pattern[str], given: object) -> bool:
    return isinstance(given, str) and pattern.fullmatch(given) is not None
