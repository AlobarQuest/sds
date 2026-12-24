"""The npm registry's advisory data for installed dependencies, and a vulnerable one's fix (house
rule 7; rules 25, 26, and 30).

Two reads, each sent by the reader through the outbound guard with a permit for that one request,
and neither holding a credential. `read_advisories` is a POST to `ADVISORIES_PATH`, the registry's
bulk advisory endpoint, naming one batch's dependencies and their installed versions alone. npm
documents no limit for it, so `batches` holds SDS's own: at most `MOST_ASKED` dependencies and
`LARGEST_ASK` bytes in each. `read_fix` is a GET of one vulnerable dependency's abbreviated
document, `/<name>`, for its published versions.

What the registry sends is checked before it's used (rule 30). The advisory reply is one JSON
object, whose entry for a dependency, if it has one, is a list of objects, each with an `id`, a
positive whole number, and a `vulnerable_versions` range in the form `vulnerable_range` reads. The
document is one JSON object whose `name` is the dependency's and whose `versions` is an object;
only its keys that are release versions are read. Anything else is couldn't check, in fixed words
that never repeat the reply: for the whole batch when the reply can't be read, and for the one
dependency when its own entry can't. Other keys are never read, but for each advisory's `severity`,
which is told and decides nothing: a value npm doesn't document, or none, is told as unknown.

An advisory whose range doesn't hold the installed version is left out. The ones that do are named
by their ids in number order, and their ranges joined by ` || ` are the one range the fix is
outside: the lowest published release version later than the installed one, across a major version
if that's the only fix (`vulnerable_range.lowest_fix`).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.checks.run_check import CouldntCheckError
from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.installed import LockedDependency
from sds.modules.github.reader import a_dependency_name
from sds.verify.major_version import is_a_full_version
from sds.verify.vulnerable_range import VulnerableRange, lowest_fix, read_range

ADVISORIES_PATH: Final = "/-/npm/v1/security/advisories/bulk"
# npm's abbreviated document: the published versions, without each one's whole manifest.
ABBREVIATED: Final = "application/vnd.npm.install-v1+json"
# The most dependencies one request asks about, and the most bytes its body holds.
MOST_ASKED: Final = 250
LARGEST_ASK: Final = 64 * 1024
# What JSON adds around a name and one version, at the most: quotes, brackets, a colon, and commas.
_AROUND: Final = len('"":[""],')
# npm reads no longer version (node-semver, `MAX_LENGTH`).
LONGEST_VERSION: Final = 256
# How serious an advisory is, from the least: the levels in npm's documentation (npm Docs, "npm
# audit", the bulk advisory endpoint's `severity` and the `audit-level` setting).
SERIOUSNESS: Final = ("info", "low", "moderate", "high", "critical")
UNKNOWN: Final = "unknown"

# What the reader sends: the method, the path, the body, and the Accept header; the reply, or
# couldn't check's reason, which names an error's type and never its text.
type Send = Callable[[str, str, bytes | None, str], Reply | str]


class Vulnerable(Enum):
    NOT_VULNERABLE = "not vulnerable"
    VULNERABLE = "vulnerable"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an advisory read has three answers; compare it with `is`")


@dataclass(frozen=True)
class Vulnerability:
    """Vulnerable names the advisories by id, the range they make, and how serious the most serious
    one is. Couldn't check gives a reason. Not vulnerable holds nothing."""

    answer: Vulnerable
    advisories: tuple[str, ...] = ()
    vulnerable: str = ""
    seriousness: str = ""
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Vulnerable):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        found = self.answer is Vulnerable.VULNERABLE
        for held in (self.advisories, self.vulnerable, self.seriousness):
            if found is not bool(held):
                raise ValueError(
                    "only vulnerable names advisories, their range, and how serious they are, and"
                    " it always does"
                )
        if (self.answer is Vulnerable.COULDNT_CHECK) is not bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason, and only it does")

    @classmethod
    def of(cls, advisories: tuple[str, ...], vulnerable: str, seriousness: str) -> "Vulnerability":
        return cls(Vulnerable.VULNERABLE, advisories, vulnerable, seriousness)


NO_ADVISORY: Final = Vulnerability(Vulnerable.NOT_VULNERABLE)


def _couldnt_check(reason: str) -> Vulnerability:
    return Vulnerability(Vulnerable.COULDNT_CHECK, reason=reason)


@dataclass(frozen=True)
class Batch:
    """The dependencies one request asks about, and its body. `batches` makes each."""

    dependencies: tuple[LockedDependency, ...]
    body: bytes


def can_be_asked(dependency: LockedDependency) -> bool:
    """Whether the registry can be asked about the dependency: its name is in npm's form, and its
    version is a full SemVer version, no longer than npm reads."""
    try:
        name, version = a_dependency_name(dependency.name), dependency.version
    except ValueError:
        # Not swallowed: a name that isn't npm's is this answer.
        return False
    return bool(name) and is_a_full_version(version) and len(version) <= LONGEST_VERSION


