"""What npm's lock file installs: every dependency's name and version, at the top of `node_modules`
or nested under another, each name and version once.

An entry's install path ends in the name it's installed under. An alias's entry gives the name of
what it installs, and it's read by that name. A linked dependency's entry holds no version, only
where the link goes, so it's named as linked. An entry whose path isn't under `node_modules` is the
member's own source: the root, or what a link goes to.

The lock file is outside SDS (rule 30). A name is checked before it's given out, and one that isn't
npm's is counted, never repeated. An entry with no version text is named as unread, and leaves the
others read. A version is the entry's text, not parsed or compared.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final, NamedTuple

from sds.modules.github.answers import Unusable
from sds.modules.github.dependency_name import a_dependency_name

# Where npm installs a direct dependency: `node_modules/<name>`.
DIRECT: Final = "node_modules/"
_NESTED: Final = f"/{DIRECT}"


class LockedDependency(NamedTuple):
    """One installed dependency, by the name npm's registry has it under, and its version's text."""

    name: str
    version: str


@dataclass(frozen=True)
class Installed:
    """`direct` holds the version of each direct dependency installed under its own name, and
    `locked` every dependency, those included. The others are install names: `aliased` the direct
    dependencies that install another by an alias, `linked` each linked dependency, and `unread`
    each with no version text, an alias also by the name of what it installs. `unnamed` counts the
    entries whose name isn't npm's."""

    direct: Mapping[str, str]
    locked: frozenset[LockedDependency]
    aliased: frozenset[str] = frozenset()
    linked: frozenset[str] = frozenset()
    unread: frozenset[str] = frozenset()
    unnamed: int = 0


def installed_in(entries: Mapping[str, object], names: Iterable[str]) -> Installed:
    """What the lock file's `entries`, by install path, install, where the manifest names `names`.
    A direct dependency with no entry is couldn't check: the lock file isn't the manifest's."""
    direct: dict[str, str] = {}
    locked: set[LockedDependency] = set()
    aliased: set[str] = set()
    linked: set[str] = set()
    unread: set[str] = set()
    unnamed = 0
    direct_paths = {DIRECT + name for name in names}
    if not direct_paths <= entries.keys():
        raise Unusable("the lock file has no entry for a direct dependency")
    for path, entry in entries.items():
        _, under, installed_as = f"/{path}".rpartition(_NESTED)
        if not under:
            continue
        given = entry if isinstance(entry, dict) else {}
        try:
            a_dependency_name(installed_as)
            name = a_dependency_name(given.get("name", installed_as))
        except ValueError:
            # Not swallowed: counted, since the name can't be repeated.
            unnamed += 1
            continue
        version = given.get("version")
        if given.get("link") is True:
            linked.add(installed_as)
        elif not isinstance(version, str) or not version.strip():
            unread |= {installed_as, name}
        else:
            locked.add(LockedDependency(name, version))
            if path in direct_paths and name == installed_as:
                direct[name] = version
            elif path in direct_paths:
                aliased.add(installed_as)
    return Installed(
        direct, frozenset(locked), frozenset(aliased), frozenset(linked), frozenset(unread), unnamed
    )
