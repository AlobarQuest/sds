"""A proposal version on Change Manager's pages, from its stored content alone (rule 31).

Each part is in plain view under its label (`page_text.PART_LABELS`), in words: what would change,
each item it may touch, what the client will see, and each setting with its new value. A part in a
shape this page doesn't expect is shown by `shown.in_words`, so nothing the client approves is ever
left out or only behind a control. The fingerprint, and the content exactly as it's stored, are in
the technical detail.
"""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from sds.change_manager import page_text as text
from sds.change_manager.entry_text import KIND_TEXT, Voice
from sds.change_manager.reading import Version
from sds.change_manager.shown import escaped, exactly, in_words, listed, technical_detail
from sds.instance.web.wire import FINGERPRINT_PREFIX
from sds.propose.what_it_may_touch import ItemKind

# What each kind of item a change may touch is called, by its value in the stored content.
ITEM_TEXT: Final = MappingProxyType(
    {
        ItemKind.FILE_PATH.value: "The file",
        ItemKind.SETTING.value: "The setting",
        ItemKind.DATABASE.value: "The database",
        ItemKind.SECRET.value: "SDS's own secret",
        ItemKind.APP.value: "The app",
    }
)
NO_NEW_VALUE: Final = "this proposal gives it no new value"


def shown_fingerprint(version: Version) -> str:
    """The version's fingerprint as the read gave it, and as the form posts it."""
    return FINGERPRINT_PREFIX + version.fingerprint.sha256


def version_shown(version: Version, voice: Voice) -> str:
    """The version's parts in words under their labels, then its fingerprint and its content as
    it's stored, behind the control."""
    content = version.content
    parts = "".join(
        f"<dt>{_label(part, content)}</dt><dd>{_said(part, content, voice)}</dd>"
        for part in text.PART_LABELS
    )
    detail = technical_detail(
        f"<p>{text.FINGERPRINT}: <code>{escaped(shown_fingerprint(version))}</code></p>"
        f"<p>{text.FINGERPRINT_SAYS}</p><p>{text.AS_STORED}</p>{exactly(content)}"
    )
    return f"<dl>{parts}</dl><p>{text.COVERS_THIS_VERSION}</p>{detail}"


def _label(part: str, content: Mapping[str, object]) -> str:
    """Only work a person asked for has no kind of change."""
    if part == "restatement" and content["kind"] is not None:
        return text.WHAT_ITS_FOR
    return text.PART_LABELS[part]


def _said(part: str, content: Mapping[str, object], voice: Voice) -> str:
    value = content[part]
    if part == "member" and value is None:
        return voice.instance
    if part == "kind":
        return _kind(value)
    if part == "may_touch":
        return _may_touch(value, content["settings"])
    show = _SHOWS.get(part)
    said = None if show is None else show(value)
    return in_words(value) if said is None else said


def _kind(kind: object) -> str:
    if kind is None:
        return text.ASKED_FOR
    said = KIND_TEXT.get(str(kind))
    return in_words(kind) if said is None else said[0].upper() + said[1:]


def _may_touch(items: object, settings: object) -> str:
    """Each item, and for a setting the version gives no value to, that it doesn't."""
    if not isinstance(items, list):
        return in_words(items)
    given = settings if isinstance(settings, list) else []
    valued = [each["name"] for each in given if _holds(each, {"name", "value"})]
    return listed([_item(item, valued) for item in items])


def _item(item: object, valued: list[object]) -> str:
    match item:
        case [str(kind), str(name)] if kind in ITEM_TEXT:
            said = f"{ITEM_TEXT[kind]} {_code(name)}"
            if kind == ItemKind.SETTING.value and name not in valued:
                return f"{said} ({NO_NEW_VALUE})"
            return said
        case _:
            return in_words(item)


def _settings(settings: object) -> str | None:
    """Each setting's name with its new value, every character of it kept."""
    if not isinstance(settings, list):
        return None
    return listed(
        [
            f"{_code(each['name'])}, {text.NEW_VALUE} {_value(str(each['value']))}"
            if _holds(each, {"name", "value"})
            else in_words(each)
            for each in settings
        ]
    )


def _value(value: str) -> str:
    """The value after a newline, since a browser drops one that starts a `<pre>`; or, for an empty
    one, words, since it would show as nothing."""
    return f"<pre>\n{escaped(value)}</pre>" if value else text.AN_EMPTY_VALUE


def _dependency(dependency: object) -> str | None:
    if not isinstance(dependency, Mapping) or not _holds(dependency, {"name", "old", "new"}):
        return None
    name, old, new = (in_words(dependency[key]) for key in ("name", "old", "new"))
    return f"{name}, from {old} to {new}"


def _advisory(advisory: object) -> str | None:
    if not isinstance(advisory, Mapping) or not _holds(advisory, {"ids", "vulnerable"}):
        return None
    ids, vulnerable = in_words(advisory["ids"]), in_words(advisory["vulnerable"])
    return f"{ids}. {text.VULNERABLE_VERSIONS} {vulnerable}"


def _texts(items: object) -> str | None:
    return listed([in_words(item) for item in items]) if isinstance(items, list) else None


_SHOWS: Final[Mapping[str, Callable[[object], str | None]]] = MappingProxyType(
    {
        "settings": _settings,
        "dependency": _dependency,
        "advisory": _advisory,
        "breaks_asked_for": _texts,
        "follow_ups": _texts,
    }
)


def _holds(value: object, keys: set[str]) -> bool:
    return isinstance(value, Mapping) and value.keys() == keys


def _code(value: object) -> str:
    return f"<code>{in_words(value)}</code>"
