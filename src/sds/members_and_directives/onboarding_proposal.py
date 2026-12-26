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

It may also hold these keys, `MORE_PARTS`, after those and in that order. Content written before
they were holds none of them. It says nothing of them, and keeps the fingerprint it had.

- `creates`: what onboarding creates once the client approves, less what's there already, an object
  with the keys `CREATES_PARTS`. `app` is null for none, or an object with the keys `APP_PARTS`:
  the branch it's built from, its port, and its limits. `databases` lists each database, an object
  with the keys `DATABASE_PARTS`: the landlord's name for it, and its limits.
- `unread`: what couldn't be read, in the order given, each an object with the keys `UNREAD_PARTS`:
  the feature, what couldn't be read, why, and GitHub's HTTP status, or null.
- `replaces`: the fingerprint, in hex, of the onboarding in force that this one corrects. So an
  onboarding put back to what it was before is a new proposal, with a fingerprint of its own. It's
  left out when there's none in force, or the one in force was never proposed.
- `take_over`: what a takeover of an app that already runs would take, an object with the keys
  `TAKE_OVER_PARTS`. `app` has the keys `TAKEN_APP_PARTS`, `source` `TAKEN_SOURCE_PARTS`, each of
  `storage` `TAKEN_STORAGE_PARTS`, each of `other_database_hosts` `OTHER_HOST_PARTS`, and each of
  `databases` `TAKEN_DATABASE_PARTS`, whose `backup` has the keys `BACKUP_PARTS`. `domains` and
  `settings` are lists of text. In place of the app's name, `source`, `domains`, `settings`,
  `storage`, or a database's version, an object with the one key `COULDNT_CHECK` says why it
  couldn't be checked. `sds.members_and_directives.take_over_proposed` says what each value is. It's
  left out when nothing is taken over.

The features, what's missing, and who adds it are `sds.members_and_directives.readiness`'s, and
`proposed_of` takes the parts from the readiness checks' result.

The encoding the fingerprint hashes is `compact_text` of the content with every object's keys in
the order above, whatever order they're given in, so the order of each list is part of what's
approved. Nothing holds the fingerprint: it's derived from the content each time.

It imports nothing heavier than the checks' JSON text, the fingerprint, and the readiness checks'
result, so Change Manager can import it.
"""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Final, TypeGuard

from sds.checks.json_text import compact_text
from sds.checks.result import Answer
from sds.identity_and_secrets.values import Fingerprint, fingerprint_of
from sds.members_and_directives.readiness import (
    ADDRESSES_ITEM,
    Missing,
    Readiness,
    ReadyFor,
    Unread,
    database_item,
    existing_item,
)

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
MORE_PARTS: Final = ("creates", "unread", "replaces", "take_over")
CREATES_PARTS: Final = ("app", "databases")
APP_PARTS: Final = ("branch", "port", "cpu_millicores", "memory_mib")
DATABASE_PARTS: Final = ("name", "cpu_millicores", "memory_mib")
UNREAD_PARTS: Final = ("feature", "unread", "reason", "status")
TAKE_OVER_PARTS: Final = (
    "app",
    "source",
    "domains",
    "settings",
    "other_database_hosts",
    "settings_whose_host_couldnt_be_checked",
    "storage",
    "databases",
    "list_fingerprint",
)
TAKEN_APP_PARTS: Final = ("uuid", "name")
TAKEN_SOURCE_PARTS: Final = ("repository", "branch")
TAKEN_STORAGE_PARTS: Final = ("kind", "name", "mount_path", "host_path")
OTHER_HOST_PARTS: Final = ("host", "settings")
TAKEN_DATABASE_PARTS: Final = ("uuid", "engine", "version", "backup")
BACKUP_PARTS: Final = ("answer", "reason")
# The one key of what's in the place of a part of a takeover that couldn't be checked.
COULDNT_CHECK: Final = "couldnt_check"


type FeatureMissing = tuple[ReadyFor, Missing]
type FeatureAnswer = tuple[ReadyFor, Answer]
type FeatureUnread = tuple[ReadyFor, Unread]


@dataclass(frozen=True, kw_only=True)
class AppToCreate:
    """The app onboarding creates, which the footprint names. Its fields are `APP_PARTS`."""

    branch: str
    port: int
    cpu_millicores: int
    memory_mib: int


@dataclass(frozen=True, kw_only=True)
class DatabaseToCreate:
    """A database onboarding creates, by the landlord's name. Its fields are `DATABASE_PARTS`."""

    name: str
    cpu_millicores: int
    memory_mib: int


