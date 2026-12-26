"""The exposed credentials SDS can't rotate, on Change Manager's home page, and the client's mark
that one is rotated (rule 24; rules 23, 30, and 31).

Each exposed credential the read gives is listed with the secret by the store's name, the member
it's for, if any, and how many times SDS raised it; with the form to mark it rotated while no one
has, and who marked it once someone has. The form posts the notice's name, the one field
`EXPOSURE`, to `MARK_PATH`, read by `answer_form.fields_of`, the strict reader Change Manager's
forms share. Each value that isn't fixed text is escaped (`shown.escaped`); the text is
`page_text`'s.
"""

from typing import Final

from sds.change_manager import page_text as text
from sds.change_manager.answer_form import fields_of
from sds.change_manager.caller import Exposure
from sds.change_manager.shown import escaped
from sds.change_manager.sign_in_parts import EXPOSURES_PATH
from sds.identity_and_secrets.inventory import WARDENS_SECRETS

EXPOSURE: Final = "exposure"
MARK_PATH: Final = f"{EXPOSURES_PATH}/rotated"


def exposures_waiting(exposures: tuple[Exposure, ...]) -> str:
    """Each exposed credential no one marked, with its form; nothing for none."""
    return _list(text.EXPOSURES, [each for each in exposures if each.marked_by is None])


def exposures_marked(exposures: tuple[Exposure, ...]) -> str:
    """Each exposed credential someone marked, with who did; nothing for none."""
    return _list(text.EXPOSURES_MARKED, [each for each in exposures if each.marked_by is not None])


def _list(heading: str, exposures: list[Exposure]) -> str:
    if not exposures:
        return ""
    items = "".join(f"<li>{_item(exposure)}</li>" for exposure in exposures)
    return f"<h2>{heading}</h2><ul>{items}</ul>"


def posted_exposure(body: bytes) -> str | None:
    """The notice's name the form posts, or None for a body that isn't the mark's form."""
    given = fields_of(body, frozenset({EXPOSURE}))
    if given is None or not given.get(EXPOSURE, "").strip():
        return None
    return given[EXPOSURE]


def _item(exposure: Exposure) -> str:
    member = "" if exposure.member is None else f" ({text.EXPOSED_FOR} {escaped(exposure.member)})"
    named = f"<code>{escaped(exposure.secret)}</code>{member}"
    raised = f"{text.TIMES_RAISED}: {exposure.told}."
    if exposure.marked_by is not None:
        return (
            f"{named} {text.WAS_EXPOSED} {raised} {text.MARKED_BY} {escaped(exposure.marked_by)}."
        )
    theirs = exposure.secret not in WARDENS_SECRETS
    said = f"{named} {text.EXPOSED if theirs else text.EXPOSED_THE_WARDENS} {raised}"
    return (
        f'{said}<form method="post" action="{MARK_PATH}">'
        f'<input type="hidden" name="{EXPOSURE}" value="{escaped(exposure.work)}">'
        f'<button type="submit">{text.MARK_ROTATED}</button></form>'
    )
