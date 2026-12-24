"""npm: which form a dependency's spec has in a member's manifest, the dependencies the manifest
names, and the one command that updates the dependency to its approved new version (D-125, D-164).

The update is the install step and nothing else: one `npm install <name>@<new>` with install
scripts off, writing the manifest and the lock file only, never `node_modules`. The approved change
is the version (D-123), so the spec keeps its form: an exact version stays exact, `^` stays `^`,
`~` stays `~`, given by flags so a member's `.npmrc` can't change them. Any other spec, a
dependency in more than one section or only in `peerDependencies`, or a manifest with
`workspaces`, is refused: this module doesn't update it.

The manifest is outside SDS (rule 30): text that isn't a JSON object, a key written twice in one
object, or a dependency section that isn't an object of text values is couldn't check. A spec can
be a URL holding a credential (rule 23), so no refusal or reason repeats the spec, the name, or any
text from the manifest.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Final

from sds.checks.run_check import CouldntCheckError
from sds.modules.github.installed import Installed
from sds.modules.github.reader import a_dependency_name
from sds.propose.dependency import Dependency
from sds.verify.major_version import is_a_full_version

# The manifest's sections whose dependencies this module updates, and the one it never does. npm
# names them so (npm Docs, "Configuring npm", the manifest's fields).
SECTIONS: Final = ("dependencies", "devDependencies", "optionalDependencies")
PEER_SECTION: Final = "peerDependencies"
WORKSPACES: Final = "workspaces"
# npm's flags: no install scripts, the manifest and lock file only, and no calls but the install's.
IGNORE_SCRIPTS: Final = "--ignore-scripts"
LOCK_ONLY: Final = "--package-lock-only"
NO_AUDIT: Final = "--no-audit"
NO_FUND: Final = "--no-fund"


class SpecForm(Enum):
    """How the member writes the dependency's version: exact, after `^`, or after `~`."""

    EXACT = ""
    CARET = "^"
    TILDE = "~"


class Refusal(Enum):
    """Why this module doesn't update the dependency, in fixed words."""

    NAME_NOT_NPMS_FORM = "the dependency's name isn't in npm's form"
    NOT_FOUND = "the dependency isn't in the manifest's dependency sections"
    IN_MORE_THAN_ONE_SECTION = "the dependency is in more than one of the manifest's sections"
    ONLY_A_PEER = "the dependency is only in the manifest's peer dependencies"
    HAS_WORKSPACES = "the manifest has workspaces"
    NOT_A_KEPT_FORM = "the dependency's spec isn't a full version, alone or after one ^ or ~"


@dataclass(frozen=True)
class MembersDependencies:
    """What a member's lock file installs, and each direct dependency this module doesn't update, by
    name, with why."""

    installed: Installed
    refused: Mapping[str, Refusal]


_FORM_FLAGS: Final = {
    SpecForm.EXACT: ("--save-exact=true",),
    SpecForm.CARET: ("--save-exact=false", "--save-prefix=^"),
    SpecForm.TILDE: ("--save-exact=false", "--save-prefix=~"),
}


class _KeyTwiceError(Exception):
    """A key written twice in one object, which Python's parse would keep the last of silently."""


class _Unread(Enum):
    """Why the manifest's text wasn't read, in fixed words."""

    NOT_JSON = "the manifest isn't JSON"
    KEY_TWICE = "the manifest writes a key twice in one object"


def spec_form(manifest: object, name: object) -> SpecForm | Refusal:
    """The form of `name`'s spec in `manifest`, or why it's refused. A manifest that isn't a JSON
    object of the shape npm reads raises `CouldntCheckError`, with a fixed reason."""
    return _form_in(_parsed(manifest), name)


def refusals(manifest: object) -> dict[str, Refusal]:
    """Each direct dependency in `manifest` that `spec_form` refuses, by name, with why. A manifest
    that isn't a JSON object of the shape npm reads raises `CouldntCheckError`."""
    parsed = _parsed(manifest)
    forms = {name: _form_in(parsed, name) for name in sorted(_direct(parsed))}
    return {name: form for name, form in forms.items() if isinstance(form, Refusal)}