@dataclass(frozen=True, kw_only=True)
class ToCreate:
    """What onboarding creates for the member once the client approves."""

    app: AppToCreate | None
    databases: tuple[DatabaseToCreate, ...]


def proposed_of(
    readiness: Readiness,
) -> tuple[tuple[FeatureMissing, ...], tuple[FeatureAnswer, ...]]:
    """What's missing, each with its feature, and each feature's answer, from the readiness checks'
    result, in the order it gives them."""
    features = readiness.features
    missing = tuple((each.feature, item) for each in features for item in each.missing)
    return missing, tuple((each.feature, each.answer) for each in features)


def unread_of(readiness: Readiness) -> tuple[FeatureUnread, ...]:
    """What couldn't be read, each with its feature, in the order the readiness checks give it."""
    return tuple((each.feature, item) for each in readiness.features for item in each.unread)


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


def features_on(content: Mapping[str, Any]) -> tuple[ReadyFor, ...]:
    """The features on for the member once the client approves the onboarding `content` holds and
    what it creates is created, in `ReadyFor`'s order. The one home of it: the member's record takes
    what comes in force from it, and Change Manager's page what it shows, so the client approves
    what comes in force.

    A feature is on when it passed. Two are also on when they didn't:

    - Deploy, when it couldn't be checked, and all that couldn't be read is at the addresses of an
      app that isn't deployed yet, which `ADDRESSES_ITEM` says.
    - Backups, when it failed or couldn't be checked, what's missing says which databases aren't
      ready, and at least one is: one that isn't never turns the others off (house rule 5).
      `databases_not_ready` names those.

    Migrations is on only with Deploy, since the app would keep running its old code."""
    missing, databases = content["missing"], content["footprint"]["databases"]
    some_ready = len(databases_not_ready(databases, missing)) < len(databases)
    on_with = {feature: {Answer.PASSED.value} for feature in ReadyFor}
    if any(each["missing"] == ADDRESSES_ITEM for each in missing):
        on_with[ReadyFor.DEPLOY].add(Answer.COULDNT_CHECK.value)
    if some_ready and any(each["feature"] == ReadyFor.BACKUPS.value for each in missing):
        on_with[ReadyFor.BACKUPS] |= {Answer.COULDNT_CHECK.value, Answer.FAILED.value}
    answers = [(each["feature"], each["answer"]) for each in content["readiness"]]
    on = [
        feature
        for feature in ReadyFor
        if any((feature.value, answer) in answers for answer in on_with[feature])
    ]
    if ReadyFor.DEPLOY not in on:
        on = [feature for feature in on if feature is not ReadyFor.MIGRATIONS]
    return tuple(on)


def databases_not_ready(
    databases: Sequence[str], missing: Sequence[Mapping[str, Any]]
) -> tuple[str, ...]:
    """Those of the footprint's `databases` that house rule 5 doesn't back up, by what's `missing`,
    as the content holds it: each that exists and that onboarding doesn't create."""
    lacks = [each["missing"] for each in missing if each["feature"] == ReadyFor.BACKUPS.value]
    return tuple(name for name in databases if existing_item(database_item(name)) in lacks)


def missing_content(given: FeatureMissing) -> dict[str, object]:
    feature, item = given
    return {"feature": feature.value, "missing": item.what, "added_by": item.added_by.value}


def answer_content(given: FeatureAnswer) -> dict[str, object]:
    feature, answer = given
    return {"feature": feature.value, "answer": answer.value}


