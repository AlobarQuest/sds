"""The npm registry reader: one GET for a dependency's latest version (rules 25, 26, and 30).

It reads `https://registry.npmjs.org/<name>/latest`, the manifest the registry tags as latest,
through the outbound guard, with a permit for that GET on that host and path alone. The registry
is public, so the reader holds no credential and sends none.

What the registry sends is checked before it's used (rule 30): a 200 holding one JSON object whose
`name` is the name asked for and whose `version` is SemVer's three numbers alone, a stable release.
Anything else is couldn't check, with a reason in fixed words that never repeats the reply. The
guard refusing, a redirect, or no answer is couldn't check, naming the guard's reason, which names
an error's type and never its text. Other keys in the manifest are never read.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused, get_permit_for, seconds
from sds.modules.github.reader import a_dependency_name
from sds.verify.major_version import is_a_release_version

HOST: Final = "registry.npmjs.org"
HEADERS: Final = {"Accept": "application/json", "User-Agent": "sds-npm-registry-reader/1"}


class Latest(Enum):
    THE_VERSION = "the version"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a registry read has more than two answers; compare it with `is`")


@dataclass(frozen=True)
class LatestAnswer:
    """The version, or couldn't check with a reason. Only the version holds one."""

    answer: Latest
    version: str | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Latest):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        if (self.answer is Latest.THE_VERSION) is not isinstance(self.version, str):
            raise ValueError("only the version holds a version, and it always does")
        if (self.answer is Latest.COULDNT_CHECK) is not bool(self.reason.strip()):
            raise ValueError("couldn't check gives a reason, and only it does")


def _couldnt_check(reason: str) -> LatestAnswer:
    return LatestAnswer(Latest.COULDNT_CHECK, reason=reason)


class NpmRegistryReader:
    def __init__(self, outbound: Outbound, *, timeout: float) -> None:
        self._outbound = outbound
        self._timeout = seconds(timeout)

    def latest(self, name: str) -> LatestAnswer:
        """`name`'s latest release version. A name that isn't in npm's form is refused with
        `ValueError` before anything is sent."""
        path = f"/{a_dependency_name(name)}/latest"
        try:
            reply = self._outbound.send(
                "GET",
                HOST,
                path,
                query=(),
                headers=HEADERS,
                permit=get_permit_for(HOST, path),
                credential=None,
                body=None,
                timeout=self._timeout,
            )
        except (Refused, NoAnswer) as failure:
            # Not swallowed: couldn't check, with the guard's reason, which names an error's type
            # and never its text.
            return _couldnt_check(f"the registry couldn't be read: {failure}")
        if reply.status != 200:
            return _couldnt_check(f"the registry answered {reply.status}")
        return _version_in(object_from(reply.body), name)


def _version_in(body: dict[str, object] | None, name: str) -> LatestAnswer:
    if body is None:
        return _couldnt_check("the registry's reply isn't one JSON object")
    if body.get("name") != name:
        return _couldnt_check("the registry's reply is for another dependency")
    version = body.get("version")
    if type(version) is not str or not is_a_release_version(version):
        return _couldnt_check("the registry's latest version isn't a release version")
    return LatestAnswer(Latest.THE_VERSION, version)
