"""The npm registry reader: one GET for a dependency's latest version, and the reads of known
vulnerabilities in installed dependencies and of a fix, which `advisories` holds (rules 25, 26, and
30).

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
from sds.identity_and_secrets.outbound import NoAnswer, Outbound, Refused, Reply, seconds
from sds.modules.github.installed import LockedDependency
from sds.modules.github.reader import a_dependency_name
from sds.modules.npm_registry.advisories import (
    Batch,
    Vulnerability,
    read_advisories,
    read_fix,
)
from sds.verify.major_version import is_a_full_version, is_a_release_version

HOST: Final = "registry.npmjs.org"
USER_AGENT: Final = "sds-npm-registry-reader/1"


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
        reply = self._send("GET", f"/{a_dependency_name(name)}/latest", None, "application/json")
        if isinstance(reply, str):
            return _couldnt_check(f"the registry couldn't be read: {reply}")
        if reply.status != 200:
            return _couldnt_check(f"the registry answered {reply.status}")
        return _version_in(object_from(reply.body), name)

    def advisories(self, batch: Batch) -> dict[LockedDependency, Vulnerability]:
        """Whether the registry's advisory data names a known vulnerability in each dependency of
        `batch`, from one request."""
        return read_advisories(self._send, batch)

    def fix(self, name: str, installed: str, vulnerable: str) -> str | None:
        """The version that fixes `installed`, whose advisories make the range `vulnerable`, or None
        when none is published. Couldn't check raises `CouldntCheckError`. A name that isn't in
        npm's form, or a version that isn't a full SemVer version, is refused with `ValueError`
        before anything is sent."""
        name = a_dependency_name(name)
        if not is_a_full_version(installed):
            raise ValueError("the installed version isn't a full SemVer version")
        return read_fix(self._send, name, installed, vulnerable)

    def _send(self, method: str, path: str, body: bytes | None, accept: str) -> Reply | str:
        """The reply, or couldn't check's reason: the guard's, which names an error's type and
        never its text. The permit is for this method, on this host and path alone."""

        def permit(asked_method: str, asked_host: str, asked_path: str) -> bool:
            return (asked_method, asked_host, asked_path) == (method, HOST, path)

        headers = {"Accept": accept, "User-Agent": USER_AGENT}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            return self._outbound.send(
                method,
                HOST,
                path,
                query=(),
                headers=headers,
                permit=permit,
                credential=None,
                body=body,
                timeout=self._timeout,
            )
        except (Refused, NoAnswer) as failure:
            # Not swallowed: the caller gives couldn't check, with this reason.
            return str(failure)


def _version_in(body: dict[str, object] | None, name: str) -> LatestAnswer:
    if body is None:
        return _couldnt_check("the registry's reply isn't one JSON object")
    if body.get("name") != name:
        return _couldnt_check("the registry's reply is for another dependency")
    version = body.get("version")
    if type(version) is not str or not is_a_release_version(version):
        return _couldnt_check("the registry's latest version isn't a release version")
    return LatestAnswer(Latest.THE_VERSION, version)