def creates_content(given: ToCreate) -> dict[str, object]:
    return {
        "app": None if given.app is None else asdict(given.app),
        "databases": [asdict(each) for each in given.databases],
    }


def unread_content(given: FeatureUnread) -> dict[str, object]:
    feature, item = given
    return {
        "feature": feature.value,
        "unread": item.what,
        "reason": item.reason,
        "status": item.status,
    }


def encoding_of(content: Mapping[str, object]) -> str:
    """The content's encoding. Raises `ValueError` when an object doesn't have exactly its keys."""
    more = tuple(part for part in MORE_PARTS if part in content)
    whole = _ordered(content, (*PARTS, *more), "an onboarding proposed")
    footprint = _ordered(whole["footprint"], FOOTPRINT_PARTS, "its footprint")
    for part, keys in (("deploys", DEPLOYS_PARTS), ("migrations", MIGRATIONS_PARTS)):
        if footprint[part] is not None:
            footprint[part] = _ordered(footprint[part], keys, f"its footprint's {part}")
    whole["footprint"] = footprint
    whole["missing"] = _each(whole["missing"], MISSING_PARTS, "what's missing")
    whole["readiness"] = _each(whole["readiness"], READINESS_PARTS, "its readiness")
    if "creates" in more:
        creates = _ordered(whole["creates"], CREATES_PARTS, "what it creates")
        if creates["app"] is not None:
            creates["app"] = _ordered(creates["app"], APP_PARTS, "the app it creates")
        creates["databases"] = _each(creates["databases"], DATABASE_PARTS, "what it creates")
        whole["creates"] = creates
    if "unread" in more:
        whole["unread"] = _each(whole["unread"], UNREAD_PARTS, "what couldn't be read")
    if "take_over" in more:
        whole["take_over"] = _take_over(whole["take_over"])
    return compact_text(whole)


def fingerprint_of_content(content: Mapping[str, object]) -> Fingerprint:
    return fingerprint_of(encoding_of(content))


def is_unchecked(given: object) -> TypeGuard[Mapping[str, object]]:
    """Whether a part of a takeover says why it couldn't be checked, in place of its value."""
    return isinstance(given, Mapping) and set(given) == {COULDNT_CHECK}


def _take_over(given: object) -> dict[str, object]:
    whole = _ordered(given, TAKE_OVER_PARTS, "what it takes over")
    whole["app"] = _ordered(whole["app"], TAKEN_APP_PARTS, "the app it takes over")
    if not is_unchecked(whole["source"]):
        whole["source"] = _ordered(whole["source"], TAKEN_SOURCE_PARTS, "the app's source")
    if not is_unchecked(whole["storage"]):
        whole["storage"] = _each(whole["storage"], TAKEN_STORAGE_PARTS, "the app's storage")
    whole["other_database_hosts"] = _each(
        whole["other_database_hosts"], OTHER_HOST_PARTS, "the other database hosts"
    )
    databases = _each(whole["databases"], TAKEN_DATABASE_PARTS, "the databases it takes over")
    for each in databases:
        each["backup"] = _ordered(each["backup"], BACKUP_PARTS, "a database's backup")
    whole["databases"] = databases
    plain = [whole["domains"], whole["settings"], whole["app"]["name"]]
    for each in (*plain, *(database["version"] for database in databases)):
        if isinstance(each, Mapping) and not is_unchecked(each):
            raise ValueError("a part of what it takes over is an object with other keys")
    return whole


def _ordered(given: object, keys: tuple[str, ...], what: str) -> dict[str, object]:
    if not isinstance(given, Mapping) or set(given) != set(keys):
        raise ValueError(f"{what} doesn't have exactly its parts")
    return {key: given[key] for key in keys}


def _each(given: object, keys: tuple[str, ...], what: str) -> list[dict[str, object]]:
    if not isinstance(given, (list, tuple)):
        raise ValueError(f"{what} isn't a list")
    return [_ordered(item, keys, what) for item in given]