def batches(dependencies: Iterable[LockedDependency]) -> tuple[Batch, ...]:
    """`dependencies`, each once and in order, in batches within the limits. One that can't be asked
    about is refused with `ValueError`, which doesn't repeat it."""
    made: list[Batch] = []
    held: list[LockedDependency] = []
    size = 0
    for each in sorted(set(dependencies)):
        if not can_be_asked(each):
            raise ValueError("a dependency's name or version isn't one the registry can be asked")
        adds = len(each.name) + len(each.version) + _AROUND
        # The body's own two braces take the last two bytes.
        if held and (len(held) == MOST_ASKED or size + adds > LARGEST_ASK - 2):
            made.append(_batch(held))
            held, size = [], 0
        held.append(each)
        size += adds
    if held:
        made.append(_batch(held))
    return tuple(made)


def _batch(dependencies: list[LockedDependency]) -> Batch:
    versions: dict[str, list[str]] = {}
    for each in dependencies:
        versions.setdefault(each.name, []).append(each.version)
    return Batch(tuple(dependencies), compact_text(versions).encode())


@dataclass(frozen=True)
class _Advisory:
    id: int
    vulnerable: str
    range: VulnerableRange
    seriousness: str


def read_advisories(send: Send, batch: Batch) -> dict[LockedDependency, Vulnerability]:
    """What the registry's advisories say of each dependency in `batch`, from one request."""
    try:
        found = _found(send("POST", ADVISORIES_PATH, batch.body, "application/json"))
    except CouldntCheckError as error:
        # Not swallowed: couldn't check for the whole batch, with the error's fixed words.
        return dict.fromkeys(batch.dependencies, _couldnt_check(str(error)))
    return {each: _vulnerability(found, each) for each in batch.dependencies}


def _found(reply: Reply | str) -> dict[str, object]:
    if isinstance(reply, str):
        raise CouldntCheckError(f"the registry's advisories couldn't be read: {reply}")
    if reply.status != 200:
        raise CouldntCheckError(f"the registry's advisories answered {reply.status}")
    body = object_from(reply.body)
    if body is None:
        raise CouldntCheckError("the registry's advisories aren't one JSON object")
    return body


def _vulnerability(found: dict[str, object], dependency: LockedDependency) -> Vulnerability:
    try:
        advisories = _advisories(found, dependency.name)
        holding = [each for each in advisories if each.range.holds(dependency.version)]
    except CouldntCheckError as error:
        # Not swallowed: couldn't check for the dependency, with the error's fixed words.
        return _couldnt_check(str(error))
    if not holding:
        return NO_ADVISORY
    holding.sort(key=lambda each: each.id)
    vulnerable = " || ".join(dict.fromkeys(each.vulnerable for each in holding))
    return Vulnerability.of(tuple(str(each.id) for each in holding), vulnerable, _worst(holding))


def _worst(advisories: list[_Advisory]) -> str:
    """How serious the most serious advisory is. One that's unknown could be more serious than any
    known level but the highest, so it's told too."""
    given = {each.seriousness for each in advisories}
    known = [level for level in SERIOUSNESS if level in given]
    if not known:
        return UNKNOWN
    if UNKNOWN in given and known[-1] != SERIOUSNESS[-1]:
        return f"{known[-1]}, and unknown for another advisory"
    return known[-1]


def read_fix(send: Send, name: str, installed: str, vulnerable: str) -> str | None:
    """The lowest published release version later than `installed` and outside the range
    `vulnerable`, or None when none is published. Published versions that can't be read are couldn't
    check. `name` and `installed` are checked by the caller."""
    reply = send("GET", f"/{name}", None, ABBREVIATED)
    if isinstance(reply, str):
        raise CouldntCheckError(f"the registry's published versions couldn't be read: {reply}")
    return lowest_fix(installed, _published(reply, name), read_range(vulnerable))


def _advisories(found: dict[str, object], name: str) -> list[_Advisory]:
    listed = found.get(name, [])
    if type(listed) is not list:
        raise CouldntCheckError("the registry's advisories for the dependency aren't a list")
    return [_advisory(each) for each in listed]


def _advisory(given: object) -> _Advisory:
    if type(given) is not dict:
        raise CouldntCheckError("an advisory isn't a JSON object")
    number, vulnerable = given.get("id"), given.get("vulnerable_versions")
    if type(number) is not int or number <= 0:
        raise CouldntCheckError("an advisory's id isn't a positive whole number")
    if type(vulnerable) is not str:
        raise CouldntCheckError("an advisory's vulnerable range isn't text")
    severity = given.get("severity")
    seriousness = severity if type(severity) is str and severity in SERIOUSNESS else UNKNOWN
    return _Advisory(number, vulnerable, read_range(vulnerable), seriousness)


def _published(reply: Reply, name: str) -> list[str]:
    if reply.status != 200:
        raise CouldntCheckError(f"the registry's published versions answered {reply.status}")
    body = object_from(reply.body)
    if body is None:
        raise CouldntCheckError("the registry's published versions aren't one JSON object")
    if body.get("name") != name:
        raise CouldntCheckError("the registry's published versions are another dependency's")
    versions = body.get("versions")
    if type(versions) is not dict:
        raise CouldntCheckError("the registry's published versions aren't an object")
    return list(versions)
