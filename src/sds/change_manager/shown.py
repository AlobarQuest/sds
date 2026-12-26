"""How Change Manager's pages show a value: escaped text, a value in plain words, and the closed
control that holds the technical detail.

Every value that isn't fixed text is escaped with `html.escape(value, quote=True)`. JSON can give
text UTF-8 can't encode, a lone surrogate, and a page can't hold it, so each such character is shown
as `?`.

`in_words` shows any JSON value in plain view with nothing left out: text as it is, yes and no, a
list with commas, and an object as its names and values. `exactly` shows a value as the record holds
it, as JSON when it isn't text, for the technical detail alone (`technical_detail`), a `<details>`
element, which a browser shows closed, with no script and no style.
"""

import html
import json
from collections.abc import Mapping
from typing import Final

TECHNICAL_DETAIL: Final = "Technical detail"
YES: Final = "Yes"
NO: Final = "No"
NONE: Final = "None"


def escaped(value: str) -> str:
    """`value` as page text: each character UTF-8 can't encode shown as `?`, then HTML-escaped."""
    return html.escape(shown_text(value), quote=True)


def shown_text(value: str) -> str:
    """`value`, with each character UTF-8 can't encode shown as `?`."""
    return value.encode("utf-8", errors="replace").decode("utf-8")


def in_words(value: object) -> str:
    """Any JSON value in plain words, escaped, with nothing left out."""
    if value is None or value in ((), []):
        return NONE
    if type(value) is bool:
        return YES if value else NO
    if isinstance(value, Mapping):
        named = (f"{escaped(str(k)).replace('_', ' ')}: {in_words(v)}" for k, v in value.items())
        return "; ".join(named) or NONE
    if isinstance(value, list | tuple):
        return ", ".join(in_words(each) for each in value)
    return escaped(str(value))


def listed(items: list[str]) -> str:
    """Each item, already escaped, in a list, or fixed text for none."""
    return f"<ul>{''.join(f'<li>{item}</li>' for item in items)}</ul>" if items else NONE


def technical_detail(body: str) -> str:
    """`body`, already escaped, behind a control that's closed at first."""
    return f"<details><summary>{TECHNICAL_DETAIL}</summary>{body}</details>"


def exact_columns(columns: Mapping[str, object]) -> str:
    """Each name with its value exactly as it's held, for the technical detail."""
    rows = "".join(
        f"<dt>{escaped(name)}</dt><dd>{exactly(value)}</dd>" for name, value in columns.items()
    )
    return f"<dl>{rows}</dl>"


def exactly(value: object) -> str:
    if type(value) is str:
        return escaped(value)
    return f"<pre>{escaped(json.dumps(_plain(value), ensure_ascii=False, indent=2))}</pre>"


def _plain(value: object) -> object:
    """A frozen JSON value as JSON can write it: each mapping a dict and each tuple a list."""
    if isinstance(value, Mapping):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(item) for item in value]
    return value
