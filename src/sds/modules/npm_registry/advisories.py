"""The npm registry's advisory data for one installed version of a dependency (house rule 7; rules
25, 26, and 30).

Two reads, each sent by the reader through the outbound guard with a permit for that one request,
and neither holding a credential. First a POST to `ADVISORIES_PATH`, the registry's bulk advisory
endpoint, naming the dependency and its installed version alone. Then, only when an advisory's
vulnerable range holds the installed version, a GET of the dependency's abbreviated document,
`/<name>`, for its published versions.

What the registry sends is checked before it's used (rule 30). The advisory reply is one JSON
object, whose entry for the dependency, if it has one, is a list of objects, each with an `id`, a
positive whole number, and a `vulnerable_versions` range in the form `vulnerable_range` reads. The
document is one JSON object whose `name` is the dependency's and whose `versions` is an object;
only its keys that are release versions are read. Anything else is couldn't check, in fixed words
that never repeat the reply. Other keys are never read.

An advisory whose range doesn't hold the installed version is left out. The ones that do are named
by their ids in number order, and their ranges joined by ` || ` are the one range the fix is
outside: the lowest published release version later than the installed one, across a major version
if that's the only fix (`vulnerable_range.lowest_fix`). None published is vulnerable with no fix.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.checks.run_check import CouldntCheckError
from sds.identity_and_secrets.outbound import Reply
from sds.verify.vulnerable_range import VulnerableRange, lowest_fix, read_range

ADVISORIES_PATH: Final = "/-/npm/v1/security/advisories/bulk"
# npm's abbreviated document: the published versions, without each one's whole manifest.
ABBREVIATED: Final = "application/vnd.npm.install-v1+json"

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
    """Vulnerable names the advisories by id, the range they make, and the fix, or None when none
    is published. Couldn't check gives a reason. Not vulnerable holds nothing."""

    answer: Vulnerable
    advisories: tuple[str, ...] = ()
    vulnerable: str = ""
    fixed: str | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Vulnerable):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        found = self.answer is Vulnerable.VULNERABLE
        if found is not bool(self.advisories and self.vulnerable):
            raise ValueError("only vulnerable names advisories and their range, and it always does")
        if self.fixed is not None and not found:
            raise ValueError("only vulnerable names a fix")
        if (self.answer is Vulnerable.COULDNT_CHECK) is not bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason, and only it does")

    @classmethod
    def of(cls, advisories: tuple[str, ...], vulnerable: str, fixed: str | None) -> "Vulnerability":
        return cls(Vulnerable.VULNERABLE, advisories, vulnerable, fixed)


NO_ADVISORY: Final = Vulnerability(Vulnerable.NOT_VULNERABLE)


def _couldnt_check(reason: str) -> Vulnerability:
    return Vulnerability(Vulnerable.COULDNT_CHECK, reason=reason)


@dataclass(frozen=True)
class _Advisory:
    id: int
    vulnerable: str
    range: VulnerableRange


def read_vulnerability(send: Send, name: str, installed: str, body: bytes) -> Vulnerability:
    """`name` and `installed` are checked by the caller, and `body` asks about them alone."""
    reply = send("POST", ADVISORIES_PATH, body, "application/json")
    if isinstance(reply, str):
        return _couldnt_check(f"the registry's advisories couldn't be read: {reply}")
    try:
        holding = [each for each in _advisories(reply, name) if each.range.holds(installed)]
    except CouldntCheckError as error:
        # Not swallowed: couldn't check, with the error's fixed words.
        return _couldnt_check(str(error))
    if not holding:
        return NO_ADVISORY
    holding.sort(key=lambda each: each.id)
    vulnerable = " || ".join(dict.fromkeys(each.vulnerable for each in holding))
    reply = send("GET", f"/{name}", None, ABBREVIATED)
    if isinstance(reply, str):
        return _couldnt_check(f"the registry's published versions couldn't be read: {reply}")
    versions = _published(reply, name)
    if isinstance(versions, Vulnerability):
        return versions
    fixed = lowest_fix(installed, versions, read_range(vulnerable))
    return Vulnerability.of(tuple(str(each.id) for each in holding), vulnerable, fixed)


def _advisories(reply: Reply, name: str) -> list[_Advisory]:
    if reply.status != 200:
        raise CouldntCheckError(f"the registry's advisories answered {reply.status}")
    body = object_from(reply.body)
    if body is None:
        raise CouldntCheckError("the registry's advisories aren't one JSON object")
    found = body.get(name, [])
    if type(found) is not list:
        raise CouldntCheckError("the registry's advisories for the dependency aren't a list")
    return [_advisory(each) for each in found]


def _advisory(given: object) -> _Advisory:
    if type(given) is not dict:
        raise CouldntCheckError("an advisory isn't a JSON object")
    number, vulnerable = given.get("id"), given.get("vulnerable_versions")
    if type(number) is not int or number <= 0:
        raise CouldntCheckError("an advisory's id isn't a positive whole number")
    if type(vulnerable) is not str:
        raise CouldntCheckError("an advisory's vulnerable range isn't text")
    return _Advisory(number, vulnerable, read_range(vulnerable))


def _published(reply: Reply, name: str) -> list[str] | Vulnerability:
    if reply.status != 200:
        return _couldnt_check(f"the registry's published versions answered {reply.status}")
    body = object_from(reply.body)
    if body is None:
        return _couldnt_check("the registry's published versions aren't one JSON object")
    if body.get("name") != name:
        return _couldnt_check("the registry's published versions are another dependency's")
    versions = body.get("versions")
    if type(versions) is not dict:
        return _couldnt_check("the registry's published versions aren't an object")
    return list(versions)
