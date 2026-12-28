"""What a person typed in a form, kept for them when the form wasn't taken, such as when their
session had ended.

Change Manager keeps no draft: the page that says the form wasn't taken holds the text itself, in a
box that only shows it, escaped. Its button posts the text, and what names the form it was typed in,
to `Typed.again`. That opens the form's page again, read afresh from the instance, with the text in
the form's own boxes (`reopened`). It sends the instance nothing to record: the person reads the
page and answers there (rule 31), so no choice they made is posted or filled in. When the page has
no such form any more, it shows the text on its own.

The text is only ever in a page's body and in the body of a form's post: never in an address, a
cookie, a header, or a log. No `repr` holds it.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Final

from sds.change_manager import page_text as text
from sds.change_manager.answer_form import REASON, fields_of
from sds.change_manager.shown import escaped

# What follows a form's own path, for the way back to the form.
AGAIN: Final = "/again"

# What's typed for each box of an opened page, by the box's id.
type Boxes = Mapping[str, str]
NOTHING_TYPED: Final[Boxes] = MappingProxyType({})


@dataclass(frozen=True)
class TypedBox:
    """One box's text, by the name the form posts it under, and the box's label."""

    name: str
    label: str
    typed: str = field(repr=False)


@dataclass(frozen=True)
class Typed:
    """What was typed in one form: where its button goes back to, what else names the form, by the
    names it posts them under, and each box's text."""

    again: str
    names: Mapping[str, str] = field(repr=False)
    boxes: tuple[TypedBox, ...]

    def form(self) -> str:
        """The text, and the button back to the form."""
        hidden = "".join(
            f'<input type="hidden" name="{name}" value="{escaped(value)}">'
            for name, value in self.names.items()
        )
        shown = "".join(
            _shown(number, each.label, each.typed, each.name)
            for number, each in enumerate(self.boxes)
        )
        return (
            f'<form method="post" action="{escaped(self.again)}">{hidden}{shown}'
            f'<button type="submit">{text.BACK_TO_THE_FORM}</button></form>'
        )


def reason_typed(body: bytes, fields: frozenset[str], action: str) -> Typed | None:
    """The reason in the body of the form posted to `action`, whose fields are `fields`; None for
    another body, or one with no reason."""
    given = fields_of(body, fields)
    if given is None or not given.get(REASON, "").strip():
        return None
    return Typed(action + AGAIN, {}, (TypedBox(REASON, text.WHAT_YOU_TYPED, given[REASON]),))


def reopened(body: str, boxes: Boxes) -> str:
    """The page's `body`, already escaped, saying first that what was typed is in its boxes; or,
    for a box the page doesn't have, showing its text."""
    if not boxes:
        return body
    left = [typed for box, typed in boxes.items() if typed and f' id="{escaped(box)}"' not in body]
    if not left:
        return f"<p>{text.FILLED_IN}</p>{body}"
    shown = "".join(
        _shown(number, text.WHAT_YOU_TYPED, typed, None) for number, typed in enumerate(left)
    )
    return f"<p>{text.NO_FORM_NOW}</p>{shown}{body}"


def text_area(box: str, label: str, name: str, boxes: Boxes) -> str:
    """A form's box for lines of text, holding what `boxes` has for it."""
    return (
        f'<label for="{box}">{label}</label>'
        f'<textarea id="{box}" name="{name}">{_kept_whole(boxes.get(box, ""))}</textarea>'
    )


def _shown(number: int, label: str, typed: str, name: str | None) -> str:
    """A box that only shows its text, posted as `name` when it has one."""
    box = f"typed-{number}"
    named = "" if name is None else f' name="{name}"'
    return (
        f'<p><label for="{box}">{label}</label>'
        f'<textarea id="{box}"{named} readonly>{_kept_whole(typed)}</textarea></p>'
    )


def _kept_whole(typed: str) -> str:
    """The text escaped, after a newline, since a browser drops one that starts a box."""
    return f"\n{escaped(typed)}" if typed else ""
