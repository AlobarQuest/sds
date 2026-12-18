"""An onboarding proposed to the client, as stored content, and the fingerprint of that content (HQ
decision D-174; rule 31). The member's record holds it (`sds.record.onboarding_entries`), the
instance gives it in the read, and Change Manager builds its page from it alone.

The content is one JSON object with the keys `PARTS`, in that order:

- `footprint`: the member's footprint as onboarding's file gives it, with the keys
  `FOOTPRINT_PARTS` in that order. `deploys` is null for an app that doesn't deploy, or an object
  with the keys `DEPLOYS_PARTS`; `migrations` is null for none, or an object with the keys
  `MIGRATIONS_PARTS`.
- `missing`: what the member is missing, in the order given, each an object with the keys
  `MISSING_PARTS`: the feature, what's missing, and who adds it (an `AddedBy` value).
- `readiness`: each feature's readiness, in the order given, each an object with the keys
  `READINESS_PARTS`: the feature, and its check's answer (`sds.checks.result.Answer`'s value).

The encoding the fingerprint hashes is `compact_text` of the content with every object's keys in
the order above, whatever order they're given in, so the order of each list is part of what's
approved. Nothing holds the fingerprint: it's derived from the content each time.

It imports nothing heavier than the checks' JSON text and the fingerprint, so Change Manager can
import it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Final

from sds.checks.json_text import compact_text
from sds.checks.result import Answer
from sds.identity_and_secrets.values import Fingerprint, fingerprint_of

PARTS: Final = ("footprint", "missing", "readiness")
FOOTPRINT_PARTS: Final = (
    "owner",
    "repository",
    "resource",
    "npm",
    "commands",
    "databases",
    "deploys",
    "migrations",
)
DEPLOYS_PARTS: Final = (
    "app",
    "running_commit_host",
    "running_commit_path",
    "health_host",
    "health_path",
)
MIGRATIONS_PARTS: Final = ("command", "path", "databases")
MISSING_PARTS: Final = ("feature", "missing", "added_by")
READINESS_PARTS: Final = ("feature", "answer")


class AddedBy(Enum):
    """Who adds what's missing: onboarding, on the hosting side, or someone outside SDS."""

    ONBOARDING = "onboarding creates it"
    OUTSIDE_SDS = "added outside SDS"


@dataclass(frozen=True)
class Missing:
    """One thing a member is missing for a feature, and who adds it."""

    feature: str
    missing: str
    added_by: AddedBy

    def __post_init__(self) -> None:
        if not (_is_text(self.feature) and _is_text(self.missing)):
            raise ValueError("what's missing names its feature and what's missing")
        if type(self.added_by) is not AddedBy:
            raise ValueError("what's missing says who adds it")

    def content(self) -> dict[str, object]:
        return {"feature": self.feature, "missing": self.missing, "added_by": self.added_by.value}


@dataclass(frozen=True)
class Readiness:
    """One feature's readiness check: passed, failed, or couldn't check."""

    feature: str
    answer: Answer

    def __post_init__(self) -> None:
        if not _is_text(self.feature):
            raise ValueError("a feature's readiness names its feature")
        if type(self.answer) is not Answer:
            raise ValueError("a feature's readiness is passed, failed, or couldn't check")

    def content(self) -> dict[str, object]:
        return {"feature": self.feature, "answer": self.answer.value}


def encoding_of(content: Mapping[str, object]) -> str:
    """The content's encoding. Raises `ValueError` when an object doesn't have exactly its keys."""
    whole = _ordered(content, PARTS, "an onboarding proposed")
    footprint = _ordered(whole["footprint"], FOOTPRINT_PARTS, "its footprint")
    for part, keys in (("deploys", DEPLOYS_PARTS), ("migrations", MIGRATIONS_PARTS)):
        if footprint[part] is not None:
            footprint[part] = _ordered(footprint[part], keys, f"its footprint's {part}")
    whole["footprint"] = footprint
    whole["missing"] = _each(whole["missing"], MISSING_PARTS, "what's missing")
    whole["readiness"] = _each(whole["readiness"], READINESS_PARTS, "its readiness")
    return compact_text(whole)


def fingerprint_of_content(content: Mapping[str, object]) -> Fingerprint:
    return fingerprint_of(encoding_of(content))


def _ordered(given: object, keys: tuple[str, ...], what: str) -> dict[str, object]:
    if not isinstance(given, Mapping) or set(given) != set(keys):
        raise ValueError(f"{what} doesn't have exactly its parts")
    return {key: given[key] for key in keys}


def _each(given: object, keys: tuple[str, ...], what: str) -> list[dict[str, object]]:
    if not isinstance(given, (list, tuple)):
        raise ValueError(f"{what} isn't a list")
    return [_ordered(item, keys, what) for item in given]


def _is_text(value: object) -> bool:
    return type(value) is str and bool(value.strip())
