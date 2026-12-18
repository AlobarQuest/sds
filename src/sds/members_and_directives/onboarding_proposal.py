"""An onboarding proposed to the client, as stored content, and the fingerprint of that content (HQ
decision D-174; rule 31). The member's record holds it (`sds.record.onboarding_entries`), the
instance gives it in the read, and Change Manager builds its page from it alone.

The content is one JSON object with the keys `PARTS`, in that order:

- `footprint`: the member's footprint as onboarding's file gives it, with the keys
  `FOOTPRINT_PARTS` in that order. `deploys` is null for an app that doesn't deploy, or an object
  with the keys `DEPLOYS_PARTS`; `migrations` is null for none, or an object with the keys
  `MIGRATIONS_PARTS`.
- `missing`: what the member is missing, in the order given, each an object with the keys
  `MISSING_PARTS`: the feature (a `ReadyFor` value), what's missing, and who adds it (an `AddedBy`
  value), as `missing_content` gives it.
- `readiness`: each feature's readiness, in the order given, each an object with the keys
  `READINESS_PARTS`: the feature (a `ReadyFor` value), and its check's answer
  (`sds.checks.result.Answer`'s value), as `answer_content` gives it.

The features, what's missing, and who adds it are `sds.members_and_directives.readiness`'s, and
`proposed_of` takes the parts from the readiness checks' result. What couldn't be read isn't part
of the proposal.

The encoding the fingerprint hashes is `compact_text` of the content with every object's keys in
the order above, whatever order they're given in, so the order of each list is part of what's
approved. Nothing holds the fingerprint: it's derived from the content each time.

It imports nothing heavier than the checks' JSON text, the fingerprint, and the readiness checks'
result, so Change Manager can import it.
"""

from collections.abc import Mapping
from typing import Final

from sds.checks.json_text import compact_text
from sds.checks.result import Answer
from sds.identity_and_secrets.values import Fingerprint, fingerprint_of
from sds.members_and_directives.readiness import Missing, Readiness, ReadyFor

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


type FeatureMissing = tuple[ReadyFor, Missing]
type FeatureAnswer = tuple[ReadyFor, Answer]


def proposed_of(
    readiness: Readiness,
) -> tuple[tuple[FeatureMissing, ...], tuple[FeatureAnswer, ...]]:
    """What's missing, each with its feature, and each feature's answer, from the readiness checks'
    result, in the order it gives them."""
    features = readiness.features
    missing = tuple((each.feature, item) for each in features for item in each.missing)
    return missing, tuple((each.feature, each.answer) for each in features)


def content_of(
    footprint: Mapping[str, object],
    missing: tuple[FeatureMissing, ...],
    answers: tuple[FeatureAnswer, ...],
) -> dict[str, object]:
    """The stored content of an onboarding of `footprint`, with what's missing and each feature's
    answer in the order given."""
    return {
        "footprint": dict(footprint),
        "missing": [missing_content(each) for each in missing],
        "readiness": [answer_content(each) for each in answers],
    }


def missing_content(given: FeatureMissing) -> dict[str, object]:
    feature, item = given
    return {"feature": feature.value, "missing": item.what, "added_by": item.added_by.value}


def answer_content(given: FeatureAnswer) -> dict[str, object]:
    feature, answer = given
    return {"feature": feature.value, "answer": answer.value}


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
