"""A proposal version: its stored content, and the fingerprint of that content.

The content is the parts the model lists, and the work's kind of change, and nothing else. The one
member is named by two texts, the client's name and the member's own, as a request holds them; a
rotation of a secret SDS makes for itself names the client and no member, as JSON null, since the
secret is the client's instance's (HQ's answer to B2, 2026-12-16). The
kind is the name of a kind of change for work that came in because something happened, which the
module that reported the fact writes, and none for a request: a model never says it (rule 22). It's
always in the content, as JSON null when there's none, so the fingerprint covers it. The dependency
is the one a dependency update moves: its name, its old version, and its new version, as one object
with those three keys in that order. The module that reported the fact writes it, and a model never
does (rule 22). It's always in the content too, as JSON null when there's none, so the fingerprint
covers it as it covers the kind. The advisory is the one house rule 7's patch fixes: its
ids and the range they make vulnerable, as one object with those two keys in that order. The module
that reported the fact writes it too, a model never does, and it's in the content as JSON null when
there's none. The settings are the new value of each named setting the work
changes, as a list of objects with two keys, the name and the value, in that order (D-160). Each
name is on what it may touch as a setting; a setting on that list need not have a value here. The
list is always in the content, empty when there's none, in the order given, so the client approves
each value and its place. A model never writes it (rule 22); which module may write one isn't
settled, and none does yet. Nothing here holds the fingerprint: it's derived from the content each
time.

The encoding the fingerprint hashes is JSON of one object: its keys in `PARTS` order, each list in
the order the proposal gives it, no space between tokens, characters other than ASCII written as
they are, and the result as UTF-8, as `compact_text` writes it. So the order of a list is part of
what's approved.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from sds.checks.json_text import compact_text
from sds.identity_and_secrets.values import Fingerprint, fingerprint_of
from sds.propose.advisory import Advisory
from sds.propose.dependency import Dependency
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch, check_text

PARTS: Final = (
    "restatement",
    "what_would_change",
    "may_touch",
    "client",
    "member",
    "what_the_client_sees",
    "breaks_asked_for",
    "follow_ups",
    "kind",
    "dependency",
    "advisory",
    "settings",
)
# The most the encoding holds, in bytes. A model writes it, so its size is held to one that's known:
# what the record keeps, the secret screen reads, and the client reads before approving.
CONTENT_BYTES: Final = 262_144


@dataclass(frozen=True, kw_only=True)
class ProposalVersion:
    """What the client approves. A break asked for is text; a follow-up is later a request. The kind
    is a name only: checking it against the kinds SDS's code declares is Decide's. The dependency is
    checked by its own type; whether its kind of change needs one is Verify's. Each setting's value
    is checked by its own type too; that a statement names a setting only with its value here is
    Verify's."""

    restatement: str
    what_would_change: str
    may_touch: WhatItMayTouch
    client: str
    member: str | None
    what_the_client_sees: str
    breaks_asked_for: tuple[str, ...] = ()
    follow_ups: tuple[str, ...] = ()
    kind: str | None = None
    dependency: Dependency | None = None
    advisory: Advisory | None = None
    settings: tuple[SettingValue, ...] = ()

    def __post_init__(self) -> None:
        for name in ("restatement", "what_would_change", "client"):
            check_text(getattr(self, name), _named(name))
        if self.member is not None:
            check_text(self.member, _named("member"))
        if type(self.may_touch) is not WhatItMayTouch:
            raise ValueError("what it may touch isn't its list")
        check_text(self.what_the_client_sees, _named("what_the_client_sees"))
        for name in ("breaks_asked_for", "follow_ups"):
            _check_texts(getattr(self, name), _named(name))
        if self.kind is not None:
            check_text(self.kind, _named("kind"))
        if self.dependency is not None and type(self.dependency) is not Dependency:
            raise ValueError("a proposal version's dependency isn't its value")
        if self.advisory is not None and type(self.advisory) is not Advisory:
            raise ValueError("a proposal version's advisory isn't its value")
        _check_settings(self.settings, self.may_touch)
        if len(self.encoding().encode()) > CONTENT_BYTES:
            raise ValueError(f"a proposal version's content is over {CONTENT_BYTES} bytes")

    def content(self) -> dict[str, object]:
        """The stored content, as the record keeps it and the fingerprint covers it."""
        return {
            "restatement": self.restatement,
            "what_would_change": self.what_would_change,
            "may_touch": [[kind.value, item] for kind, item in self.may_touch.items],
            "client": self.client,
            "member": self.member,
            "what_the_client_sees": self.what_the_client_sees,
            "breaks_asked_for": list(self.breaks_asked_for),
            "follow_ups": list(self.follow_ups),
            "kind": self.kind,
            "dependency": None if self.dependency is None else self.dependency.content(),
            "advisory": None if self.advisory is None else self.advisory.content(),
            "settings": [setting.content() for setting in self.settings],
        }

    def encoding(self) -> str:
        return encoding_of(self.content())


def encoding_of(content: Mapping[str, object]) -> str:
    """Content with exactly the keys in `PARTS`, in their order, whatever order it's given in."""
    if set(content) != set(PARTS):
        raise ValueError("a proposal version's content doesn't have exactly its parts")
    ordered = {name: content[name] for name in PARTS}
    return compact_text(ordered)


def fingerprint(version: ProposalVersion) -> Fingerprint:
    return fingerprint_of(version.encoding())


def _named(name: str) -> str:
    return f"a proposal version's {name.replace('_', ' ')}"


def _check_texts(texts: object, what: str) -> None:
    if type(texts) is not tuple:
        raise ValueError(f"{what} isn't a list")
    for number, text in enumerate(texts, start=1):
        check_text(text, f"{what}, entry {number},")
    if len(set(texts)) != len(texts):
        raise ValueError(f"{what} has an entry twice")


def _check_settings(settings: object, may_touch: WhatItMayTouch) -> None:
    """Each a setting's value, each name once, and each on what it may touch as a setting."""
    if type(settings) is not tuple or any(type(each) is not SettingValue for each in settings):
        raise ValueError("a proposal version's settings aren't a list of settings' values")
    names = [setting.name for setting in settings]
    if len(set(names)) != len(names):
        raise ValueError("a proposal version's settings name a setting twice")
    if not all(may_touch.covers(ItemKind.SETTING, name) for name in names):
        raise ValueError("a proposal version's settings name one that isn't on what it may touch")