def has_workspaces(manifest: object) -> bool:
    """Whether `manifest` has workspaces, for which `spec_form` refuses every dependency. A manifest
    that isn't a JSON object raises `CouldntCheckError`."""
    return WORKSPACES in _parsed(manifest)


def _form_in(parsed: dict[str, object], name: object) -> SpecForm | Refusal:
    sections = {section: _section(parsed, section) for section in (*SECTIONS, PEER_SECTION)}
    try:
        checked_name = a_dependency_name(name)
    except ValueError:
        # Not swallowed: a name that isn't npm's is this refusal, whose words don't repeat it.
        return Refusal.NAME_NOT_NPMS_FORM
    if WORKSPACES in parsed:
        return Refusal.HAS_WORKSPACES
    holding = [section for section, specs in sections.items() if checked_name in specs]
    if len(holding) > 1:
        return Refusal.IN_MORE_THAN_ONE_SECTION
    if not holding:
        return Refusal.NOT_FOUND
    if holding == [PEER_SECTION]:
        return Refusal.ONLY_A_PEER
    return _form(sections[holding[0]][checked_name])


def direct_dependencies(manifest: object) -> frozenset[str]:
    """The name of each dependency in the manifest's dependency sections, which npm installs at the
    top of `node_modules`. A manifest that isn't a JSON object of the shape npm reads raises
    `CouldntCheckError`, with a fixed reason."""
    return _direct(_parsed(manifest))


def _direct(parsed: dict[str, object]) -> frozenset[str]:
    return frozenset(name for section in SECTIONS for name in _section(parsed, section))


def _parsed(manifest: object) -> dict[str, object]:
    if type(manifest) is not str:
        raise CouldntCheckError("the manifest isn't text")
    parsed = _loaded(manifest)
    if isinstance(parsed, _Unread):
        raise CouldntCheckError(parsed.value)
    if not isinstance(parsed, dict):
        raise CouldntCheckError("the manifest isn't a JSON object")
    return parsed


def _loaded(text: str) -> object:
    """`text` parsed, or why it wasn't. The caller raises couldn't check outside the `except`, so
    the error, whose fields can hold the text, isn't kept."""
    try:
        return json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_no_constant)
    except _KeyTwiceError:
        # Not swallowed: the caller raises couldn't check for it.
        return _Unread.KEY_TWICE
    except (ValueError, RecursionError):
        # Not swallowed: text that isn't JSON, or nests past what the parse reads, is couldn't
        # check, raised by the caller. `JSONDecodeError` is a `ValueError`.
        return _Unread.NOT_JSON


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise _KeyTwiceError
    return dict(pairs)


def _no_constant(_constant: str) -> object:
    """`NaN` and `Infinity` aren't JSON, though Python's parse reads them."""
    raise ValueError("not JSON")


def _section(parsed: dict[str, object], section: str) -> dict[str, str]:
    specs = parsed.get(section, {})
    if not isinstance(specs, dict) or not all(type(spec) is str for spec in specs.values()):
        raise CouldntCheckError(f"the manifest's {section} isn't an object of text values")
    return specs


def _form(spec: str) -> SpecForm | Refusal:
    prefix = spec[:1]
    form = SpecForm.EXACT if prefix not in ("^", "~") else SpecForm(prefix)
    version = spec[len(form.value) :]
    return form if is_a_full_version(version) else Refusal.NOT_A_KEPT_FORM


def install_command(dependency: Dependency, form: SpecForm) -> tuple[str, ...]:
    """The one command that updates `dependency` to its new version, keeping `form`, as an
    argument list. A name that isn't npm's form, or a form that isn't a `SpecForm`, is the caller's
    mistake: `ValueError`, which repeats neither."""
    name = a_dependency_name(dependency.name)
    if type(form) is not SpecForm:
        raise ValueError("a spec's form is a SpecForm")
    target = f"{name}@{dependency.new}"
    return (
        "npm",
        "install",
        target,
        IGNORE_SCRIPTS,
        LOCK_ONLY,
        NO_AUDIT,
        NO_FUND,
        *_FORM_FLAGS[form],
    )
