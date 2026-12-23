"""Check the locked dependencies against known vulnerabilities, as OSV (osv.dev) lists them.

Every dependency `uv.lock` holds is asked about by name and version, in one request; only the
project's own entry is left out. OSV gives the advisories of each, and leaves out a withdrawn one.
Each advisory is then read for the versions that fix it. A finding names the dependency, the
advisory, and those versions, or says that the advisory gives none.

It's couldn't check when OSV doesn't answer, when its reply isn't the shape asked for, when it has
more to say of a dependency than one reply holds, and when a dependency isn't from PyPI, which the
question is about. An advisory whose own reply can't be read is still a finding.

It isn't one of `make check`'s, because it asks the network, and its answer changes with no change
here. The `Advisories` workflow runs it, on each pull request and weekly:
`python -m sds.checks.advisories_check`, from the root. It exits 0 for passed, 1 for failed, and 3
for couldn't check. Nothing but public names and versions is sent.
"""

import re
import sys
import time
from pathlib import Path
from typing import Any, Final

from sds.checks.json_object import object_from
from sds.checks.json_text import compact_text
from sds.checks.pins_check import (
    ENTRIES_KEY,
    LOCK_FILE,
    PROJECT_SOURCES,
    expect,
    lock_entries,
    normalized,
    read_toml,
)
from sds.checks.result import Answer
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import NoAnswer, Outbound

NAME: Final = "known vulnerabilities"
THINGS: Final = "locked dependencies"
SOURCE: Final = "api.osv.dev"
ASK: Final = "/v1/querybatch"
ADVISORY: Final = "/v1/vulns/"
ECOSYSTEM: Final = "PyPI"
PYPI: Final = {"registry": "https://pypi.org/simple"}
# OSV's name for what an ask, or an advisory, is about.
ABOUT: Final = "package"
MORE: Final = "next_page_token"
TIMEOUT: Final = 30.0
HEADERS: Final = {"User-Agent": "advisories-check", "Content-Type": "application/json"}
# What a reply gives is printed, so only text of these shapes is taken from it.
ADVISORY_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
VERSION: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+!_-]*")
EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}

type Dependency = tuple[str, str]


def check_advisories(root: Path, outbound: Outbound) -> Found:
    dependencies, unchecked = _locked(root)
    problems = []
    for (name, version), result in zip(dependencies, _ask(outbound, dependencies), strict=True):
        ids, more = _advisories(result)
        problems += [
            f"{name} {version}: {each}, {_fix(outbound, each, name)}" for each in sorted(ids)
        ]
        if more:
            unchecked.append(f"{SOURCE} has more on {name} {version} than its reply holds")
    return Found(len(dependencies), THINGS, tuple(problems), tuple(unchecked))


def _locked(root: Path) -> tuple[list[Dependency], list[str]]:
    """Each dependency from PyPI, and a line for each that's from anywhere else."""
    found, elsewhere = [], []
    for at, entry in enumerate(lock_entries(read_toml(root, LOCK_FILE))):
        if entry.get("source") in PROJECT_SOURCES:
            continue
        key = f"{ENTRIES_KEY}[{at}]"
        name = expect(entry.get("name"), LOCK_FILE, f"{key}.name", str)
        version = expect(entry.get("version"), LOCK_FILE, f"{key}.version", str)
        if entry.get("source") == PYPI:
            found.append((normalized(name), version))
        else:
            elsewhere.append(f"{name} {version} isn't from PyPI")
    return found, elsewhere


def _ask(outbound: Outbound, dependencies: list[Dependency]) -> list[Any]:
    """OSV's result for each dependency, in the order asked."""
    asks = [
        {ABOUT: {"name": name, "ecosystem": ECOSYSTEM}, "version": version}
        for name, version in dependencies
    ]
    reply = _reply(outbound, "POST", ASK, compact_text({"queries": asks}).encode())
    results = _shaped(reply.get("results"), list)
    if len(results) != len(dependencies):
        raise CouldntCheckError(f"{SOURCE} didn't give one result for each dependency")
    return results


def _advisories(result: object) -> tuple[set[str], bool]:
    """The ids of one result's advisories, and whether OSV has more than this. One with none is
    empty; one that says anything else isn't an answer."""
    given = _shaped(result, dict)
    if not given.keys() <= {"vulns", MORE}:
        raise CouldntCheckError(f"{SOURCE}'s reply isn't the shape the check reads")
    advisories = _shaped(given.get("vulns", []), list)
    return {_text(_shaped(each, dict).get("id"), ADVISORY_ID) for each in advisories}, MORE in given


def _fix(outbound: Outbound, advisory: str, name: str) -> str:
    try:
        fixed = _fixed(_reply(outbound, "GET", ADVISORY + advisory, None), name)
    except CouldntCheckError as error:
        # Not swallowed: the advisory is a finding all the same, and says why it names no version.
        return f"whose fixed version couldn't be read ({error})"
    return f"fixed in {' or '.join(fixed)}" if fixed else "which gives no fixed version"


def _fixed(advisory: dict[str, Any], name: str) -> list[str]:
    """Each version of `name` that the advisory says fixes it, one for each line of releases."""
    fixed = []
    for affected in _shaped(advisory.get("affected", []), list):
        about = _shaped(_shaped(affected, dict).get(ABOUT, {}), dict)
        if about.get("ecosystem") != ECOSYSTEM or normalized(str(about.get("name"))) != name:
            continue
        for span in _shaped(affected.get("ranges", []), list):
            # A range of another type names commits, not versions.
            if _shaped(span, dict).get("type") != "ECOSYSTEM":
                continue
            for event in _shaped(span.get("events"), list):
                if "fixed" in _shaped(event, dict):
                    fixed.append(_text(event["fixed"], VERSION))
    return list(dict.fromkeys(fixed))


def _reply(outbound: Outbound, method: str, path: str, body: bytes | None) -> dict[str, Any]:
    try:
        reply = outbound.send(
            method,
            SOURCE,
            path,
            query=(),
            headers=HEADERS,
            permit=lambda *asked: asked == (method, SOURCE, path),
            credential=None,
            body=body,
            timeout=TIMEOUT,
        )
    except NoAnswer as error:
        raise CouldntCheckError(f"{SOURCE} didn't answer: {error}") from error
    if reply.status != 200:
        raise CouldntCheckError(f"{SOURCE} answered with status {reply.status}")
    return _shaped(object_from(reply.body), dict)


def _shaped[T](value: object, kind: type[T]) -> T:
    if not isinstance(value, kind):
        raise CouldntCheckError(f"{SOURCE}'s reply isn't the shape the check reads")
    return value


def _text(value: object, pattern: re.Pattern[str]) -> str:
    text = _shaped(value, str)
    if pattern.fullmatch(text) is None:
        raise CouldntCheckError(f"{SOURCE}'s reply isn't the shape the check reads")
    return text


def main(outbound: Outbound | None = None) -> int:
    asking = outbound or Outbound(https_sender(), sleep=time.sleep)
    result = run_check(NAME, lambda: check_advisories(Path.cwd(), asking))
    print(result, flush=True)
    return EXIT_CODES[result.answer]


if __name__ == "__main__":
    sys.exit(main())
